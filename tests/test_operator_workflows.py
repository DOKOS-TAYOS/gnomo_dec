"""Exercise the existing operator workflows with synthetic evidence only."""
from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from gnome_deck import assistant_bridge as bridge, manual_recovery as recovery

ROOT = Path(__file__).resolve().parents[1]


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


class OperatorWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def save(self, name: str, data: object) -> Path:
        path = self.directory / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def cli(self, module: str, *args: str, expected: int = 0) -> dict:
        result = subprocess.run(
            [sys.executable, "-m", "gnome_deck." + module, *args],
            cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True,
            timeout=30, check=False,
        )
        self.assertEqual(result.returncode, expected, result.stderr.decode("utf-8", "replace"))
        if expected:
            self.assertEqual(result.stdout, b"")
            return {}
        return json.loads(result.stdout)

    def test_read_proposal_manual_change_and_new_reversal(self) -> None:
        request = bridge.describe()["request"]
        self.assertEqual(request["operation"], "windows.mouse.pointer_speed")
        reader = Mock(return_value=10)
        with patch.object(sys, "platform", "win32"), patch.object(
            sys, "stdin", Terminal(json.dumps(request) + "\nREAD\n")
        ), patch.object(sys, "stdout", Terminal()), patch.object(
            sys, "stderr", Terminal()
        ), patch.object(bridge, "_read_pointer_speed", reader):
            observation = bridge.collect()
        self.assertEqual(observation["authorization"], "none")
        self.assertEqual(observation["observed"], 10)
        desired = recovery.parse_proposal(json.dumps({
            "schema_version": 1, "setting": request["operation"], "desired": 12,
        }).encode())
        path = self.directory / "original.json"
        undo = self.directory / "undo.json"
        review = Mock(return_value=True)
        reference = recovery.prepare(path, "desktop", desired, review, reader=reader)
        self.assertIsNotNone(reference)
        self.assertEqual(reader.return_value, 10)
        self.assertEqual(recovery.inspect(path, "desktop", reader=reader)["status"], "original_observed")
        # Only the test emulates a user changing the preference.
        reader.return_value = 12
        self.assertEqual(recovery.inspect(path, "desktop", reader=reader)["status"], "desired_observed")
        original = path.read_bytes()
        reverse = recovery.prepare_undo(path, undo, "desktop", review, reader=reader)
        assert reverse is not None
        self.assertEqual((reverse.before, reverse.desired), (12, 10))
        self.assertEqual(reader.return_value, 12)
        reader.return_value = 10
        self.assertEqual(recovery.inspect(undo, "desktop", reader=reader)["status"], "desired_observed")
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(review.call_count, 2)

    def test_profile_review_selection_and_comparable_workload(self) -> None:
        profile = self.save("profile.json", {
            "schema_version": 1,
            "layers": [{
                "application": None, "device": None,
                "preferences": {"workload_objectives": ["elapsed_us"], "mode_preference": "consultative"},
                "graphics_limits": {}, "workload_limits": {"quality_score": 80},
            }],
        })
        prefs = self.cli("profiles", "resolve", str(profile), "--application", "example", "--device", "desktop")
        self.assertEqual(prefs["status"], "resolved_preferences")
        self.assertEqual(prefs["authorization"], "none")
        review = self.save("review.json", {
            "schema_version": 1,
            "items": [
                {"id": 1, "control": "startup", "current": "enabled", "preference": "disabled"},
                {"id": 2, "control": "background_toggle", "current": "enabled", "preference": "keep"},
            ],
        })
        original = review.read_bytes()
        context = self.cli("startup_review", "context", str(review))
        selection = self.save("selection.json", {
            "schema_version": 1, "review_digest": context["review_digest"], "selected_ids": [1],
        })
        plan = self.cli("startup_review", "plan", str(review), str(selection))
        self.assertEqual(plan["authorization"], "none")
        self.assertEqual(plan["items"][0]["rollback_value"], "enabled")
        self.assertEqual(plan["items"][0]["preference"], "disabled")
        # The operator maps the selected setting to candidate 2 and separately
        # confirms the workload and evidence. These are synthetic trial values.
        def trial(elapsed: int) -> dict:
            return {"elapsed_us": elapsed, "completed_units": 10, "energy_mj": None,
                    "peak_memory_bytes": None, "quality_score": 90, "correctness": "passed"}

        data = {
            "schema_version": 1, "comparable": True, "work_units": 10, "repeats": 3,
            "baseline_id": 1, "objectives": prefs["preferences"]["workload_objectives"],
            "constraints": prefs["workload_limits"],
            "candidates": [
                {"id": 1, "screening": "passed", "runs": [trial(2_000_000) for _ in range(3)]},
                {"id": 2, "screening": "passed", "runs": [trial(1_000_000) for _ in range(3)]},
            ],
        }
        experiment = self.save("experiment.json", data)
        result = self.cli("workload_comparison", str(experiment))
        self.assertEqual(result["frontier_ids"], [2])
        self.assertEqual(result["baseline_comparison"]["comparisons"][0]["relation"], "better_medians")
        self.assertEqual(result["authorization"], "none")
        data["candidates"][0]["runs"][0] = None
        self.save("experiment.json", data)
        result = self.cli("workload_comparison", str(experiment))
        self.assertFalse(result["baseline_comparison"]["baseline_eligible"])
        self.assertEqual(review.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
