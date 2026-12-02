"""Compare bounded, normalized frame-interval trials without changing settings."""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

from .pareto import compare_baseline, frontier as _frontier, spread as _spread

MAX_BYTES = 8 * 1024 * 1024
MIN_FRAMES = 120
MAX_FRAMES = 10_000
MAX_INTERVAL_US = 60_000_000
STREAMS = ("presented", "displayed")


class ComparisonError(ValueError):
    """Invalid or unsupported evidence; messages omit input-supplied values."""


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ComparisonError("Duplicate JSON field")
        result[key] = value
    return result


def _object(value: Any, keys: set[str]) -> bool:
    return isinstance(value, dict) and value.keys() == keys


def _integer(value: Any, minimum: int, maximum: int) -> bool:
    return type(value) is int and minimum <= value <= maximum


def read_experiment(path: Path) -> Any:
    """Read an explicitly selected local JSON file with a fixed size limit."""
    if not path.is_file():
        raise ComparisonError("Expected a regular local file")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ComparisonError("Experiment exceeds input limit")
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
    except (UnicodeError, RecursionError, ValueError):
        raise ComparisonError("Malformed or duplicate-key JSON") from None


def _validate(data: Any) -> None:
    if not _object(data, {
        "schema_version", "stream", "comparable", "repeats", "baseline_id",
        "quality_objective", "constraints", "candidates",
    }) or not _integer(data["schema_version"], 1, 1):
        raise ComparisonError("Unexpected experiment schema")
    if data["stream"] not in STREAMS:
        raise ComparisonError("Unsupported frame stream")
    if type(data["comparable"]) is not bool or type(data["quality_objective"]) is not bool:
        raise ComparisonError("Invalid comparison metadata")
    repeats = data["repeats"]
    if not _integer(repeats, 3, 8) or not _integer(data["baseline_id"], 1, 8):
        raise ComparisonError("Invalid repeat count or baseline ID")
    limits = data["constraints"]
    if not _object(limits, {"min_fps", "max_p95_us", "min_quality"}):
        raise ComparisonError("Unexpected constraint fields")
    for key, lo, hi in (
        ("min_fps", 1, 1_000_000), ("max_p95_us", 1, MAX_INTERVAL_US),
        ("min_quality", 0, 100),
    ):
        if limits[key] is not None and not _integer(limits[key], lo, hi):
            raise ComparisonError("Invalid constraint value")
    if not data["quality_objective"] and limits["min_quality"] is not None:
        raise ComparisonError("Quality constraint requires a quality objective")

    candidates = data["candidates"]
    if not isinstance(candidates, list) or not 2 <= len(candidates) <= 8:
        raise ComparisonError("Expected two to eight candidates")
    ids: set[int] = set()
    for candidate in candidates:
        if not _object(candidate, {"id", "screening", "quality", "runs"}):
            raise ComparisonError("Unexpected candidate fields")
        row_id, quality = candidate["id"], candidate["quality"]
        if not _integer(row_id, 1, 8) or row_id in ids:
            raise ComparisonError("Invalid or duplicate candidate ID")
        ids.add(row_id)
        if candidate["screening"] not in ("passed", "failed", "unknown"):
            raise ComparisonError("Invalid screening state")
        if quality is not None and (
            not data["quality_objective"] or not _integer(quality, 0, 100)
        ):
            raise ComparisonError("Invalid quality rating")
        runs = candidate["runs"]
        if not isinstance(runs, list) or len(runs) != repeats:
            raise ComparisonError("Expected all repeat slots, including missing slots")
        for run in runs:
            if run is None:
                continue
            if not isinstance(run, list) or not MIN_FRAMES <= len(run) <= MAX_FRAMES:
                raise ComparisonError("Invalid frame interval count")
            if not all(_integer(value, 1, MAX_INTERVAL_US) for value in run):
                raise ComparisonError("Invalid frame interval in microseconds")
    if data["baseline_id"] not in ids:
        raise ComparisonError("Baseline not among candidates")


def _trial(intervals: list[int]) -> tuple[Fraction, int]:
    """Throughput in FPS and nearest-rank empirical p95 in microseconds."""
    count = len(intervals)
    rank = (95 * count + 99) // 100
    return Fraction(1_000_000 * count, sum(intervals)), sorted(intervals)[rank - 1]


def compare(data: Any) -> dict[str, Any]:
    """Screen candidates and compute an observed Pareto frontier, not a winner."""
    _validate(data)
    limits = data["constraints"]
    rows = []
    eligible: dict[int, tuple[Fraction, ...]] = {}
    objective_samples: dict[int, dict[str, list[Fraction]] | None] = {}
    directions = {"fps": 1, "p95_frame_time_ms": -1}
    if data["quality_objective"]:
        directions["quality"] = 1
    for candidate in data["candidates"]:
        trials = [_trial(run) for run in candidate["runs"] if run is not None]
        fps = [trial[0] for trial in trials]
        p95 = [Fraction(trial[1]) for trial in trials]
        quality = candidate["quality"]
        reasons: list[str] = []
        if not data["comparable"]:
            reasons.append("comparability_unconfirmed")
        if candidate["screening"] != "passed":
            reasons.append("screening_" + candidate["screening"])
        if len(trials) != data["repeats"]:
            reasons.append("missing_trials")
        if data["quality_objective"] and quality is None:
            reasons.append("missing_quality")
        if limits["min_fps"] is not None and any(x < limits["min_fps"] for x in fps):
            reasons.append("min_fps_not_met")
        if limits["max_p95_us"] is not None and any(x > limits["max_p95_us"] for x in p95):
            reasons.append("max_p95_not_met")
        if limits["min_quality"] is not None and quality is not None and quality < limits["min_quality"]:
            reasons.append("min_quality_not_met")
        objective_samples[candidate["id"]] = None
        if not reasons:
            values = {"fps": fps, "p95_frame_time_ms": [value / 1000 for value in p95]}
            if data["quality_objective"]:
                values["quality"] = [Fraction(quality)]
            objective_samples[candidate["id"]] = values
            vector = (statistics.median(fps), -statistics.median(p95))
            if data["quality_objective"]:
                vector += (Fraction(quality),)
            eligible[candidate["id"]] = vector
        rows.append({
            "id": candidate["id"],
            "observed_trials": len(trials),
            "missing_trials": data["repeats"] - len(trials),
            "fps": _spread(fps),
            "p95_frame_time_ms": _spread([value / 1000 for value in p95]),
            "quality": quality,
            "eligible": not reasons,
            "exclusion_reasons": reasons,
        })

    frontier = _frontier(eligible)
    return {
        "schema_version": 1,
        "stream": data["stream"],
        "baseline_id": data["baseline_id"],
        "comparability_asserted": data["comparable"],
        "quality_objective": data["quality_objective"],
        "requested_trials": data["repeats"],
        "status": "observed_frontier" if frontier else "no_eligible_candidates",
        "frontier_ids": frontier,
        "baseline_comparison": compare_baseline(data["baseline_id"], objective_samples, directions),
        "candidates": rows,
        "authorization": "none",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("experiment", nargs="?", type=Path, help="Explicit local normalized experiment JSON")
    source.add_argument("--template", choices=STREAMS, help="Print an empty experiment for the selected stream")
    parser.add_argument("--quality-objective", action="store_true", help="Include quality in a new template")
    args = parser.parse_args()
    if args.template is None and args.quality_objective:
        parser.error("--quality-objective requires --template")
    try:
        if args.template is not None:
            result = {
                "schema_version": 1,
                "stream": args.template,
                "comparable": False,
                "repeats": 3,
                "baseline_id": 1,
                "quality_objective": args.quality_objective,
                "constraints": {"min_fps": None, "max_p95_us": None, "min_quality": None},
                "candidates": [
                    {"id": candidate_id, "screening": "unknown", "quality": None, "runs": [None] * 3}
                    for candidate_id in (1, 2)
                ],
            }
            _validate(result)
        else:
            result = compare(read_experiment(args.experiment))
    except (ComparisonError, OSError):
        print("Experiment unavailable or rejected; inspect the local input.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
