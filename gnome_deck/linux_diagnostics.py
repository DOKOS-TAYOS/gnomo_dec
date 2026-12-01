"""Collect a minimal read-only snapshot of the calling Linux environment."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

MAX_BYTES = 64 * 1024
MAX_KIB = (2**63 - 1) // 1024
MEMORY_FIELDS = {
    "MemTotal": "memory_total_bytes",
    "MemAvailable": "memory_available_bytes",
    "SwapTotal": "swap_total_bytes",
    "SwapFree": "swap_free_bytes",
}
KIB = re.compile(r"[ \t]*([0-9]{1,16})[ \t]+kB[ \t]*", re.ASCII)
DISTRO_ID = re.compile(r'(?:([a-z0-9._-]+)|"([a-z0-9._-]+)"|\'([a-z0-9._-]+)\')', re.ASCII)


class DiagnosticError(ValueError):
    """Unsupported execution environment."""


def parse_memory(text: str) -> dict[str, int | None]:
    """Parse only selected kernel counters; malformed or duplicate values stay unknown."""
    result: dict[str, int | None] = dict.fromkeys(MEMORY_FIELDS.values())
    seen: set[str] = set()
    for line in text.splitlines():
        key, separator, value = line.partition(":")
        if not separator or key not in MEMORY_FIELDS:
            continue
        field = MEMORY_FIELDS[key]
        match = KIB.fullmatch(value)
        if key in seen or match is None:
            result[field] = None
        else:
            kib = int(match.group(1))
            result[field] = kib * 1024 if kib <= MAX_KIB else None
        seen.add(key)
    if result["memory_total_bytes"] == 0:
        result["memory_total_bytes"] = None
    for total, available in (
        ("memory_total_bytes", "memory_available_bytes"),
        ("swap_total_bytes", "swap_free_bytes"),
    ):
        capacity, remaining = result[total], result[available]
        if capacity is not None and remaining is not None and remaining > capacity:
            result[available] = None
    return result


def classify_distribution(text: str) -> str:
    """Recognize SteamOS without executing os-release or exporting arbitrary text."""
    lines = [line[3:] for line in text.splitlines() if line.startswith("ID=")]
    if len(lines) != 1 or len(lines[0]) > 128:
        return "unknown"
    match = DISTRO_ID.fullmatch(lines[0])
    if match is None:
        return "unknown"
    identifier = next(value for value in match.groups() if value is not None)
    return "steamos" if identifier == "steamos" else "other_linux"


def _read_text(path: Path) -> str:
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise DiagnosticError("Kernel or release input exceeds size limit")
    return raw.decode("utf-8")


def _distribution() -> str:
    try:
        try:
            content = _read_text(Path("/etc/os-release"))
        except FileNotFoundError:
            content = _read_text(Path("/usr/lib/os-release"))
        return classify_distribution(content)
    except (OSError, UnicodeError, DiagnosticError):
        return "unknown"


def _memory() -> dict[str, int | None]:
    try:
        return parse_memory(_read_text(Path("/proc/meminfo")))
    except (OSError, UnicodeError, DiagnosticError):
        return dict.fromkeys(MEMORY_FIELDS.values())


def _positive_count(value: Any) -> int | None:
    return value if type(value) is int and 1 <= value <= 2**31 - 1 else None


def collect() -> dict[str, Any]:
    """Read the current environment, not necessarily a physical host or Steam Deck."""
    if sys.platform != "linux":
        raise DiagnosticError("Linux is required")
    try:
        logical = _positive_count(os.cpu_count())
    except OSError:
        logical = None
    try:
        affinity = _positive_count(len(os.sched_getaffinity(0)))
    except (OSError, AttributeError):
        affinity = None
    if logical is not None and affinity is not None and affinity > logical:
        affinity = None
    memory = _memory()
    return {
        "schema_version": 1,
        "platform": "linux",
        "distribution": _distribution(),
        "scope": "calling_environment",
        "logical_cpus_reported": logical,
        "logical_cpus_in_affinity": affinity,
        **memory,
        "authorization": "none",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        result = collect()
    except DiagnosticError:
        print("Linux diagnostics unavailable in this environment.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
