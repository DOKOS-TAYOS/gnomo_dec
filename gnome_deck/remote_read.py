"""Operator-run, fixed Linux snapshot over a preconfigured direct OpenSSH link."""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path


MAX_OUTPUT = 4096
LOCAL_TIMEOUT = 20.0
# Names describe a policy already established by the operator/administrator.
# These confirmations are not network authentication or firewall enforcement.
ACCESS_PROFILES: dict[str, tuple[str, ...]] = {
    "ssh": (),
    "knock_ssh": ("knock",),
    "spa_ssh": ("spa",),
    "knock_spa_ssh": ("knock", "spa"),
    "vpn_ssh": ("vpn",),
    "vpn_knock_ssh": ("vpn", "knock"),
    "vpn_spa_ssh": ("vpn", "spa"),
    "vpn_knock_spa_ssh": ("vpn", "knock", "spa"),
}
ACCESS_PROMPTS = {
    "vpn": ("Use your approved VPN client; verify the target route and keep it active.", "VPN READY"),
    "knock": ("Perform the authorized port knock using your private, approved client in a separate terminal. "
              "Confirm the expected timing and source address; do not enter the sequence here.", "KNOCK READY"),
    "spa": ("Send the authorized SPA request using your approved client and private configuration. "
            "Confirm its scope, timing and source address; do not enter keys here.", "SPA READY"),
}
SCRIPT = """set -eu
export LC_ALL=C PATH=/usr/bin:/bin
[ "$(uname -s)" = Linux ]
printf 'schema=1\\n'
printf 'cpu_online=%s\\n' "$(getconf _NPROCESSORS_ONLN)"
awk '/^MemTotal:/ {print "mem_total_kib=" $2} /^MemAvailable:/ {print "mem_available_kib=" $2}' /proc/meminfo
awk 'NR==1 {split($1,a,"."); print "uptime_seconds=" a[1]}' /proc/uptime
awk '/^btime / {print "boot_epoch=" $2}' /proc/stat
if [ -e /run/reboot-required ]; then
    printf 'reboot_hint=present\\n'
else
    printf 'reboot_hint=not_observed\\n'
fi
"""
REMOTE_COMMAND = "/usr/bin/timeout --kill-after=2s 8s /bin/sh -c " + shlex.quote(SCRIPT)
SSH_OPTIONS = (
    "BatchMode=yes", "StrictHostKeyChecking=yes", "UpdateHostKeys=no",
    "CheckHostIP=no", "PreferredAuthentications=publickey", "PasswordAuthentication=no",
    "KbdInteractiveAuthentication=no", "GSSAPIAuthentication=no", "ClearAllForwardings=yes",
    "ForwardAgent=no",
    "ForwardX11=no", "PermitLocalCommand=no", "ProxyCommand=none", "ControlMaster=no",
    "ControlPath=none", "ConnectTimeout=5", "ConnectionAttempts=1",
    "ServerAliveInterval=3", "ServerAliveCountMax=2", "EscapeChar=none",
)


class RemoteReadError(ValueError):
    """A refused, failed or malformed observation; never permission to retry."""


def validate_target(host: str, user: str, port: int) -> None:
    if not isinstance(host, str) or not host or len(host) > 253 or not host.isascii() or "%" in host:
        raise RemoteReadError("Invalid target host")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        labels = host.split(".")
        if not all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", x) for x in labels):
            raise RemoteReadError("Invalid target host") from None
        if all(x.isdecimal() for x in labels):
            raise RemoteReadError("Use a canonical IP address") from None
    if not isinstance(user, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,63}", user):
        raise RemoteReadError("Invalid target account")
    if type(port) is not int or not 1 <= port <= 65535:
        raise RemoteReadError("Invalid target port")


def build_argv(client: str, host: str, user: str, port: int) -> list[str]:
    validate_target(host, user, port)
    if not Path(client).is_absolute():
        raise RemoteReadError("Use a verified absolute OpenSSH client path")
    args = [client, "-F", "none", "-n", "-T"]
    for option in SSH_OPTIONS:
        args.extend(("-o", option))
    return [*args, "-p", str(port), "-l", user, "--", host, REMOTE_COMMAND]


def parse_snapshot(raw: bytes) -> dict[str, object]:
    if len(raw) > MAX_OUTPUT:
        raise RemoteReadError("Remote output exceeded the limit")
    try:
        lines = raw.decode("ascii").splitlines()
    except UnicodeError:
        raise RemoteReadError("Invalid remote output") from None
    fields: dict[str, str] = {}
    for line in lines:
        key, sep, value = line.partition("=")
        if not sep or key in fields:
            raise RemoteReadError("Invalid or duplicate remote field")
        fields[key] = value
    required = {"schema", "cpu_online", "mem_total_kib", "uptime_seconds", "boot_epoch", "reboot_hint"}
    if not required <= fields.keys() or fields.keys() - (required | {"mem_available_kib"}) or fields["schema"] != "1":
        raise RemoteReadError("Unexpected or incomplete remote schema")
    if fields["reboot_hint"] not in {"present", "not_observed"}:
        raise RemoteReadError("Invalid reboot hint")
    values: dict[str, int] = {}
    for key in fields.keys() - {"schema", "reboot_hint"}:
        if not re.fullmatch(r"[0-9]{1,18}", fields[key]):
            raise RemoteReadError("Invalid numeric remote field")
        values[key] = int(fields[key])
    if not 1 <= values["cpu_online"] <= 1048576 or values["mem_total_kib"] <= 0 or values["boot_epoch"] <= 0:
        raise RemoteReadError("Invalid remote capacity or boot observation")
    available = values.get("mem_available_kib")
    if available is not None and available > values["mem_total_kib"]:
        raise RemoteReadError("Invalid remote memory observation")
    return {"schema_version": 1, "scope": "remote_linux_kernel_view", "authorization": "none",
            "cpu_online_reported": values["cpu_online"],
            "memory_total_bytes": values["mem_total_kib"] * 1024,
            "memory_available_bytes": None if available is None else available * 1024,
            "uptime_seconds": values["uptime_seconds"], "boot_epoch_seconds": values["boot_epoch"],
            "reboot_hint": fields["reboot_hint"]}


def _run_bounded(argv: list[str], timeout: float = LOCAL_TIMEOUT) -> bytes:
    """Bound local waiting and captured bytes. Remote work has its own fixed timeout."""
    deadline = time.monotonic() + timeout
    with subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, shell=False) as process:
        assert process.stdout is not None
        pipe = process.stdout
        chunks: list[bytes] = []
        errors: list[OSError] = []

        def read_output() -> None:
            try:
                data = bytearray()
                fd = pipe.fileno()
                while len(data) <= MAX_OUTPUT:
                    block = os.read(fd, MAX_OUTPUT + 1 - len(data))
                    if not block:
                        break
                    data.extend(block)
                chunks.append(bytes(data))
            except OSError as exc:
                errors.append(exc)

        reader = threading.Thread(target=read_output, daemon=True)
        reader.start()
        try:
            reader.join(max(0.0, deadline - time.monotonic()))
            if reader.is_alive():
                raise RemoteReadError("Remote read timed out")
            if errors or not chunks:
                raise RemoteReadError("Remote output unavailable")
            if len(chunks[0]) > MAX_OUTPUT:
                raise RemoteReadError("Remote output exceeded the limit")
            if process.wait(timeout=max(0.0, deadline - time.monotonic())) != 0:
                raise RemoteReadError("SSH or remote command failed; check the target and trust locally")
            return chunks[0]
        except subprocess.TimeoutExpired:
            raise RemoteReadError("Remote read timed out") from None
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            reader.join(timeout=0.2)


def _confirm(prompt: str, expected: str) -> None:
    print(f"{prompt} Type {expected} only when satisfied, otherwise stop: ",
          end="", file=sys.stderr, flush=True)
    if sys.stdin.readline().rstrip("\r\n") != expected:
        raise RemoteReadError("Read declined or required access step not confirmed")


def _confirm_access(profile: str) -> None:
    for layer in ACCESS_PROFILES[profile]:
        prompt, expected = ACCESS_PROMPTS[layer]
        _confirm(prompt, expected)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, help="Previously verified direct host, not an SSH alias")
    parser.add_argument("--user", required=True, help="Authorized unprivileged account")
    parser.add_argument("--port", type=int, default=22)
    parser.add_argument("--profile", choices=tuple(ACCESS_PROFILES),
                        help="Exact administrator-approved access policy; required for a real read")
    parser.add_argument("--read", action="store_true", help="Request an interactive operator-reviewed read")
    args = parser.parse_args(argv)
    access_started = False
    try:
        validate_target(args.host, args.user, args.port)
        if not args.read:
            print(json.dumps({"mode": "plan_only", "authorization": "none", "host": args.host,
                              "user": args.user, "port": args.port, "remote_command": REMOTE_COMMAND,
                              "access_profile": args.profile,
                              "operator_steps": None if args.profile is None else list(ACCESS_PROFILES[args.profile]),
                              "ssh_options": list(SSH_OPTIONS), "local_timeout_seconds": LOCAL_TIMEOUT}, indent=2))
            return 0
        if args.profile is None:
            raise RemoteReadError("Select the verified access profile explicitly; no default for real reads")
        if not sys.stdin.isatty() or not sys.stderr.isatty():
            raise RemoteReadError("Run reads from an independent trusted operator terminal")
        client = shutil.which("ssh")
        if client is None:
            raise RemoteReadError("OpenSSH client unavailable")
        command = build_argv(str(Path(client).resolve()), args.host, args.user, args.port)
        print(json.dumps(command, indent=2), file=sys.stderr)
        print(f"Access profile: {args.profile} (operator confirmation only; server enforcement is external)",
              file=sys.stderr)
        _confirm("Confirm a non-production Linux target, verified SSH host key, authorized account, "
                 "approved network path, exact read and complete administrator-approved access policy above. "
                 "If the policy is unknown or needs a different order or managed client, stop.", "READ")
        access_started = bool(ACCESS_PROFILES[args.profile])
        _confirm_access(args.profile)
        # Exactly one SSH attempt. Never retry with a weaker profile or alternate route.
        print(json.dumps(parse_snapshot(_run_bounded(command)), indent=2))
        return 0
    except (RemoteReadError, OSError, KeyboardInterrupt) as exc:
        # Never echo arbitrary remote output, OS paths, or exception messages.
        message = str(exc) if isinstance(exc, RemoteReadError) else "Read unavailable or interrupted"
        print(message, file=sys.stderr)
        return 2
    finally:
        if access_started:
            print("Follow the approved cleanup procedure: verify temporary access expires; "
                  "preserve pre-existing VPN sessions. Do not retry on failure.", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
