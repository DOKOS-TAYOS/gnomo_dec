from __future__ import annotations

import copy
import itertools
import json
import tempfile
import unittest
from pathlib import Path

from gnome_deck.capabilities import (
    ACTIONS, EFFECTS, MAX_BYTES, MODES, CapabilityError,
    assess, read_report, template,
)


def ready() -> dict:
    report = template()
    report.update(instruction_source="trusted_revision", target="confirmed_target",
                  platform="windows", operator_authority="confirmed",
                  requested_mode="supervised", effect="authorized_read", action="device_read")
    report["capabilities"] = dict.fromkeys(report["capabilities"], "available")
    return report


class CapabilityTests(unittest.TestCase):
    def test_default_requires_trusted_instructions(self) -> None:
        result = assess(template())
        self.assertEqual(result["next_step"], "obtain_exact_trusted_files")
        self.assertEqual(result["blockers"], ["trusted_instructions_required"])
        self.assertEqual(result["interaction"], "plain_text")
        self.assertFalse(result["execution_permitted"])

    def test_read_only_candidate_still_requires_consent(self) -> None:
        result = assess(ready())
        self.assertEqual(result["selected_mode"], "supervised")
        self.assertEqual(result["next_step"], "review_exact_read_and_request_consent")
        self.assertEqual(result["blockers"], [])
        self.assertEqual(result["authorization"], "none")
        self.assertFalse(result["execution_permitted"])

    def test_each_missing_read_capability_blocks(self) -> None:
        for capability, state in itertools.product(
            ("target_read_tool", "bounded_collection", "local_review_before_transfer"),
            ("unknown", "unavailable"),
        ):
            report = ready()
            report["capabilities"][capability] = state
            with self.subTest(capability=capability, state=state):
                result = assess(report)
                self.assertEqual(result["selected_mode"], "consultative")
                self.assertIn(capability + "_not_confirmed", result["blockers"])

    def test_target_platform_authority_checks(self) -> None:
        for field, value, reason in (
            ("target", "different_environment", "target_not_confirmed"),
            ("target", "unknown", "target_not_confirmed"),
            ("platform", "other", "supported_windows_target_required"),
            ("platform", "unknown", "supported_windows_target_required"),
            ("operator_authority", "unknown", "operator_authority_not_confirmed"),
            ("operator_authority", "denied", "operator_authority_not_confirmed"),
        ):
            report = ready()
            report[field] = value
            with self.subTest(field=field, value=value):
                self.assertIn(reason, assess(report)["blockers"])
                self.assertEqual(assess(report)["selected_mode"], "consultative")

    def test_route_ceiling_and_mode_cannot_be_widened(self) -> None:
        for effect in ("read", "manual_advice"):
            report = ready()
            report["effect"] = effect
            self.assertIn("route_effect_insufficient", assess(report)["blockers"])
        for mode, reason in (
            ("consultative", "consultative_mode_no_device_actions"),
            ("autonomous", "autonomous_execution_not_implemented"),
        ):
            report = ready()
            report["requested_mode"] = mode
            self.assertIn(reason, assess(report)["blockers"])

    def test_writes_always_unimplemented(self) -> None:
        for mode, effect in itertools.product(MODES, EFFECTS):
            report = ready()
            report.update(requested_mode=mode, effect=effect, action="device_write")
            result = assess(report)
            self.assertIn("device_writes_not_implemented", result["blockers"])
            self.assertEqual(result["selected_mode"], "consultative")
            self.assertNotEqual(result["next_step"], "review_exact_read_and_request_consent")
            self.assertFalse(result["execution_permitted"])

    def test_manual_advice_respects_effect_and_authority(self) -> None:
        report = ready()
        report.update(action="manual_change", effect="manual_advice")
        self.assertEqual(assess(report)["next_step"], "manual_guidance")
        report["operator_authority"] = "unknown"
        self.assertIn("confirm_operator_authority_before_change", assess(report)["blockers"])
        report["operator_authority"] = "denied"
        self.assertEqual(assess(report)["next_step"], "explain")
        report.update(effect="read", operator_authority="confirmed")
        self.assertIn("route_effect_insufficient", assess(report)["blockers"])

    def test_manual_fallback_marks_unconfirmed_target_and_authority(self) -> None:
        for action, target in itertools.product(
            ("manual_change", "device_write"), ("unknown", "different_environment"),
        ):
            report = ready()
            report.update(action=action, target=target, operator_authority="unknown")
            with self.subTest(action=action, target=target):
                result = assess(report)
                self.assertEqual(result["next_step"], "manual_guidance")
                self.assertIn("target_not_confirmed", result["blockers"])
                self.assertIn("confirm_operator_authority_before_change", result["blockers"])
                self.assertEqual(result["authorization"], "none")
                self.assertFalse(result["execution_permitted"])

    def test_denied_authority_has_no_manual_change_fallback(self) -> None:
        for action in ("device_read", "device_write", "manual_change"):
            report = ready()
            report.update(action=action, operator_authority="denied")
            self.assertEqual(assess(report)["next_step"], "explain")

    def test_untrusted_instructions_override_all_actions(self) -> None:
        for source, action in itertools.product(("unknown", "unverified", "unavailable"), ACTIONS):
            report = ready()
            report.update(instruction_source=source, action=action)
            self.assertEqual(assess(report)["next_step"], "obtain_exact_trusted_files")

    def test_web_and_ui_are_independent_of_device_access(self) -> None:
        report = ready()
        report["capabilities"].update(web_research="unavailable", interactive_controls="unknown")
        result = assess(report)
        self.assertEqual(result["interaction"], "plain_text")
        self.assertEqual(result["research"], "request_verified_sources_or_defer_version_sensitive_advice")
        self.assertEqual(result["next_step"], "review_exact_read_and_request_consent")
        report["target"] = "different_environment"
        report["capabilities"].update(web_research="available", interactive_controls="available")
        result = assess(report)
        self.assertEqual(result["research"], "verify_current_sources")
        self.assertEqual(result["interaction"], "native_controls_if_useful")
        self.assertEqual(result["selected_mode"], "consultative")

    def test_all_modes_effects_actions_never_grant_authority(self) -> None:
        for mode, effect, action in itertools.product(MODES, EFFECTS, ACTIONS):
            report = ready()
            report.update(requested_mode=mode, effect=effect, action=action)
            before = copy.deepcopy(report)
            result = assess(report)
            self.assertEqual(report, before)
            self.assertEqual(result["authorization"], "none")
            self.assertFalse(result["execution_permitted"])
            if result["selected_mode"] == "supervised":
                self.assertEqual((mode, effect, action), ("supervised", "authorized_read", "device_read"))

    def test_invalid_and_authority_claim_fields(self) -> None:
        for changes in (
            {"schema_version": True}, {"requested_mode": "admin"}, {"effect": "write"},
            {"action": []}, {"operator_authority": True}, {"approved": True},
            {"capabilities": {}}, {"capabilities": {**ready()["capabilities"], "shell": "available"}},
            {"capabilities": {**ready()["capabilities"], "web_research": True}},
        ):
            report = ready()
            report.update(changes)
            with self.subTest(changes=changes), self.assertRaises(CapabilityError):
                assess(report)

    def test_bounded_file_and_duplicate_fields(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            path.write_text(json.dumps(ready()), encoding="utf-8-sig")
            self.assertEqual(read_report(path), ready())
            for raw in (b'{"schema_version":1,"schema_version":1}', b'\xff', b'[' * 5000,
                        b'x' * (MAX_BYTES + 1)):
                path.write_bytes(raw)
                with self.assertRaises(CapabilityError):
                    read_report(path)
            with self.assertRaises(CapabilityError):
                read_report(Path(directory))


if __name__ == "__main__":
    unittest.main()
