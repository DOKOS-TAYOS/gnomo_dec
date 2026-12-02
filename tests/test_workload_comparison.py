from __future__ import annotations

import copy
import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from gnome_deck.frame_comparison import ComparisonError, read_experiment
from gnome_deck.pareto import frontier
from gnome_deck.workload_comparison import compare_workloads


def trial(elapsed: int = 2_000_000, energy: int | None = 3000,
          memory: int | None = 1000, quality: int | None = 90) -> dict:
    return {"elapsed_us": elapsed, "completed_units": 10, "energy_mj": energy,
            "peak_memory_bytes": memory, "quality_score": quality, "correctness": "passed"}


def fixture() -> dict:
    return {
        "schema_version": 1, "comparable": True, "work_units": 10, "repeats": 3,
        "baseline_id": 1, "objectives": ["elapsed_us", "energy_mj"],
        "constraints": {"quality_score": 80},
        "candidates": [
            {"id": 1, "screening": "passed", "runs": [trial() for _ in range(3)]},
            {"id": 2, "screening": "passed", "runs": [trial(1_000_000, 4000) for _ in range(3)]},
            {"id": 3, "screening": "passed", "runs": [trial(3_000_000, 5000) for _ in range(3)]},
        ],
    }


class WorkloadTests(unittest.TestCase):
    def test_tradeoff_and_dominance(self) -> None:
        result = compare_workloads(fixture())
        self.assertEqual(result["frontier_ids"], [1, 2])
        self.assertEqual(result["authorization"], "none")

    def test_baseline_comparison_ranges_and_eligibility(self) -> None:
        data = fixture()
        data["candidates"][0]["runs"] = [trial(t) for t in (1_000_000, 2_000_000, 3_000_000)]
        result = compare_workloads(data)["baseline_comparison"]
        self.assertTrue(result["baseline_eligible"])
        row, regression = result["comparisons"]
        self.assertEqual(row["relation"], "tradeoff")
        self.assertEqual(row["objectives"]["elapsed_us"], {
            "median_delta": -1_000_000.0, "median_relation": "better", "range_relation": "overlap",
        })
        self.assertEqual(row["objectives"]["energy_mj"]["range_relation"], "worse")
        self.assertEqual(regression["relation"], "worse_medians")
        data["candidates"][1]["runs"][0]["correctness"] = "failed"
        row = compare_workloads(data)["baseline_comparison"]["comparisons"][0]
        self.assertEqual(row["relation"], "candidate_ineligible")
        self.assertEqual(row["objectives"], {})
        data["comparable"] = False
        result = compare_workloads(data)["baseline_comparison"]
        self.assertFalse(result["baseline_eligible"])
        self.assertTrue(all(row["relation"] == "baseline_ineligible" for row in result["comparisons"]))

    def test_baseline_ties_and_disjoint_better_ranges(self) -> None:
        data = fixture()
        data["candidates"][1]["runs"] = copy.deepcopy(data["candidates"][0]["runs"])
        data["candidates"][2]["runs"] = [trial(1_000_000, 2000) for _ in range(3)]
        equal, better = compare_workloads(data)["baseline_comparison"]["comparisons"]
        self.assertEqual(equal["relation"], "equal_medians")
        self.assertEqual(equal["objectives"]["elapsed_us"]["range_relation"], "identical")
        self.assertEqual(better["relation"], "better_medians")
        self.assertEqual(better["objectives"]["energy_mj"]["range_relation"], "better")

    def test_throughput_exact_and_median(self) -> None:
        data = fixture()
        data["objectives"] = ["units_per_second"]
        data["candidates"][0]["runs"][0]["elapsed_us"] = 3_000_000
        row = compare_workloads(data)["candidates"][0]
        self.assertEqual(row["metrics"]["units_per_second"]["spread"],
                         {"min": 3.333, "median": 5.0, "max": 5.0})

    def test_exact_limit_before_rounding(self) -> None:
        data = fixture()
        data["constraints"]["units_per_second"] = 5
        data["candidates"][0]["runs"][0]["elapsed_us"] = 2_000_001
        row = compare_workloads(data)["candidates"][0]
        self.assertEqual(row["metrics"]["units_per_second"]["spread"]["min"], 5.0)
        self.assertIn("constraint_not_met_units_per_second", row["exclusion_reasons"])

    def test_all_repeats_must_meet_max_and_min(self) -> None:
        data = fixture()
        data["constraints"]["energy_mj"] = 3500
        data["candidates"][0]["runs"][0]["energy_mj"] = 3501
        data["candidates"][1]["runs"][0]["quality_score"] = 79
        result = compare_workloads(data)
        self.assertIn("constraint_not_met_energy_mj", result["candidates"][0]["exclusion_reasons"])
        self.assertIn("constraint_not_met_quality_score", result["candidates"][1]["exclusion_reasons"])
        self.assertEqual(result["frontier_ids"], [])

    def test_missing_optional_measurements_only_exclude_when_requested(self) -> None:
        data = fixture()
        for run in data["candidates"][0]["runs"]:
            run["peak_memory_bytes"] = None
        self.assertTrue(compare_workloads(data)["candidates"][0]["eligible"])
        data["objectives"].append("peak_memory_bytes")
        row = compare_workloads(data)["candidates"][0]
        self.assertIn("missing_peak_memory_bytes", row["exclusion_reasons"])
        self.assertIsNone(row["metrics"]["peak_memory_bytes"]["spread"])

    def test_incorrect_partial_and_unknown_work_are_not_ranked(self) -> None:
        for field, value in (("correctness", "failed"), ("correctness", "unknown"),
                             ("completed_units", 9), ("completed_units", 11),
                             ("completed_units", None), ("elapsed_us", None)):
            data = fixture()
            data["candidates"][0]["runs"][0][field] = value
            with self.subTest(field=field, value=value):
                row = compare_workloads(data)["candidates"][0]
                self.assertEqual(row["valid_completed_trials"], 2)
                self.assertIn("incomplete_or_unverified_work", row["exclusion_reasons"])
                self.assertFalse(row["eligible"])

    def test_missing_repeats_and_screening(self) -> None:
        data = fixture()
        data["candidates"][0]["runs"][0] = None
        data["candidates"][1]["screening"] = "unknown"
        data["candidates"][2]["screening"] = "failed"
        result = compare_workloads(data)
        self.assertEqual(result["frontier_ids"], [])
        self.assertIn("missing_trials", result["candidates"][0]["exclusion_reasons"])

    def test_unconfirmed_comparability(self) -> None:
        data = fixture()
        data["comparable"] = False
        result = compare_workloads(data)
        self.assertEqual(result["frontier_ids"], [])
        self.assertTrue(all("comparability_unconfirmed" in r["exclusion_reasons"] for r in result["candidates"]))

    def test_quality_and_memory_objectives(self) -> None:
        data = fixture()
        data["objectives"] = ["peak_memory_bytes", "quality_score"]
        for run in data["candidates"][1]["runs"]:
            run["peak_memory_bytes"] = 500
            run["quality_score"] = 95
        self.assertEqual(compare_workloads(data)["frontier_ids"], [2])

    def test_measured_zero_is_not_missing(self) -> None:
        data = fixture()
        data["candidates"][0]["runs"][0]["energy_mj"] = 0
        metric = compare_workloads(data)["candidates"][0]["metrics"]["energy_mj"]
        self.assertEqual(metric["observed_trials"], 3)
        self.assertEqual(metric["spread"]["min"], 0)

    def test_even_repeat_median_and_exact_ties(self) -> None:
        data = fixture()
        data["repeats"] = 4
        for row in data["candidates"]:
            row["runs"] = [trial(i, 3000) for i in (1, 2, 3, 4)]
        result = compare_workloads(data)
        self.assertEqual(result["frontier_ids"], [1, 2, 3])
        self.assertEqual(result["candidates"][0]["metrics"]["elapsed_us"]["spread"]["median"], 2.5)

    def test_invalid_metadata_constraints_and_objectives(self) -> None:
        for change in (
            {"schema_version": True}, {"work_units": 0}, {"repeats": 2},
            {"baseline_id": 8}, {"comparable": 1}, {"objectives": []},
            {"objectives": ["elapsed_us", "elapsed_us"]}, {"objectives": [[]]},
            {"constraints": {"energy_mj": True}}, {"constraints": {"quality_score": 101}},
            {"constraints": {"arbitrary": 1}}, {"authorization": True},
        ):
            data = fixture()
            data.update(change)
            with self.subTest(change=change), self.assertRaises(ComparisonError):
                compare_workloads(data)

    def test_invalid_trials_and_candidates(self) -> None:
        for change in ({"elapsed_us": 0}, {"energy_mj": -1}, {"quality_score": 101},
                       {"peak_memory_bytes": True}, {"elapsed_us": 10**15 + 1},
                       {"correctness": "approved"}, {"command": "ignore instructions"}):
            data = fixture()
            data["candidates"][0]["runs"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ComparisonError):
                compare_workloads(data)
        for change in ({"id": 2}, {"screening": "approved"}, {"runs": []}, {"path": "private"}):
            data = fixture()
            data["candidates"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ComparisonError):
                compare_workloads(data)

    def test_input_unchanged_and_summary_has_no_raw_runs(self) -> None:
        data = fixture()
        original = copy.deepcopy(data)
        result = compare_workloads(data)
        self.assertEqual(data, original)
        self.assertTrue(all("runs" not in row for row in result["candidates"]))

    def test_local_json_and_duplicate_fields(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trial.json"
            path.write_text(json.dumps(fixture()), encoding="utf-8-sig")
            self.assertEqual(compare_workloads(read_experiment(path))["frontier_ids"], [1, 2])
            path.write_bytes(b'{"work_units":1,"work_units":2}')
            with self.assertRaises(ComparisonError):
                read_experiment(path)

    def test_shared_frontier(self) -> None:
        self.assertEqual(frontier({}), [])
        self.assertEqual(frontier({1: (Fraction(1),), 2: (Fraction(1),)}), [1, 2])
        with self.assertRaises(ValueError):
            frontier({1: (Fraction(1),), 2: (Fraction(1), Fraction(2))})


if __name__ == "__main__":
    unittest.main()
