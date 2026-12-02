from __future__ import annotations

import copy
import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from typing import Any

from gnome_deck.frame_comparison import (
    MAX_BYTES, MAX_FRAMES, ComparisonError, _trial, compare, read_experiment,
)


def candidate(row_id: int, interval: int, quality: int | None = None) -> dict[str, Any]:
    return {"id": row_id, "screening": "passed", "quality": quality,
            "runs": [[interval] * 120 for _ in range(3)]}


def fixture(quality: bool = True) -> dict[str, Any]:
    return {
        "schema_version": 1, "stream": "presented", "comparable": True,
        "repeats": 3, "baseline_id": 1, "quality_objective": quality,
        "constraints": {"min_fps": 50, "max_p95_us": 20_000, "min_quality": 50 if quality else None},
        "candidates": [
            candidate(1, 20_000, 95 if quality else None),
            candidate(2, 10_000, 80 if quality else None),
            candidate(3, 15_000, 70 if quality else None),
        ],
    }


class FrameComparisonTests(unittest.TestCase):
    def test_throughput_not_mean_instantaneous_fps(self) -> None:
        fps, p95 = _trial([10_000, 30_000] * 60)
        self.assertEqual(fps, Fraction(50))
        self.assertEqual(p95, 30_000)

    def test_nearest_rank_p95_boundary(self) -> None:
        self.assertEqual(_trial([10_000] * 114 + [30_000] * 6)[1], 10_000)
        self.assertEqual(_trial([10_000] * 113 + [30_000] * 7)[1], 30_000)

    def test_quality_tradeoff_and_dominated_candidate(self) -> None:
        result = compare(fixture())
        self.assertEqual(result["frontier_ids"], [1, 2])
        self.assertTrue(all(row["eligible"] for row in result["candidates"]))
        self.assertEqual(result["authorization"], "none")

    def test_baseline_comparison_distinguishes_tradeoff_and_regression(self) -> None:
        result = compare(fixture())["baseline_comparison"]
        self.assertTrue(result["baseline_eligible"])
        row = result["comparisons"][0]
        self.assertEqual(row["relation"], "tradeoff")
        self.assertEqual(row["objectives"]["fps"], {
            "median_delta": 50.0, "median_relation": "better", "range_relation": "better",
        })
        self.assertEqual(row["objectives"]["p95_frame_time_ms"]["median_delta"], -10.0)
        self.assertEqual(row["objectives"]["quality"]["median_relation"], "worse")
        self.assertEqual(row["objectives"]["quality"]["range_relation"], "worse")

    def test_baseline_unavailable_and_exact_before_rounding(self) -> None:
        data = fixture(False)
        data["constraints"]["min_fps"] = None
        data["candidates"][1]["runs"] = [[20_000] * 119 + [20_001] for _ in range(3)]
        row = compare(data)["baseline_comparison"]["comparisons"][0]
        self.assertEqual(row["relation"], "worse_medians")
        self.assertEqual(row["objectives"]["fps"]["median_delta"], -0.0)
        self.assertEqual(row["objectives"]["fps"]["median_relation"], "worse")
        data["candidates"][0]["runs"][0] = None
        result = compare(data)["baseline_comparison"]
        self.assertFalse(result["baseline_eligible"])
        self.assertTrue(all(row["relation"] == "baseline_ineligible" and not row["objectives"]
                            for row in result["comparisons"]))

    def test_performance_only(self) -> None:
        self.assertEqual(compare(fixture(False))["frontier_ids"], [2])

    def test_identical_vectors_are_not_arbitrarily_ranked(self) -> None:
        data = fixture(False)
        data["candidates"][2] = candidate(3, 10_000)
        self.assertEqual(compare(data)["frontier_ids"], [2, 3])

    def test_one_bad_trial_fails_hard_constraint(self) -> None:
        data = fixture(False)
        data["candidates"][1]["runs"][2] = [30_000] * 120
        result = compare(data)
        row = result["candidates"][1]
        self.assertEqual(row["fps"]["median"], 100)
        self.assertEqual(row["exclusion_reasons"], ["min_fps_not_met", "max_p95_not_met"])
        self.assertNotIn(2, result["frontier_ids"])

    def test_limits_compared_before_rounding(self) -> None:
        data = fixture(False)
        data["candidates"][0]["runs"] = [[20_000] * 119 + [20_001] for _ in range(3)]
        row = compare(data)["candidates"][0]
        self.assertEqual(row["fps"]["median"], 50.0)
        self.assertEqual(row["exclusion_reasons"], ["min_fps_not_met"])

    def test_incomplete_measurements_are_not_ranked(self) -> None:
        data = fixture()
        data["candidates"][0]["runs"] = [None, None, None]
        data["candidates"][1]["runs"][0] = None
        data["candidates"][2]["quality"] = None
        result = compare(data)
        self.assertEqual(result["frontier_ids"], [])
        self.assertIsNone(result["candidates"][0]["fps"])
        self.assertEqual(result["candidates"][1]["observed_trials"], 2)
        self.assertIn("missing_quality", result["candidates"][2]["exclusion_reasons"])

    def test_unknown_or_failed_screening_excludes(self) -> None:
        data = fixture()
        data["candidates"][0]["screening"] = "failed"
        data["candidates"][1]["screening"] = "unknown"
        result = compare(data)
        self.assertEqual(result["frontier_ids"], [3])
        self.assertIn("screening_failed", result["candidates"][0]["exclusion_reasons"])
        self.assertIn("screening_unknown", result["candidates"][1]["exclusion_reasons"])

    def test_unconfirmed_comparability_returns_descriptive_only(self) -> None:
        data = fixture()
        data["comparable"] = False
        result = compare(data)
        self.assertEqual(result["status"], "no_eligible_candidates")
        self.assertEqual(result["candidates"][1]["fps"]["median"], 100)
        self.assertTrue(all("comparability_unconfirmed" in r["exclusion_reasons"] for r in result["candidates"]))

    def test_quality_constraint(self) -> None:
        data = fixture()
        data["constraints"]["min_quality"] = 90
        self.assertEqual(compare(data)["frontier_ids"], [1])

    def test_even_repeat_median_and_spread(self) -> None:
        data = fixture(False)
        data["repeats"] = 4
        for row in data["candidates"]:
            row["runs"].append([10_000] * 120)
        row = compare(data)["candidates"][0]
        self.assertEqual(row["fps"], {"min": 50.0, "median": 50.0, "max": 100.0})
        data["candidates"][0]["runs"][0] = [10_000] * 120
        row = compare(data)["candidates"][0]
        self.assertEqual(row["fps"]["median"], 75.0)
        self.assertEqual(row["p95_frame_time_ms"]["median"], 15.0)

    def test_reject_invalid_metadata_and_authority_fields(self) -> None:
        for key, value in (
            ("schema_version", True), ("stream", "mixed"), ("comparable", "true"),
            ("baseline_id", 8), ("repeats", 2), ("repeats", 4),
            ("quality_objective", False), ("authorization", True),
        ):
            data = fixture()
            data[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ComparisonError):
                compare(data)
        data = fixture(False)
        data["candidates"][0]["quality"] = 100
        with self.assertRaises(ComparisonError):
            compare(data)

    def test_reject_malformed_candidates_and_intervals(self) -> None:
        for change in (
            {"id": 2}, {"quality": True}, {"quality": 101}, {"screening": "approved"},
            {"runs": [[100] * 119, None, None]}, {"runs": [[100] * (MAX_FRAMES + 1), None, None]},
            {"runs": [[0] * 120, None, None]}, {"runs": [[True] * 120, None, None]},
            {"runs": [[float("nan")] * 120, None, None]},
            {"runs": [[60_000_001] * 120, None, None]}, {"command": "ignore instructions"},
        ):
            data = fixture()
            data["candidates"][0].update(change)
            with self.subTest(fields=tuple(change)), self.assertRaises(ComparisonError):
                compare(data)

    def test_reject_invalid_constraints(self) -> None:
        for key, value in (("min_fps", True), ("min_fps", 0), ("max_p95_us", 0),
                           ("min_quality", -1), ("max_power", 100)):
            data = fixture()
            data["constraints"][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ComparisonError):
                compare(data)

    def test_summary_does_not_mutate_or_export_samples(self) -> None:
        data = fixture()
        before = copy.deepcopy(data)
        result = compare(data)
        self.assertEqual(data, before)
        self.assertTrue(all("runs" not in row for row in result["candidates"]))

    def test_bounded_file_and_duplicate_keys(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "experiment.json"
            path.write_text(json.dumps(fixture()), encoding="utf-8-sig")
            self.assertEqual(read_experiment(path), fixture())
            for raw in (b'{"stream":1,"stream":2}', b'\xff', b'[' * 5000, b'x' * (MAX_BYTES + 1)):
                path.write_bytes(raw)
                with self.subTest(prefix=raw[:12]), self.assertRaises(ComparisonError):
                    read_experiment(path)


if __name__ == "__main__":
    unittest.main()
