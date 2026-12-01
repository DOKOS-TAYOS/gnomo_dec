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
