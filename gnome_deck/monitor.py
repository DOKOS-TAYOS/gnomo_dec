"""Validate and summarize a bounded local Windows performance trace."""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

MAX_BYTES = 64 * 1024
MAX_SAMPLES = 30
MAX_EVENTS = 8
MAX_UINT64 = 2**64 - 1
METRICS = {
    "cpu_percent": 100,
    "memory_available_bytes": MAX_UINT64,
    "disk_bytes_per_second": MAX_UINT64,
    "gpu_max_instance_percent": 100,
}


class MonitorError(ValueError):
    """Invalid or unsupported trace; never echo input values."""


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise MonitorError("Duplicate JSON key")
        result[key] = value
    return result


def _integer(value: Any, minimum: int, maximum: int) -> bool:
    return type(value) is int and minimum <= value <= maximum


def validate_trace(trace: Any) -> None:
    """Accept only the numeric, versioned schema emitted by monitor.ps1."""
    keys = {"schema_version", "requested_samples", "interval_seconds", "gpu_requested", "samples"}
    if not isinstance(trace, dict) or trace.keys() != keys:
        raise MonitorError("Unexpected trace fields")
    if not _integer(trace["schema_version"], 1, 1):
        raise MonitorError("Unsupported trace schema")
    count = trace["requested_samples"]
    if not _integer(count, 1, MAX_SAMPLES):
        raise MonitorError("Invalid sample count")
    if not _integer(trace["interval_seconds"], 1, 10):
        raise MonitorError("Invalid sample interval")
    if type(trace["gpu_requested"]) is not bool:
        raise MonitorError("Invalid GPU selection")
    samples = trace["samples"]
    if not isinstance(samples, list) or len(samples) != count:
        raise MonitorError("Incomplete or invalid sample array")
    previous = -1
    for sample in samples:
        if not isinstance(sample, dict) or sample.keys() != {"elapsed_ms", *METRICS}:
            raise MonitorError("Unexpected sample fields")
        elapsed = sample["elapsed_ms"]
        if not _integer(elapsed, 0, MAX_UINT64) or elapsed <= previous:
            raise MonitorError("Invalid or non-increasing elapsed time")
        previous = elapsed
        for metric, maximum in METRICS.items():
            value = sample[metric]
            if value is not None and not _integer(value, 0, maximum):
                raise MonitorError(f"Invalid measurement: {metric}")
        if not trace["gpu_requested"] and sample["gpu_max_instance_percent"] is not None:
            raise MonitorError("GPU measurement was not requested")


def parse_trace(raw: bytes) -> dict[str, Any]:
    """Validate complete numeric JSON from a reviewed collector or local file."""
    if len(raw) > MAX_BYTES:
        raise MonitorError("Trace exceeds size limit")
    try:
        trace = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
    except (UnicodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, MonitorError):
            raise
        raise MonitorError("Malformed trace JSON") from None
    validate_trace(trace)
    return trace


def read_trace(path: Path) -> dict[str, Any]:
    """Read an explicitly selected local file with a strict size bound."""
    if not path.is_file():
        raise MonitorError("Trace must be a regular file")
    with path.open("rb") as stream:
        return parse_trace(stream.read(MAX_BYTES + 1))


def summarize(trace: dict[str, Any]) -> dict[str, Any]:
    """Summarize observed samples, not time-weighted averages or continuous peaks."""
    validate_trace(trace)
    samples = trace["samples"]
    metrics: dict[str, Any] = {}
    for metric in METRICS:
        values = [sample[metric] for sample in samples if sample[metric] is not None]
        if metric == "gpu_max_instance_percent" and not trace["gpu_requested"]:
            state = "not_requested"
        elif not values:
            state = "unavailable"
        elif len(values) < len(samples):
            state = "partial"
        else:
            state = "observed"
        metrics[metric] = {
            "state": state,
            "observed_samples": len(values),
            "missing_samples": len(samples) - len(values),
            "min": min(values) if values else None,
            "mean": statistics.mean(values) if values else None,
            "max": max(values) if values else None,
        }
    return {
        "schema_version": 1,
        "sample_count": len(samples),
        "requested_interval_seconds": trace["interval_seconds"],
        "elapsed_ms": samples[-1]["elapsed_ms"],
        "sample_span_ms": samples[-1]["elapsed_ms"] - samples[0]["elapsed_ms"],
        "metrics": metrics,
    }


def event_brackets(trace: dict[str, Any], offsets_ms: list[int]) -> list[dict[str, Any]]:
    """Locate observations around explicit elapsed-time markers without interpolation."""
    validate_trace(trace)
    samples = trace["samples"]
    if (
        not isinstance(offsets_ms, list)
        or len(offsets_ms) > MAX_EVENTS
        or any(not _integer(offset, 0, samples[-1]["elapsed_ms"]) for offset in offsets_ms)
        or len(set(offsets_ms)) != len(offsets_ms)
    ):
        raise MonitorError("Invalid, duplicate or out-of-range event offsets")
    events: list[dict[str, Any]] = []
    for offset in sorted(offsets_ms):
        before = next((sample for sample in reversed(samples) if sample["elapsed_ms"] <= offset), None)
        after = next((sample for sample in samples if sample["elapsed_ms"] > offset), None)
        events.append({
            "event_elapsed_ms": offset,
            "at_or_before": dict(before) if before is not None else None,
            "after": dict(after) if after is not None else None,
        })
    return events


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path, help="Explicit local UTF-8 performance trace")
    parser.add_argument("--event-ms", type=int, action="append", default=[],
                        help="Approximate elapsed event offset; repeat up to eight times")
    args = parser.parse_args()
    try:
        trace = read_trace(args.trace)
        result = summarize(trace)
        if args.event_ms:
            result["event_brackets"] = event_brackets(trace, args.event_ms)
    except MonitorError as exc:
        print(f"Trace rejected: {exc}", file=sys.stderr)
        return 2
    except OSError:
        print("Trace could not be read", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
