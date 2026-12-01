"""Validate local Windows inventory JSON and emit a privacy-minimized summary."""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

MAX_BYTES = 1024 * 1024
UTC_TIMESTAMP = re.compile(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,7}))?(?:Z|\+00:00)")
# Exact fields from tools/windows/inventory.ps1 (schema 1).
SECTIONS: dict[str, dict[str, type]] = {
    "os": dict(Caption=str, Version=str, BuildNumber=str, OSArchitecture=str),
    "system": dict(Manufacturer=str, Model=str, TotalPhysicalMemory=int),
    "cpu": dict(Name=str, NumberOfCores=int, NumberOfLogicalProcessors=int),
    "gpu": dict(Name=str, DriverVersion=str),
    "fixed_storage": dict(Size=int, FreeSpace=int),
}


class InventoryError(ValueError):
    """Invalid or unsupported inventory; messages exclude supplied values."""


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise InventoryError("Duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(_: str) -> Any:
    raise InventoryError("Non-finite JSON number")


def _exact_object(value: Any, keys: set[str]) -> bool:
    return isinstance(value, dict) and value.keys() == keys


def validate_snapshot(snapshot: Any) -> None:
    """Reject unknown fields; null values and partial sections remain unknown."""
    if not _exact_object(snapshot, {"schema_version", "collected_at_utc", *SECTIONS}):
        raise InventoryError("Unexpected inventory fields")
    if type(snapshot["schema_version"]) is not int or snapshot["schema_version"] != 1:
        raise InventoryError("Unsupported inventory schema")
    try:
        stamp = snapshot["collected_at_utc"]
        match = UTC_TIMESTAMP.fullmatch(stamp) if isinstance(stamp, str) else None
        if match is None:
            raise ValueError
        # PowerShell emits seven fractional digits; Python 3.10 accepts six.
        fraction = (match.group(2) or "").ljust(6, "0")[:6]
        datetime.fromisoformat(f"{match.group(1)}.{fraction}+00:00")
    except (ValueError, OverflowError):
        raise InventoryError("Invalid UTC collection timestamp") from None
    for name, fields in SECTIONS.items():
        section = snapshot[name]
        if not isinstance(section, dict):
            raise InventoryError(f"Invalid {name} section")
        status = section.get("status")
        keys = {"status", "items"}
        if status == "unavailable":
            if (
                not _exact_object(section, keys | {"error_type"})
                or section["items"] != []
                or not isinstance(section["error_type"], str)
            ):
                raise InventoryError(f"Invalid unavailable {name} section")
            continue
        if status != "ok" or not _exact_object(section, keys) or not isinstance(section["items"], list):
            raise InventoryError(f"Invalid {name} section")
        if name in {"os", "system"} and len(section["items"]) > 1:
            raise InventoryError(f"Unexpected {name} record count")
        for item in section["items"]:
            if not _exact_object(item, set(fields)):
                raise InventoryError(f"Unexpected {name} item fields")
            for field, kind in fields.items():
                value = item[field]
                if value is None:
                    continue
                if type(value) is not kind or (kind is int and not 0 <= value <= 2**64 - 1):
                    raise InventoryError(f"Invalid {name} field: {field}")
            if (
                name == "fixed_storage"
                and item["Size"] is not None
                and item["FreeSpace"] is not None
                and item["FreeSpace"] > item["Size"]
            ):
                raise InventoryError("Free storage exceeds capacity")


def read_snapshot(path: Path) -> dict[str, Any]:
    """Read an explicitly supplied local file; never follow paths in its contents."""
    if not path.is_file():
        raise InventoryError("Inventory must be a regular file")
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise InventoryError("Inventory exceeds size limit")
    try:
        snapshot = json.loads(
            data.decode("utf-8-sig"), object_pairs_hook=_unique,
            parse_constant=_reject_constant,
        )
    except (UnicodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, InventoryError):
            raise
        raise InventoryError("Malformed inventory JSON") from None
    validate_snapshot(snapshot)
    return snapshot


def _total(items: list[dict[str, Any]], field: str) -> int | None:
    values = [item[field] for item in items]
    return sum(values) if values and all(value is not None for value in values) else None


def summarize(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Emit counts and capacities only; never reproduce input-supplied strings."""
    validate_snapshot(snapshot)
    sections: dict[str, Any] = {}
    for name in SECTIONS:
        section = snapshot[name]
        items = section["items"]
        state = (
            "unavailable" if section["status"] == "unavailable"
            else "observed" if items else "empty"
        )
        sections[name] = {"state": state, "count": len(items) if state != "unavailable" else None}
    ram = _total(snapshot["system"]["items"], "TotalPhysicalMemory")
    cpu = snapshot["cpu"]["items"]
    disks = snapshot["fixed_storage"]["items"]
    return {
        "schema_version": 1,
        "sections": sections,
        "memory_bytes": ram,
        "cpu_cores": _total(cpu, "NumberOfCores"),
        "logical_processors": _total(cpu, "NumberOfLogicalProcessors"),
        "fixed_volume_capacity_bytes": _total(disks, "Size"),
        "fixed_volume_free_bytes": _total(disks, "FreeSpace"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Explicit local UTF-8 inventory JSON file")
    args = parser.parse_args()
    try:
        result = summarize(read_snapshot(args.snapshot))
    except InventoryError as exc:
        print(f"Inventory rejected: {exc}", file=sys.stderr)
        return 2
    except OSError:
        print("Inventory could not be read", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
