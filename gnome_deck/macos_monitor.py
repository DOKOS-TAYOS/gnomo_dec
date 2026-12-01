"""Collect bounded, privacy-minimized macOS performance summaries."""
from __future__ import annotations

import argparse
import ctypes
import json
import re
import subprocess
import sys
import time
from typing import Any

from .macos_diagnostics import DiagnosticError, _battery
from .sampling import MAX_SAMPLES, summarize

MAX_BYTES = 16 * 1024
MAX_VALUE = 2**63 - 1
MAX_TICK = 2**32 - 1
CPU_LOAD_INFO = 3
CPU_STATES = 4
PAGE_HEADER = re.compile(r"Mach Virtual Memory Statistics: \(page size of ([0-9]{1,6}) bytes\)", re.ASCII)
PAGE_COUNT = re.compile(r"[ \t]*([0-9]{1,20})\.[ \t]*", re.ASCII)
MEMORY_FIELDS = {
    "Pages free": "memory_free_pages_bytes",
    "Pages wired down": "memory_wired_bytes",
    "Pages occupied by compressor": "memory_compressor_bytes",
}


def _task_port(lib: Any) -> int:
    return ctypes.c_uint32.in_dll(lib, "mach_task_self_").value


def _cpu_ticks() -> tuple[int, ...] | None:
    """Read HOST_CPU_LOAD_INFO and release the acquired host send right."""
    try:
        lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        host_self = lib.mach_host_self
        host_self.argtypes = ()
        host_self.restype = ctypes.c_uint32
        getter = lib.host_statistics
        getter.argtypes = (ctypes.c_uint32, ctypes.c_int,
                           ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_uint32))
        getter.restype = ctypes.c_int
        release = lib.mach_port_deallocate
        release.argtypes = (ctypes.c_uint32, ctypes.c_uint32)
        release.restype = ctypes.c_int
        task = _task_port(lib)
        if not task:
            return None
        host = host_self()
        if not host or host == MAX_TICK:
            return None
        ticks = (ctypes.c_uint32 * CPU_STATES)()
        count = ctypes.c_uint32(CPU_STATES)
        try:
            status = getter(host, CPU_LOAD_INFO,
                            ctypes.cast(ticks, ctypes.POINTER(ctypes.c_int32)),
                            ctypes.byref(count))
        finally:
            released = release(task, host)
        if status != 0 or count.value != CPU_STATES or released != 0:
            return None
        return tuple(ticks)
    except (OSError, AttributeError, ValueError):
        return None


def cpu_active_percent(before: tuple[int, ...] | None,
                       after: tuple[int, ...] | None) -> float | None:
    """Aggregate user, system and nice ticks; reject ambiguous wrap/reset."""
    if before is None or after is None:
        return None
    if len(before) != CPU_STATES or len(after) != CPU_STATES:
        return None
    if any(type(value) is not int or not 0 <= value <= MAX_TICK
           for value in (*before, *after)):
        return None
    delta = tuple(b - a for a, b in zip(before, after))
    total = sum(delta)
    if total <= 0 or any(value < 0 for value in delta):
        return None
    return 100 * (delta[0] + delta[1] + delta[3]) / total


def parse_memory(raw: bytes) -> dict[str, int | None]:
    """Normalize selected vm_stat snapshot page counts, not cumulative rates."""
    result: dict[str, int | None] = dict.fromkeys(MEMORY_FIELDS.values())
    if len(raw) > MAX_BYTES:
        return result
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeError:
        return result
    if not lines:
        return result
    header = PAGE_HEADER.fullmatch(lines[0].strip())
    if header is None:
        return result
    page_size = int(header.group(1))
    if page_size not in (4096, 16384):
        return result
    seen: set[str] = set()
    for line in lines[1:]:
        # A second snapshot is ambiguous, not a continuation of the first.
        if line.strip().startswith("Mach Virtual Memory Statistics:"):
            return dict.fromkeys(result)
        key, separator, value = line.partition(":")
        if not separator or key not in MEMORY_FIELDS:
            continue
        field = MEMORY_FIELDS[key]
        match = PAGE_COUNT.fullmatch(value)
        if key in seen or match is None:
            result[field] = None
        else:
            number = int(match.group(1)) * page_size
            result[field] = number if number <= MAX_VALUE else None
        seen.add(key)
    return result


def _memory() -> dict[str, int | None]:
    try:
        result = subprocess.run(
            ["/usr/bin/vm_stat"], stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=5, check=False,
            env={"LC_ALL": "C", "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return parse_memory(b"")
    return parse_memory(result.stdout if result.returncode == 0 else b"")


def collect(sample_count: int = 6, interval_seconds: int = 2, *,
            include_battery: bool = False) -> dict[str, Any]:
    """Collect on the calling macOS environment after separate operator consent."""
    if sys.platform != "darwin":
        raise DiagnosticError("macOS is required")
    if (type(sample_count) is not int or not 1 <= sample_count <= MAX_SAMPLES
            or type(interval_seconds) is not int or not 1 <= interval_seconds <= 10
            or type(include_battery) is not bool):
        raise DiagnosticError("Invalid collection bounds")
    values: dict[str, list[int | float | None]] = {
        "cpu_active_percent": [],
        **{field: [] for field in MEMORY_FIELDS.values()},
        "battery_percent": [],
    }
    sources = {"ac": 0, "battery": 0, "unknown": 0}
    start = time.monotonic_ns()
    previous = _cpu_ticks()
    for _ in range(sample_count):
        time.sleep(interval_seconds)
        current = _cpu_ticks()
        values["cpu_active_percent"].append(cpu_active_percent(previous, current))
        previous = current
        memory = _memory()
        for field in MEMORY_FIELDS.values():
            values[field].append(memory[field])
        if include_battery:
            battery = _battery()
            source = battery["power_source"]
            sources[source if source in ("ac", "battery") else "unknown"] += 1
            charge = battery["battery_percent"]
            values["battery_percent"].append(charge if type(charge) is int else None)
        else:
            values["battery_percent"].append(None)
    elapsed = (time.monotonic_ns() - start) // 1_000_000
    return {
        "schema_version": 1,
        "platform": "macos",
        "scope": "calling_environment",
        "sample_count": sample_count,
        "requested_interval_seconds": interval_seconds,
        "elapsed_ms": elapsed,
        "battery_requested": include_battery,
        "power_source_counts": sources if include_battery else None,
        "metrics": {
            field: summarize(samples, include_battery or field != "battery_percent")
            for field, samples in values.items()
        },
        "authorization": "none",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=6)
    parser.add_argument("--interval", type=int, default=2)
    parser.add_argument("--battery", action="store_true")
    args = parser.parse_args()
    try:
        result = collect(args.samples, args.interval, include_battery=args.battery)
    except (DiagnosticError, KeyboardInterrupt):
        print("macOS monitoring rejected or interrupted.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
