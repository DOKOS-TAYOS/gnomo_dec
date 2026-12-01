"""Collect bounded, privacy-minimized Linux performance summaries."""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from pathlib import Path
from typing import Any

from .linux_diagnostics import DiagnosticError, _memory, _read_text

MAX_SAMPLES = 30
MAX_COUNTER = 2**64 - 1
UNSIGNED = re.compile(r"[0-9]{1,20}", re.ASCII)
SIGNED = re.compile(r"-?[0-9]{1,20}", re.ASCII)
PERCENT = re.compile(r"([0-9]{1,3})(?:\.([0-9]{1,2}))?", re.ASCII)


def _text(path: str) -> str | None:
    try:
        return _read_text(Path(path))
    except (OSError, UnicodeError, DiagnosticError):
        return None


def _integer(text: str | None, minimum: int, maximum: int) -> int | None:
    if text is None or not SIGNED.fullmatch(text.strip()):
        return None
    value = int(text.strip())
    return value if minimum <= value <= maximum else None


def parse_cpu(text: str | None) -> tuple[int, ...] | None:
    """First eight aggregate CPU counters; guest counters overlap user/nice."""
    if text is None:
        return None
    rows = [line.split()[1:] for line in text.splitlines()
            if line.split() and line.split()[0] == "cpu"]
    if len(rows) != 1 or len(rows[0]) < 8:
        return None
    fields = rows[0][:8]
    if not all(UNSIGNED.fullmatch(value) for value in fields):
        return None
    counters = tuple(map(int, fields))
    return counters if all(value <= MAX_COUNTER for value in counters) else None


def cpu_active_percent(before: tuple[int, ...] | None,
                       after: tuple[int, ...] | None) -> float | None:
    """User, nice, system, IRQ and softirq time divided by total elapsed ticks."""
    if before is None or after is None:
        return None
    delta = tuple(b - a for a, b in zip(before, after))
    total = sum(delta)
    if total <= 0 or any(value < 0 for value in delta):
        return None
    return 100 * sum(delta[i] for i in (0, 1, 2, 5, 6)) / total


def parse_memory_pressure(text: str | None) -> float | None:
    """Kernel PSI memory 'some avg10' percentage, not RAM utilization."""
    if text is None:
        return None
    rows = [line.split()[1:] for line in text.splitlines()
            if line.split() and line.split()[0] == "some"]
    if len(rows) != 1:
        return None
    values = [field[6:] for field in rows[0] if field.startswith("avg10=")]
    if len(values) != 1 or not PERCENT.fullmatch(values[0]):
        return None
    value = float(values[0])
    return value if 0 <= value <= 100 else None


def _optional_index(value: int | None, maximum: int) -> bool:
    return value is None or (type(value) is int and 0 <= value <= maximum)


def _temperature(zone: int) -> int | None:
    return _integer(_text(f"/sys/class/thermal/thermal_zone{zone}/temp"),
                    -273_150, 1_000_000)


def _battery(index: int) -> dict[str, int | None]:
    root = f"/sys/class/power_supply/BAT{index}"
    result: dict[str, int | None] = {
        "battery_percent": None,
        "battery_power_uw": None,
        "battery_energy_remaining_uwh": None,
    }
    kind = _text(root + "/type")
    present = _integer(_text(root + "/present"), 0, 1)
    if kind is None or kind.strip() != "Battery" or present != 1:
        return result
    for field, attr, maximum in (
        ("battery_percent", "capacity", 100),
        ("battery_power_uw", "power_now", MAX_COUNTER),
        ("battery_energy_remaining_uwh", "energy_now", MAX_COUNTER),
    ):
        result[field] = _integer(_text(root + "/" + attr), 0, maximum)
    # Reject readings if the battery is no longer reported present.
    if _integer(_text(root + "/present"), 0, 1) != 1:
        return dict.fromkeys(result)
    return result


def _summarize(values: list[int | float | None], requested: bool = True) -> dict[str, Any]:
    observed = [value for value in values if value is not None]
    state = ("not_requested" if not requested else "unavailable" if not observed
             else "partial" if len(observed) < len(values) else "observed")
    return {
        "state": state,
        "observed_samples": len(observed),
        "missing_samples": len(values) - len(observed),
        "min": min(observed) if observed else None,
        "mean": statistics.mean(observed) if observed else None,
        "max": max(observed) if observed else None,
    }


def collect(sample_count: int = 6, interval_seconds: int = 2, *,
            thermal_zone: int | None = None, battery_index: int | None = None) -> dict[str, Any]:
    """Collect on the calling Linux environment; caller must verify target and consent."""
    if sys.platform != "linux":
        raise DiagnosticError("Linux is required")
    if (type(sample_count) is not int or not 1 <= sample_count <= MAX_SAMPLES
            or type(interval_seconds) is not int or not 1 <= interval_seconds <= 10
            or not _optional_index(thermal_zone, 63)
            or not _optional_index(battery_index, 7)):
        raise DiagnosticError("Invalid collection bounds")
    values: dict[str, list[int | float | None]] = {
        "cpu_active_percent": [],
        "memory_available_bytes": [],
        "memory_pressure_some_avg10_percent": [],
        "thermal_zone_temperature_mc": [],
        "battery_percent": [],
        "battery_power_uw": [],
        "battery_energy_remaining_uwh": [],
    }
    start = time.monotonic_ns()
    previous = parse_cpu(_text("/proc/stat"))
    for _ in range(sample_count):
        time.sleep(interval_seconds)
        current = parse_cpu(_text("/proc/stat"))
        values["cpu_active_percent"].append(cpu_active_percent(previous, current))
        previous = current
        values["memory_available_bytes"].append(_memory()["memory_available_bytes"])
        values["memory_pressure_some_avg10_percent"].append(
            parse_memory_pressure(_text("/proc/pressure/memory")))
        values["thermal_zone_temperature_mc"].append(
            _temperature(thermal_zone) if thermal_zone is not None else None)
        battery = _battery(battery_index) if battery_index is not None else {}
        for field in ("battery_percent", "battery_power_uw", "battery_energy_remaining_uwh"):
            values[field].append(battery.get(field))
    elapsed = (time.monotonic_ns() - start) // 1_000_000
    return {
        "schema_version": 1,
        "platform": "linux",
        "scope": "calling_environment",
        "sample_count": sample_count,
        "requested_interval_seconds": interval_seconds,
        "elapsed_ms": elapsed,
        "thermal_zone": thermal_zone,
        "battery_index": battery_index,
        "metrics": {
            field: _summarize(samples, (
                thermal_zone is not None if field.startswith("thermal_")
                else battery_index is not None if field.startswith("battery_")
                else True
            ))
            for field, samples in values.items()
        },
        "authorization": "none",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=6)
    parser.add_argument("--interval", type=int, default=2)
    parser.add_argument("--thermal-zone", type=int)
    parser.add_argument("--battery-index", type=int)
    args = parser.parse_args()
    try:
        result = collect(args.samples, args.interval,
                         thermal_zone=args.thermal_zone, battery_index=args.battery_index)
    except (DiagnosticError, KeyboardInterrupt):
        print("Linux monitoring rejected or interrupted.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
