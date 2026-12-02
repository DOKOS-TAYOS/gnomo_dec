"""Compare repeated fixed-workload trials using explicit units and constraints."""
from __future__ import annotations

import argparse
import statistics
import json
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

from .frame_comparison import ComparisonError, read_experiment
from .pareto import compare_baseline, frontier, spread

MAX_VALUE = 10**15
METRICS = {
    "elapsed_us": -1,
    "units_per_second": 1,
    "energy_mj": -1,
    "peak_memory_bytes": -1,
    "quality_score": 1,
}
RUN_FIELDS = {
    "elapsed_us": (1, MAX_VALUE),
    "completed_units": (0, 10**9),
    "energy_mj": (0, MAX_VALUE),
    "peak_memory_bytes": (0, MAX_VALUE),
    "quality_score": (0, 100),
}
STATES = ("passed", "failed", "unknown")


def _integer(value: Any, minimum: int, maximum: int) -> bool:
    return type(value) is int and minimum <= value <= maximum


def _object(value: Any, keys: set[str]) -> bool:
    return isinstance(value, dict) and value.keys() == keys


def _validate(data: Any) -> None:
    if not _object(data, {
        "schema_version", "comparable", "work_units", "repeats", "baseline_id",
        "objectives", "constraints", "candidates",
    }) or not _integer(data["schema_version"], 1, 1):
        raise ComparisonError("Unexpected workload experiment schema")
    if type(data["comparable"]) is not bool:
        raise ComparisonError("Invalid comparability assertion")
    if not _integer(data["work_units"], 1, 10**9):
        raise ComparisonError("Invalid fixed workload size")
    repeats = data["repeats"]
    if not _integer(repeats, 3, 8) or not _integer(data["baseline_id"], 1, 8):
        raise ComparisonError("Invalid repeat count or baseline ID")
    objectives = data["objectives"]
    if (
        not isinstance(objectives, list) or not 1 <= len(objectives) <= len(METRICS)
        or any(type(metric) is not str or metric not in METRICS for metric in objectives)
        or len(set(objectives)) != len(objectives)
    ):
        raise ComparisonError("Invalid objectives")
    limits = data["constraints"]
    if not isinstance(limits, dict) or not limits.keys() <= METRICS.keys():
        raise ComparisonError("Unexpected constraints")
    for metric, value in limits.items():
        minimum, maximum = RUN_FIELDS.get(metric, (1, MAX_VALUE))
        if not _integer(value, minimum, maximum):
            raise ComparisonError("Invalid constraint value")

    candidates = data["candidates"]
    if not isinstance(candidates, list) or not 2 <= len(candidates) <= 8:
        raise ComparisonError("Expected two to eight candidates")
    ids: set[int] = set()
    for candidate in candidates:
        if not _object(candidate, {"id", "screening", "runs"}):
            raise ComparisonError("Unexpected candidate fields")
        row_id = candidate["id"]
        if not _integer(row_id, 1, 8) or row_id in ids:
            raise ComparisonError("Invalid or duplicate candidate ID")
        ids.add(row_id)
        if candidate["screening"] not in STATES:
            raise ComparisonError("Invalid screening state")
        runs = candidate["runs"]
        if not isinstance(runs, list) or len(runs) != repeats:
            raise ComparisonError("Expected all repeat slots")
        for run in runs:
            if run is None:
                continue
            if not _object(run, {*RUN_FIELDS, "correctness"}):
                raise ComparisonError("Unexpected trial fields")
            if run["correctness"] not in STATES:
                raise ComparisonError("Invalid correctness state")
            for metric, (minimum, maximum) in RUN_FIELDS.items():
                value = run[metric]
                if value is not None and not _integer(value, minimum, maximum):
                    raise ComparisonError("Invalid trial measurement")
    if data["baseline_id"] not in ids:
        raise ComparisonError("Baseline not among candidates")


def _measurement(run: dict[str, Any], metric: str, work_units: int) -> Fraction | None:
    if metric == "units_per_second":
        return Fraction(work_units * 1_000_000, run["elapsed_us"])
    value = run[metric]
    return None if value is None else Fraction(value)


def compare_workloads(data: Any) -> dict[str, Any]:
    """Screen correct completed trials and compute their observed Pareto frontier."""
    _validate(data)
    objectives = data["objectives"]
    limits = data["constraints"]
    requested = [metric for metric in METRICS if metric in objectives or metric in limits]
    eligible: dict[int, tuple[Fraction, ...]] = {}
    objective_samples: dict[int, dict[str, list[Fraction]] | None] = {}
    rows = []
    for candidate in data["candidates"]:
        reasons: list[str] = []
        if not data["comparable"]:
            reasons.append("comparability_unconfirmed")
        if candidate["screening"] != "passed":
            reasons.append("screening_" + candidate["screening"])
        observed = [run for run in candidate["runs"] if run is not None]
        if len(observed) != data["repeats"]:
            reasons.append("missing_trials")
        valid = []
        for run in observed:
            if run["correctness"] != "passed":
                continue
            if run["completed_units"] != data["work_units"] or run["elapsed_us"] is None:
                continue
            valid.append(run)
        if len(valid) != len(observed):
            reasons.append("incomplete_or_unverified_work")
        metrics: dict[str, Any] = {}
        medians: dict[str, Fraction] = {}
        samples: dict[str, list[Fraction]] = {}
        for metric in requested:
            values = [
                value for run in valid
                if (value := _measurement(run, metric, data["work_units"])) is not None
            ]
            if metric in objectives:
                samples[metric] = values
            if len(values) != len(valid):
                reasons.append("missing_" + metric)
            if metric in limits and any(
                METRICS[metric] * value < METRICS[metric] * limits[metric] for value in values
            ):
                reasons.append("constraint_not_met_" + metric)
            metrics[metric] = {
                "observed_trials": len(values),
                "missing_trials": data["repeats"] - len(values),
                "spread": spread(values),
            }
            if values:
                medians[metric] = statistics.median(values)
        objective_samples[candidate["id"]] = None
        if not reasons:
            objective_samples[candidate["id"]] = samples
            eligible[candidate["id"]] = tuple(
                METRICS[metric] * medians[metric] for metric in objectives
            )
        rows.append({
            "id": candidate["id"],
            "observed_trials": len(observed),
            "valid_completed_trials": len(valid),
            "missing_trials": data["repeats"] - len(observed),
            "metrics": metrics,
            "eligible": not reasons,
            "exclusion_reasons": reasons,
        })

    ids = frontier(eligible)
    return {
        "schema_version": 1,
        "work_units": data["work_units"],
        "baseline_id": data["baseline_id"],
        "comparability_asserted": data["comparable"],
        "requested_trials": data["repeats"],
        "objectives": objectives.copy(),
        "constraints": limits.copy(),
        "status": "observed_frontier" if ids else "no_eligible_candidates",
        "frontier_ids": ids,
        "baseline_comparison": compare_baseline(
            data["baseline_id"], objective_samples, {metric: METRICS[metric] for metric in objectives},
        ),
        "candidates": rows,
        "authorization": "none",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("experiment", nargs="?", type=Path, help="Explicit local workload experiment JSON")
    source.add_argument("--template", type=int, metavar="WORK_UNITS", help="Print an empty fixed-workload experiment")
    parser.add_argument("--objective", action="append", choices=tuple(METRICS), help="Template objective; repeat for multiple metrics")
    args = parser.parse_args()
    if args.template is not None and not args.objective:
        parser.error("--template requires at least one --objective")
    if args.template is None and args.objective:
        parser.error("--objective requires --template")
    try:
        if args.template is not None:
            result = {
                "schema_version": 1,
                "comparable": False,
                "work_units": args.template,
                "repeats": 3,
                "baseline_id": 1,
                "objectives": args.objective,
                "constraints": {},
                "candidates": [
                    {"id": candidate_id, "screening": "unknown", "runs": [None] * 3}
                    for candidate_id in (1, 2)
                ],
            }
            _validate(result)
        else:
            result = compare_workloads(read_experiment(args.experiment))
    except (ComparisonError, OSError):
        print("Experiment unavailable or rejected; inspect the local input.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
