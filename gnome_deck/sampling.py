"""Common descriptive summaries for short platform-specific monitors."""
from __future__ import annotations

import statistics
from typing import Any

MAX_SAMPLES = 30


def summarize(values: list[int | float | None], requested: bool = True) -> dict[str, Any]:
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
