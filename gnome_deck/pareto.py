"""Shared exact-order Pareto analysis for bounded comparison helpers."""
from __future__ import annotations

import statistics
from fractions import Fraction


def spread(values: list[Fraction]) -> dict[str, float] | None:
    """Descriptive trial spread; round only for presentation."""
    if not values:
        return None
    return {
        "min": round(float(min(values)), 3),
        "median": round(float(statistics.median(values)), 3),
        "max": round(float(max(values)), 3),
    }


def dominates(left: tuple[Fraction, ...], right: tuple[Fraction, ...]) -> bool:
    """All coordinates are oriented toward maximization."""
    return all(a >= b for a, b in zip(left, right)) and any(
        a > b for a, b in zip(left, right)
    )


def frontier(eligible: dict[int, tuple[Fraction, ...]]) -> list[int]:
    """Return all nondominated IDs, preserving exact ties."""
    if len({len(vector) for vector in eligible.values()}) > 1:
        raise ValueError("Objective dimensions differ")
    return [
        row_id for row_id, vector in sorted(eligible.items())
        if not any(dominates(other, vector) for other in eligible.values())
    ]


def compare_baseline(
    baseline_id: int,
    samples: dict[int, dict[str, list[Fraction]] | None],
    directions: dict[str, int],
) -> dict[str, object]:
    """Compare eligible objectives before rounding; never infer statistical significance.

    None denotes an excluded candidate. Directions are +1 (maximize) or -1
    (minimize); each eligible objective has one or more exact observations.
    """
    baseline = samples[baseline_id]
    comparisons = []
    for row_id, candidate in sorted(samples.items()):
        if row_id == baseline_id:
            continue
        if baseline is None or candidate is None:
            comparisons.append({
                "id": row_id,
                "relation": "baseline_ineligible" if baseline is None else "candidate_ineligible",
                "objectives": {},
            })
            continue
        objectives = {}
        signs = []
        for metric, direction in directions.items():
            before, after = baseline[metric], candidate[metric]
            delta = statistics.median(after) - statistics.median(before)
            oriented_delta = direction * delta
            signs.append(oriented_delta)
            left = [direction * x for x in before]
            right = [direction * x for x in after]
            if min(right) > max(left):
                separation = "better"
            elif max(right) < min(left):
                separation = "worse"
            elif min(left) == max(left) == min(right) == max(right):
                separation = "identical"
            else:
                separation = "overlap"
            objectives[metric] = {
                "median_delta": round(float(delta), 3),
                "median_relation": "better" if oriented_delta > 0 else
                                   "worse" if oriented_delta < 0 else "equal",
                "range_relation": separation,
            }
        better = any(x > 0 for x in signs)
        worse = any(x < 0 for x in signs)
        relation = (
            "tradeoff" if better and worse else
            "better_medians" if better else
            "worse_medians" if worse else "equal_medians"
        )
        comparisons.append({"id": row_id, "relation": relation, "objectives": objectives})
    return {"baseline_eligible": baseline is not None, "comparisons": comparisons}
