from __future__ import annotations

import copy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch
from typing import Any

from gnome_deck.profiles import MAX_BYTES, MAX_LAYERS, ProfileError, main, read_profile, resolve


def layer(app: str | None = None, device: str | None = None,
          prefs: dict[str, Any] | None = None,
          graphics: dict[str, int] | None = None,
          workload: dict[str, int] | None = None) -> dict[str, Any]:
    return {"application": app, "device": device, "preferences": prefs or {},
            "graphics_limits": graphics or {}, "workload_limits": workload or {}}


def fixture() -> dict[str, Any]:
    return {"schema_version": 1, "layers": [
        layer(prefs={"detail": "basic", "mode_preference": "consultative",
                     "graphics_quality_objective": True},
              graphics={"min_fps": 30}, workload={"quality_score": 80}),
        layer("game", prefs={"detail": "advanced", "priorities": ["visual_quality", "performance"]},
              graphics={"min_fps": 60, "min_quality": 70}),
        layer(device="deck", prefs={"detail": "intermediate", "priorities": ["battery"]},
              graphics={"min_fps": 40, "max_p95_us": 25000},
              workload={"energy_mj": 5000}),
        layer("game", "deck", prefs={"priorities": ["battery", "visual_quality"]},
              graphics={"max_p95_us": 20000}, workload={"quality_score": 90}),
    ]}


class ProfileTests(unittest.TestCase):
    def test_scoped_resolution_and_conflict(self) -> None:
        result = resolve(fixture(), "game", "deck")
        self.assertEqual(result["matched_scopes"], ["global", "application", "device", "application_device"])
        self.assertEqual(result["preferences"]["priorities"], ["battery", "visual_quality"])
        self.assertEqual(result["preference_sources"]["priorities"], ["application_device"])
        self.assertNotIn("detail", result["preferences"])
        self.assertEqual(result["conflicts"]["detail"]["choices"],
                         {"application": "advanced", "device": "intermediate"})
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["authorization"], "none")

    def test_hard_limits_never_relaxed_by_specific_scope(self) -> None:
        result = resolve(fixture(), "game", "deck")
        self.assertEqual(result["graphics_limits"], {"min_fps": 60, "max_p95_us": 20000, "min_quality": 70})
        self.assertEqual(result["workload_limits"], {"energy_mj": 5000, "quality_score": 90})
        self.assertEqual(result["graphics_limit_sources"]["min_fps"], ["application"])
        self.assertEqual(result["graphics_limit_sources"]["max_p95_us"], ["application_device"])

    def test_transfer_does_not_inherit_other_device_limits(self) -> None:
        result = resolve(fixture(), "game", "desktop")
        self.assertEqual(result["matched_scopes"], ["global", "application"])
        self.assertEqual(result["preferences"]["detail"], "advanced")
        self.assertNotIn("max_p95_us", result["graphics_limits"])
        self.assertNotIn("energy_mj", result["workload_limits"])
        self.assertEqual(result["workload_limits"]["quality_score"], 80)

    def test_new_app_and_device_use_only_global(self) -> None:
        result = resolve(fixture(), "other", "desktop")
        self.assertEqual(result["matched_scopes"], ["global"])
        self.assertEqual(result["graphics_limits"], {"min_fps": 30})
        self.assertNotIn("priorities", result["preferences"])

    def test_explicit_pair_resolves_soft_conflict(self) -> None:
        profile = fixture()
        profile["layers"][-1]["preferences"]["detail"] = "basic"
        result = resolve(profile, "game", "deck")
        self.assertEqual(result["preferences"]["detail"], "basic")
        self.assertEqual(result["status"], "resolved_preferences")

    def test_equal_preferences_and_limits_record_both_origins(self) -> None:
        profile = fixture()
        profile["layers"][2]["preferences"]["detail"] = "advanced"
        profile["layers"][2]["graphics_limits"]["min_fps"] = 60
        result = resolve(profile, "game", "deck")
        self.assertEqual(result["preference_sources"]["detail"], ["application", "device"])
        self.assertEqual(result["graphics_limit_sources"]["min_fps"], ["application", "device"])

    def test_quality_requirement_must_be_explicit(self) -> None:
        for prefs in ({}, {"graphics_quality_objective": False}):
            profile = {"schema_version": 1, "layers": [layer(prefs=prefs, graphics={"min_quality": 80})]}
            result = resolve(profile, "game", "deck")
            self.assertIn("graphics_quality_requirement", result["conflicts"])
            self.assertEqual(result["status"], "needs_review")

    def test_autonomy_preference_never_authorizes(self) -> None:
        profile = {"schema_version": 1, "layers": [layer(prefs={"mode_preference": "autonomous"})]}
        result = resolve(profile, "game", "deck")
        self.assertEqual(result["preferences"]["mode_preference"], "autonomous")
        self.assertEqual(result["authorization"], "none")

    def test_no_matching_scope_does_not_invent_defaults(self) -> None:
        result = resolve({"schema_version": 1, "layers": [layer("other")]}, "game", "deck")
        self.assertEqual(result["matched_scopes"], [])
        self.assertEqual(result["preferences"], {})
        self.assertEqual(result["status"], "needs_review")

    def test_empty_matching_layer_does_not_imply_preferences(self) -> None:
        result = resolve({"schema_version": 1, "layers": [layer()]}, "game", "deck")
        self.assertEqual(result["matched_scopes"], ["global"])
        self.assertEqual(result["status"], "needs_review")

    def test_reject_duplicate_and_unselected_invalid_layers(self) -> None:
        for extra in (layer(), layer("other", prefs={"authorization": "all"}),
                      layer("other", graphics={"min_fps": True})):
            profile = fixture()
            profile["layers"].append(extra)
            with self.assertRaises(ProfileError):
                resolve(profile, "game", "deck")

    def test_reject_unknown_fields_and_types(self) -> None:
        for prefs in ({"mode_preference": "admin"}, {"detail": None},
                      {"priorities": []}, {"priorities": ["battery", "battery"]},
                      {"workload_objectives": ["completed_units"]},
                      {"graphics_quality_objective": 1}, {"command": "run"}):
            with self.subTest(prefs=prefs), self.assertRaises(ProfileError):
                resolve({"schema_version": 1, "layers": [layer(prefs=prefs)]}, "game", "deck")
        for graphics, workload in (({"min_quality": 101}, {}), ({"min_fps": 0}, {}),
                                   ({"max_p95_us": None}, {}), ({}, {"energy_mj": -1}),
                                   ({}, {"quality_score": 101}), ({}, {"path": 10})):
            with self.assertRaises(ProfileError):
                resolve({"schema_version": 1, "layers": [layer(graphics=graphics, workload=workload)]}, "game", "deck")

    def test_reject_aliases_and_excess_layers(self) -> None:
        for alias in ("../file", "C:\\private", "UPPER", "", "a" * 49, "a\nb"):
            with self.assertRaises(ProfileError):
                resolve(fixture(), alias, "deck")
            with self.assertRaises(ProfileError):
                resolve({"schema_version": 1, "layers": [layer(alias)]}, "game", "deck")
        with self.assertRaises(ProfileError):
            resolve({"schema_version": 1, "layers": [layer(str(i)) for i in range(MAX_LAYERS + 1)]}, "game", "deck")

    def test_order_independent_and_no_mutation_or_alias_export(self) -> None:
        data = fixture()
        before = copy.deepcopy(data)
        result = resolve(data, "game", "deck")
        self.assertEqual(data, before)
        self.assertEqual(result, resolve({"schema_version": 1, "layers": list(reversed(data["layers"]))}, "game", "deck"))
        self.assertNotIn('"deck"', json.dumps(result))
        self.assertNotIn('"game"', json.dumps(result))
        result["preferences"]["priorities"].append("quiet")
        self.assertEqual(data, before)

    def test_file_bound_bom_and_duplicate_fields(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profile.json"
            path.write_text(json.dumps(fixture()), encoding="utf-8-sig")
            self.assertEqual(read_profile(path), fixture())
            for raw in (b'{"layers":[],"layers":[]}', b'\xff', b'[' * 5000, b'x' * (MAX_BYTES + 1)):
                path.write_bytes(raw)
                with self.assertRaises(ProfileError):
                    read_profile(path)
            with self.assertRaises(ProfileError):
                read_profile(Path(directory))

    def test_cli_template_and_resolve(self) -> None:
        with patch.object(sys, "argv", ["profiles", "template"]), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(), 0)
            self.assertEqual(json.loads(out.getvalue()), {"schema_version": 1, "layers": []})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profile.json"
            path.write_text(json.dumps(fixture()), encoding="utf-8")
            with patch.object(sys, "argv", ["profiles", "resolve", str(path), "--application", "game", "--device", "deck"]), redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(), 0)
                self.assertEqual(json.loads(out.getvalue()), resolve(fixture(), "game", "deck"))
            with patch.object(sys, "argv", ["profiles", "resolve", str(path), "--application", "../private", "--device", "deck"]), redirect_stderr(io.StringIO()) as out:
                self.assertEqual(main(), 2)
                self.assertNotIn("../private", out.getvalue())


if __name__ == "__main__":
    unittest.main()
