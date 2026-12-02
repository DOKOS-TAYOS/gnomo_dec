"""Operator-mediated, provider-independent bridge for bounded Windows reads.

This CLI is not a permission broker. Run it in an independently trusted local
terminal, not in an assistant-controlled terminal or remote capture session.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from . import inventory, monitor
from .library import Library, LibraryError
from .windows_settings import SETTING, SettingError, validate_speed

MAX_REQUEST_BYTES = 512
MAX_RESPONSE_BYTES = 1024
TIMEOUT_SECONDS = 5
ROUTE = "#SETUP"
OPERATION = SETTING
ROOT = Path(__file__).resolve().parents[1]
INVENTORY = "windows.inventory"
MONITOR = "windows.monitor.baseline"
DIAGNOSTIC_TIMEOUT_SECONDS = 60

# Fixed presets, not commands or parameters supplied by an assistant.
READS = {
    OPERATION: (ROUTE, "calling_interactive_user_session", TIMEOUT_SECONDS,
                "Windows pointer speed (1-20), once"),
    INVENTORY: ("#DIAG", "calling_environment", DIAGNOSTIC_TIMEOUT_SECONDS,
                "Windows inventory: hardware counts, memory and storage capacities"),
    MONITOR: ("#DIAG", "calling_environment", DIAGNOSTIC_TIMEOUT_SECONDS,
              "Windows performance: 3 samples, 1 second delay, no GPU counter"),
}


class BridgeError(ValueError):
    """Rejected request or unavailable observation, without raw input details."""


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise BridgeError("Duplicate JSON field")
        result[key] = value
    return result


def _decode(raw: bytes, limit: int) -> Any:
    if len(raw) > limit:
        raise BridgeError("JSON exceeds size limit")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    except (UnicodeError, RecursionError, ValueError):
        raise BridgeError("Invalid JSON") from None


def request_template(operation: str = OPERATION) -> dict[str, object]:
    """The entire allowed request; no paths, commands or claimed consent."""
    if type(operation) is not str or operation not in READS:
        raise BridgeError("Unsupported read operation")
    return {"schema_version": 1, "route": READS[operation][0], "operation": operation}


def validate_request(raw: str) -> str:
    try:
        request = _decode(raw.encode("utf-8"), MAX_REQUEST_BYTES)
    except UnicodeError:
        raise BridgeError("Invalid request encoding") from None
    if (
        type(request) is not dict
        or request.keys() != request_template().keys()
        or type(request["schema_version"]) is not int
        or type(request["operation"]) is not str
        or request != request_template(request["operation"])
    ):
        raise BridgeError("Unsupported read request")
    return request["operation"]


def _validate_route(operation: str) -> None:
    # Resolve a fixed, task-relevant request from the trusted local registry.
    # Never accept a caller-supplied effect or route arguments.
    command, _, _, description = READS[operation]
    route = Library(ROOT).route(command + " " + description)
    if (
        route.get("mode") != "route"
        or route.get("command") != command
        or route.get("domain") != "system"
        or route.get("effect_ceiling") != "authorized_read"
        or route.get("authorization") != "none"
    ):
        raise BridgeError("Canonical route does not permit this read")


def describe(operation: str = OPERATION) -> dict[str, object]:
    """Offline discovery, with no device observation or authority."""
    request = request_template(operation)
    _validate_route(operation)
    _, scope, timeout, _ = READS[operation]
    return {
        "schema_version": 1,
        "request": request,
        "platform": "windows",
        "scope": scope,
        "timeout_seconds": timeout,
        "output": "local_review_then_manual_transfer",
        "authorization": "none",
        "execution_permitted": False,
    }


def _read_pointer_speed() -> int:
    if sys.platform != "win32":
        raise BridgeError("Windows is required")
    # Fixed trusted script, no shell, user-controlled arguments or module search.
    script = Path(__file__).resolve().with_name("windows_settings.py")
    try:
        completed = subprocess.run(
            [sys.executable, "-I", str(script), "read"],
            capture_output=True, timeout=TIMEOUT_SECONDS, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        raise BridgeError("Read unavailable or timed out") from None
    if completed.returncode != 0:
        raise BridgeError("Native read failed")
    result = _decode(completed.stdout, MAX_RESPONSE_BYTES)
    if (
        type(result) is not dict
        or result.keys() != {"schema_version", "setting", "observed"}
        or type(result["schema_version"]) is not int
        or result["schema_version"] != 1
        or result["setting"] != OPERATION
    ):
        raise BridgeError("Unexpected native result")
    try:
        return validate_speed(result["observed"])
    except SettingError:
        raise BridgeError("Invalid native observation") from None


def _diagnostic_summary(operation: str) -> dict[str, Any]:
    """Run one fixed native collector and reuse its privacy-minimizing summary."""
    if sys.platform != "win32":
        raise BridgeError("Windows is required")
    if operation == INVENTORY:
        invocation = r"& '.\tools\windows\inventory.ps1'"
        limit = inventory.MAX_BYTES
    elif operation == MONITOR:
        invocation = r"& '.\tools\windows\monitor.ps1' -SampleCount 3 -IntervalSeconds 1"
        limit = monitor.MAX_BYTES
    else:
        raise BridgeError("Unsupported diagnostic")
    system_root = os.environ.get("SystemRoot")
    if not system_root or not Path(system_root).is_absolute():
        raise BridgeError("Windows system directory unavailable")
    powershell = Path(system_root) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    # The command is entirely fixed by this module; the working directory is
    # the trusted checkout. UTF-8 avoids locale-dependent inventory text.
    command = "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); " + invocation
    try:
        completed = subprocess.run(
            [str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", command],
            cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True,
            timeout=DIAGNOSTIC_TIMEOUT_SECONDS, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        raise BridgeError("Diagnostic unavailable or timed out") from None
    if completed.returncode != 0:
        raise BridgeError("Native diagnostic failed")
    raw = _decode(completed.stdout, limit)
    try:
        if operation == INVENTORY:
            return inventory.summarize(raw)
        monitor.validate_trace(raw)
        if (raw["requested_samples"], raw["interval_seconds"], raw["gpu_requested"]) != (3, 1, False):
            raise BridgeError("Unexpected monitor preset")
        return monitor.summarize(raw)
    except (inventory.InventoryError, monitor.MonitorError):
        raise BridgeError("Invalid native diagnostic") from None


def collect() -> dict[str, object]:
    """Review a fixed request, then perform one bounded, locally reviewed read."""
    if not all(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)):
        raise BridgeError("An independent local interactive terminal is required")
    if sys.platform != "win32":
        raise BridgeError("Windows is required")
    print("Paste the read request JSON on one line (no private information):",
          file=sys.stderr, flush=True)
    raw = sys.stdin.readline(MAX_REQUEST_BYTES + 1)
    if not raw.endswith("\n"):
        raise BridgeError("Incomplete or oversized request")
    operation = validate_request(raw)
    _validate_route(operation)
    _, scope, timeout, description = READS[operation]
    print(
        f"Read: {description}. Scope: {scope}.\n"
        f"Timeout: {timeout} seconds. No elevation, settings change, storage or upload.\n"
        "Continue only if this is your intended device/account, you have authority,\n"
        "the checkout and Python are trusted, and no assistant or remote service\n"
        "can see this terminal before you review the result.\n"
        "Type READ to consent to this exact collection, or anything else to stop:",
        file=sys.stderr, flush=True,
    )
    if sys.stdin.readline(6) != "READ\n":
        raise BridgeError("Read not approved")
    result: dict[str, object] = {
        "schema_version": 1,
        "operation": operation,
        "scope": scope,
        "authorization": "none",
    }
    if operation == OPERATION:
        result.update(state="observed", observed=_read_pointer_speed())
    else:
        result.update(state="summarized", summary=_diagnostic_summary(operation))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    discovery = commands.add_parser("describe")
    discovery.add_argument("operation", nargs="?", choices=tuple(READS), default=OPERATION)
    commands.add_parser("collect")
    args = parser.parse_args()
    try:
        result = describe(args.operation) if args.command == "describe" else collect()
    except (BridgeError, LibraryError, OSError, UnicodeError, KeyboardInterrupt):
        print("Read bridge stopped: request, route, consent or collection unavailable.",
              file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    if args.command == "collect":
        print("Review locally. Share only the intended result manually if you agree.",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
