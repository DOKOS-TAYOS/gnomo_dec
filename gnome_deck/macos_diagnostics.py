"""Collect a minimal read-only snapshot of the calling macOS environment."""
from __future__ import annotations

import argparse
import ctypes
import errno
import json
import os
import re
import subprocess
import sys
from typing import Any

MAX_CPU_COUNT = 2**31 - 1
MAX_MEMORY_BYTES = 2**63 - 1
MAX_BATTERY_OUTPUT = 16 * 1024
SYSCTL_FIELDS = {
    "hw.logicalcpu": ctypes.c_int,
    "hw.physicalcpu": ctypes.c_int,
    "hw.memsize": ctypes.c_uint64,
    "sysctl.proc_translated": ctypes.c_int,
}
BATTERY_ROW = re.compile(
    r"[ \t]*-?[ \t]*InternalBattery-[0-9]{1,3}[ \t]+"
    r"(?:\(id=[0-9]{1,20}\)[ \t]+)?([0-9]{1,3})%;",
    re.ASCII,
)


class DiagnosticError(ValueError):
    """Unsupported or invalid collection request."""


def _sysctl(name: str) -> int | None:
    """Read one fixed typed sysctl, never supply a new value."""
    value_type = SYSCTL_FIELDS.get(name)
    if value_type is None:
        raise DiagnosticError("Unsupported sysctl")
    try:
        lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
        getter = lib.sysctlbyname
        getter.argtypes = (
            ctypes.c_char_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t),
            ctypes.c_void_p, ctypes.c_size_t,
        )
        getter.restype = ctypes.c_int
        value = value_type()
        length = ctypes.c_size_t(ctypes.sizeof(value))
        ctypes.set_errno(0)
        code = getter(name.encode("ascii"), ctypes.byref(value),
                      ctypes.byref(length), None, 0)
        if code != 0:
            # Apple's Rosetta detection contract treats ENOENT as not translated.
            if name == "sysctl.proc_translated" and ctypes.get_errno() == errno.ENOENT:
                return 0
            return None
        if length.value != ctypes.sizeof(value):
            return None
        return value.value
    except (OSError, AttributeError):
        return None


def _bounded(value: Any, minimum: int, maximum: int) -> int | None:
    return value if type(value) is int and minimum <= value <= maximum else None


def classify_architecture(machine: str, translated: int | None) -> str:
    """Classify the reported execution environment, not the physical host."""
    if machine not in ("arm64", "x86_64"):
        return "unknown"
    if translated == 1:
        return "apple_silicon" if machine == "x86_64" else "unknown"
    if machine == "arm64":
        return "apple_silicon"
    return "intel" if translated == 0 else "unknown"


def parse_battery(raw: bytes) -> dict[str, int | str | None]:
    """Accept only a recognizable single, present internal battery; omit all IDs."""
    result: dict[str, int | str | None] = {
        "power_source": None,
        "battery_percent": None,
    }
    if len(raw) > MAX_BATTERY_OUTPUT:
        return result
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeError:
        return result
    if not lines:
        return result
    source = {
        "Now drawing from 'AC Power'": "ac",
        "Now drawing from 'Battery Power'": "battery",
    }.get(lines[0].strip())
    result["power_source"] = source
    # Count recognizable internal-battery labels before parsing any value.
    rows = [line for line in lines[1:] if line.lstrip(" \t-").startswith("InternalBattery-")]
    if len(rows) != 1:
        return result
    row = rows[0]
    match = BATTERY_ROW.match(row)
    if match is None or re.search(r"\bpresent: true[ \t]*$", row) is None:
        return result
    percent = int(match.group(1))
    result["battery_percent"] = _bounded(percent, 0, 100)
    return result


def _battery() -> dict[str, int | str | None]:
    """Fixed native getter only; no shell, user arguments or raw stdout export."""
    try:
        result = subprocess.run(
            ["/usr/bin/pmset", "-g", "batt"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=5, check=False,
            env={"LC_ALL": "C", "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return parse_battery(b"")
    return parse_battery(result.stdout if result.returncode == 0 else b"")


def collect(*, include_battery: bool = False) -> dict[str, Any]:
    """Read the current environment; caller must verify target and consent."""
    if sys.platform != "darwin":
        raise DiagnosticError("macOS is required")
    if type(include_battery) is not bool:
        raise DiagnosticError("Invalid battery selection")
    try:
        reported = os.uname().machine
    except OSError:
        reported = ""
    machine = reported if reported in ("arm64", "x86_64") else "unknown"
    translated = _bounded(_sysctl("sysctl.proc_translated"), 0, 1)
    logical = _bounded(_sysctl("hw.logicalcpu"), 1, MAX_CPU_COUNT)
    physical = _bounded(_sysctl("hw.physicalcpu"), 1, MAX_CPU_COUNT)
    if physical is not None and logical is not None and physical > logical:
        physical = None
    battery = _battery() if include_battery else parse_battery(b"")
    return {
        "schema_version": 1,
        "platform": "macos",
        "scope": "calling_environment",
        "machine_reported": machine,
        "architecture": classify_architecture(machine, translated),
        "rosetta_translated": None if translated is None else bool(translated),
        "logical_cpus_reported": logical,
        "physical_cpus_reported": physical,
        "memory_total_bytes": _bounded(_sysctl("hw.memsize"), 1, MAX_MEMORY_BYTES),
        "battery_requested": include_battery,
        **battery,
        "authorization": "none",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--battery", action="store_true")
    args = parser.parse_args()
    try:
        result = collect(include_battery=args.battery)
    except (DiagnosticError, KeyboardInterrupt):
        print("macOS diagnostic rejected or interrupted.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
