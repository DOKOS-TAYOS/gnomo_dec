"""Regression tests for the conservative comparison template CLIs."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from gnome_deck.frame_comparison import compare
from gnome_deck.workload_comparison import compare_workloads

ROOT = Path(__file__).resolve().parents[1]


class ComparisonTemplateTests(unittest.TestCase):
    def cli(self, module: str, *args: str, expected: int = 0) -> Any:
        result = subprocess.run(
            [sys.executable, "-m", "gnome_deck." + module, *args],
            cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True,
            timeout=30, check=False,
        )
        self.assertEqual(result.returncode, expected, result.stderr.decode("utf-8", "replace"))
        if expected:
            self.assertEqual(result.stdout, b"")
            return None
        return json.loads(result.stdout)

    def assert_empty_experiment(self, data: dict[str, Any]) -> None:
        self.assertEqual(data["schema_version"], 1)
        self.assertIs(data["comparable"], False)
        self.assertEqual(data["repeats"], 3)
        self.assertEqual(data["baseline_id"], 1)
        self.assertEqual([row["id"] for row in data["candidates"]], [1, 2])
        for row in data["candidates"]:
            self.assertEqual(row["screening"], "unknown")
            self.assertEqual(row["runs"], [None, None, None])

    def test_graphics_template(self) -> None:
        for stream in ("presented", "displayed"):
            with self.subTest(stream=stream):
                data = self.cli("frame_comparison", "--template", stream)
                self.assert_empty_experiment(data)
                self.assertEqual(data["stream"], stream)
                self.assertIs(data["quality_objective"], False)
                self.assertEqual(data["constraints"], {
                    "min_fps": None, "max_p95_us": None, "min_quality": None,
                })
                self.assertTrue(all(row["quality"] is None for row in data["candidates"]))
                result = compare(data)
                self.assertEqual(result["frontier_ids"], [])
                self.assertIs(result["baseline_comparison"]["baseline_eligible"], False)
                self.assertEqual(result["authorization"], "none")

        data = self.cli("frame_comparison", "--template", "displayed", "--quality-objective")
        self.assertIs(data["quality_objective"], True)
        self.assertEqual(compare(data)["frontier_ids"], [])

    def test_workload_template(self) -> None:
        data = self.cli(
            "workload_comparison", "--template", "10",
            "--objective", "elapsed_us", "--objective", "energy_mj",
        )
        self.assert_empty_experiment(data)
        self.assertEqual(data["work_units"], 10)
        self.assertEqual(data["objectives"], ["elapsed_us", "energy_mj"])
        self.assertEqual(data["constraints"], {})
        result = compare_workloads(data)
        self.assertEqual(result["frontier_ids"], [])
        self.assertIs(result["baseline_comparison"]["baseline_eligible"], False)
        self.assertEqual(result["authorization"], "none")

    def test_templates_round_trip_through_existing_cli(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "experiment.json"
            for module, args in (
                ("frame_comparison", ("--template", "presented")),
                ("workload_comparison", ("--template", "1", "--objective", "elapsed_us")),
            ):
                with self.subTest(module=module):
                    data = self.cli(module, *args)
                    original = json.dumps(data).encode("utf-8")
                    path.write_bytes(original)
                    result = self.cli(module, str(path))
                    self.assertEqual(result["status"], "no_eligible_candidates")
                    self.assertEqual(path.read_bytes(), original)

    def test_invalid_template_arguments(self) -> None:
        for module, args in (
            ("frame_comparison", ()),
            ("frame_comparison", ("--template", "unknown")),
            ("frame_comparison", ("experiment.json", "--template", "presented")),
            ("frame_comparison", ("experiment.json", "--quality-objective")),
            ("workload_comparison", ()),
            ("workload_comparison", ("--template", "1")),
            ("workload_comparison", ("--template", "0", "--objective", "elapsed_us")),
            ("workload_comparison", ("--template", "1000000001", "--objective", "elapsed_us")),
            ("workload_comparison", ("--template", "1", "--objective", "unknown")),
            ("workload_comparison", ("--template", "1", "--objective", "elapsed_us", "--objective", "elapsed_us")),
            ("workload_comparison", ("experiment.json", "--template", "1", "--objective", "elapsed_us")),
            ("workload_comparison", ("experiment.json", "--objective", "elapsed_us")),
        ):
            with self.subTest(module=module, args=args):
                self.cli(module, *args, expected=2)


if __name__ == "__main__":
    unittest.main()
