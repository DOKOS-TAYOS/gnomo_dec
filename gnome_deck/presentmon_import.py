"""Import a conservative subset of PresentMon CSVs and compare local trials."""
from __future__ import annotations

import argparse
import copy
import csv
import io
import json
import re
import sys
from decimal import Decimal, ROUND_HALF_UP, localcontext
from pathlib import Path
from typing import Any

from .frame_comparison import (
    MAX_FRAMES, MAX_INTERVAL_US, MIN_FRAMES, ComparisonError, compare, read_experiment,
)

MAX_CSV_BYTES = 16 * 1024 * 1024
MAX_COLUMNS = 128
# Fixed-point decimal, bounded precision; no NaN, infinity or huge exponents.
NUMBER = re.compile(r"[0-9]{1,12}(?:\.[0-9]{1,15})?", re.ASCII)
PID = re.compile(r"[0-9]{1,10}", re.ASCII)
CHAIN = re.compile(r"0[xX][0-9a-fA-F]{1,16}", re.ASCII)
CONTINUITY_TOLERANCE_US = Decimal(10)


def _decimal(value: str) -> Decimal:
    if not NUMBER.fullmatch(value):
        raise ComparisonError("Invalid or missing numeric capture field")
    return Decimal(value)


def _identity(row: list[str], columns: dict[str, int]) -> tuple[str, int, int]:
    app = row[columns["application"]]
    pid = row[columns["processid"]]
    chain = row[columns["swapchainaddress"]]
    if (
        not app or len(app) > 1024 or any(ord(char) < 32 for char in app)
        or not PID.fullmatch(pid) or not 1 <= int(pid) <= 2**32 - 1
        or not CHAIN.fullmatch(chain) or int(chain, 16) == 0
    ):
        raise ComparisonError("Missing or ambiguous capture identity")
    return app, int(pid), int(chain, 16)


def parse_capture(raw: bytes) -> list[int]:
    """Accept one presented-frame stream, without filtering or guessing columns."""
    if len(raw) > MAX_CSV_BYTES:
        raise ComparisonError("Capture exceeds size limit")
    try:
        text = raw.decode("utf-8-sig")
        if "\0" in text:
            raise ComparisonError("Unsupported capture encoding")
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        header = next(reader, [])
        normalized = [name.casefold() for name in header]
        if (
            not 1 <= len(header) <= MAX_COLUMNS
            or any(not name or len(name) > 128 for name in normalized)
            or len(set(normalized)) != len(header)
        ):
            raise ComparisonError("Invalid or duplicate capture columns")
        columns = {name: index for index, name in enumerate(normalized)}
        required = {"application", "processid", "swapchainaddress", "msbetweenpresents"}
        timestamp_fields = {"timeinseconds", "timeinms"} & columns.keys()
        if not required <= columns.keys() or len(timestamp_fields) != 1:
            raise ComparisonError("Unsupported capture schema")
        timestamp = next(iter(timestamp_fields))
        time_scale = 1_000_000 if timestamp == "timeinseconds" else 1000
        identity: tuple[str, int, int] | None = None
        previous: Decimal | None = None
        intervals: list[int] = []
        with localcontext() as context:
            context.prec = 40
            for row in reader:
                if len(row) != len(header):
                    raise ComparisonError("Malformed capture row")
                current_identity = _identity(row, columns)
                if identity is not None and current_identity != identity:
                    raise ComparisonError("Multiple capture identities or swap chains")
                identity = current_identity
                if "frametype" in columns and row[columns["frametype"]] != "Application":
                    raise ComparisonError("Unsupported frame type")
                current = _decimal(row[columns[timestamp]]) * time_scale
                if previous is not None:
                    measured = _decimal(row[columns["msbetweenpresents"]]) * 1000
                    delta = current - previous
                    if delta <= 0 or abs(delta - measured) > CONTINUITY_TOLERANCE_US:
                        raise ComparisonError("Capture ordering or continuity mismatch")
                    if not 1 <= measured <= MAX_INTERVAL_US:
                        raise ComparisonError("Frame interval outside supported range")
                    intervals.append(int(measured.to_integral_value(rounding=ROUND_HALF_UP)))
                    if len(intervals) > MAX_FRAMES:
                        raise ComparisonError("Capture exceeds interval limit")
                # Always omit the boundary interval before the first recorded present.
                previous = current
        if len(intervals) < MIN_FRAMES:
            raise ComparisonError("Insufficient contiguous frame intervals")
        return intervals
    except (UnicodeError, csv.Error):
        raise ComparisonError("Malformed or unsupported capture CSV") from None


def read_capture(path: Path) -> list[int]:
    if not path.is_file():
        raise ComparisonError("Expected an explicitly selected local capture file")
    with path.open("rb") as stream:
        return parse_capture(stream.read(MAX_CSV_BYTES + 1))


def compare_captures(
    template: Any, captures: list[tuple[int, int, Path]],
) -> dict[str, Any]:
    """Populate only explicit candidate/repeat slots; metadata never supplies paths."""
    compare(template)  # Reuse canonical schema validation before opening any captures.
    if template["stream"] != "presented":
        raise ComparisonError("Importer supports presented intervals only")
    if any(run is not None for candidate in template["candidates"] for run in candidate["runs"]):
        raise ComparisonError("Capture template must contain only empty repeat slots")
    result = copy.deepcopy(template)
    candidates = {row["id"]: row for row in result["candidates"]}
    slots: set[tuple[int, int]] = set()
    paths: set[Path] = set()
    # Check all mappings before opening capture contents.
    resolved: list[tuple[int, int, Path]] = []
    for row_id, slot, path in captures:
        if (
            type(row_id) is not int or row_id not in candidates
            or type(slot) is not int or not 1 <= slot <= result["repeats"]
            or (row_id, slot) in slots
        ):
            raise ComparisonError("Invalid or duplicate capture mapping")
        slots.add((row_id, slot))
        target = path.resolve(strict=True)
        if target in paths:
            raise ComparisonError("Capture file reused across repeat slots")
        paths.add(target)
        resolved.append((row_id, slot, target))
    for row_id, slot, target in resolved:
        candidates[row_id]["runs"][slot - 1] = read_capture(target)
    return compare(result)


def _mapping(values: list[str]) -> tuple[int, int, Path]:
    row_id, slot, path = values
    if row_id not in "12345678" or len(row_id) != 1 or slot not in "12345678" or len(slot) != 1:
        raise ComparisonError("Invalid capture mapping identifiers")
    return int(row_id), int(slot), Path(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    single = commands.add_parser("normalize")
    single.add_argument("capture", type=Path)
    batch = commands.add_parser("compare")
    batch.add_argument("template", type=Path)
    batch.add_argument("--capture", nargs=3, action="append", default=[],
                       metavar=("ID", "REPEAT", "CSV"))
    args = parser.parse_args()
    try:
        if args.command == "normalize":
            result: Any = read_capture(args.capture)
        else:
            result = compare_captures(read_experiment(args.template),
                                      [_mapping(values) for values in args.capture])
    except (ComparisonError, OSError, RuntimeError):
        print("Capture or experiment rejected; inspect the local inputs.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
