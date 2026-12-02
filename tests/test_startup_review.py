from __future__ import annotations

import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

from gnome_deck.startup_review import (
    ReviewError, main, manual_review, plan_selection, read_json, review_context, summarize_startup,
)


def snapshot(names: bool = True) -> dict:
    return {
        "schema_version": 1,
        "coverage": "run_registry_values_only",
        "names_requested": names,
        "sections": [
            {"scope": "current_user", "state": "observed", "count": 2,
             "names": ["Example app"] if names else [], "omitted_names": 1 if names else None},
            {"scope": "machine_64", "state": "absent", "count": 0,
             "names": [], "omitted_names": None},
            {"scope": "machine_32", "state": "unavailable", "count": None,
             "names": [], "omitted_names": None},
        ],
    }


def review() -> dict:
    return {"schema_version": 1, "items": [
        {"id": 1, "control": "startup", "current": "enabled", "preference": "disabled"},
        {"id": 2, "control": "background_permission", "current": "always", "preference": "power_optimized"},
        {"id": 3, "control": "close_behavior", "current": "unknown", "preference": "exit"},
        {"id": 4, "control": "background_toggle", "current": "unsupported", "preference": "disabled"},
        {"id": 5, "control": "startup", "current": "disabled", "preference": "disabled"},
        {"id": 6, "control": "startup", "current": "enabled", "preference": "keep"},
        {"id": 7, "control": "close_behavior", "current": "keep_running", "preference": "review"},
    ]}


class StartupReviewTests(unittest.TestCase):
    def test_summary_omits_names_and_distinguishes_unknown(self) -> None:
        data = snapshot()
        before = copy.deepcopy(data)
        result = summarize_startup(data)
        self.assertNotIn("Example app", json.dumps(result))
        self.assertEqual([x["count"] for x in result["sections"]], [2, 0, None])
        self.assertEqual(data, before)

    def test_counts_only_and_32_bit_scope(self) -> None:
        data = snapshot(False)
        data["sections"] = data["sections"][:2]
        data["sections"][1]["scope"] = "machine_default"
        self.assertEqual(len(summarize_startup(data)["sections"]), 2)

    def test_limited_and_changed_sections(self) -> None:
        data = snapshot()
        data["sections"][0].update(state="names_limited", count=129, names=[], omitted_names=129)
        data["sections"][1].update(state="changed_during_read", count=None)
        result = summarize_startup(data)
        self.assertEqual(result["sections"][0]["count"], 129)
        self.assertIsNone(result["sections"][1]["count"])

    def test_reject_names_without_request(self) -> None:
        data = snapshot()
        data["names_requested"] = False
        with self.assertRaises(ReviewError):
            summarize_startup(data)

    def test_reject_malformed_or_unsafe_labels(self) -> None:
        for name in ("", "a" * 129, "a\nb", "\u202eabc", 3):
            data = snapshot()
            data["sections"][0]["names"] = [name]
            with self.subTest(name=name), self.assertRaises(ReviewError):
                summarize_startup(data)

    def test_reject_inconsistent_counts_or_scopes(self) -> None:
        for change in ({"count": True}, {"count": 1}, {"omitted_names": 0},
                       {"scope": "machine_32"}, {"state": "absent"}, {"state": "bogus"},
                       {"count": 129, "omitted_names": 128}):
            data = snapshot()
            data["sections"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ReviewError):
                summarize_startup(data)

    def test_reject_unknown_fields(self) -> None:
        data = snapshot()
        data["sections"][0]["command"] = "not exported"
        with self.assertRaises(ReviewError):
            summarize_startup(data)

    def test_batch_review_and_rollback(self) -> None:
        data = review()
        before = copy.deepcopy(data)
        result = manual_review(data)
        self.assertEqual(result["authorization"], "none")
        self.assertEqual(result["effect"], "manual_advice")
        self.assertEqual([x["status"] for x in result["items"]],
                         ["manual_candidate", "manual_candidate", "needs_review", "unsupported",
                          "no_change_needed", "keep", "needs_review"])
        self.assertEqual([x["rollback_value"] for x in result["items"]],
                         ["enabled", "always", None, None, None, None, None])
        self.assertEqual(data, before)

    def test_no_default_disable_or_cross_control_values(self) -> None:
        for change in ({"preference": "never"}, {"current": "always"}, {"control": "service"},
                       {"id": True}, {"id": 129}, {"preference": False}, {"approved": True}):
            data = review()
            data["items"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ReviewError):
                manual_review(data)

    def test_duplicate_ids_and_oversized_review(self) -> None:
        data = review()
        data["items"][1]["id"] = 1
        with self.assertRaises(ReviewError):
            manual_review(data)
        with self.assertRaises(ReviewError):
            manual_review({"schema_version": 1, "items": [{}] * 129})

    def test_empty_review_and_unknown_keep(self) -> None:
        self.assertEqual(manual_review({"schema_version": 1, "items": []})["items"], [])
        data = review()
        data["items"][0].update(current="unknown", preference="keep")
        self.assertEqual(manual_review(data)["items"][0]["status"], "keep")

    def test_file_bounds_and_duplicate_json(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "review.json"
            path.write_text(json.dumps(review()), encoding="utf-8-sig")
            self.assertEqual(read_json(path), review())
            for raw in (b'{"items":[],"items":[]}', b'\xff', b'[' * 5000, b'x' * (256 * 1024 + 1)):
                path.write_bytes(raw)
                with self.subTest(raw=raw[:20]), self.assertRaises(ReviewError):
                    read_json(path)
            with self.assertRaises(ReviewError):
                read_json(Path(directory))

    def test_context_is_deterministic_and_preserves_review(self) -> None:
        data = review()
        before = copy.deepcopy(data)
        result = review_context(data)
        digest = result.pop("review_digest")
        self.assertRegex(digest, r"^[0-9a-f]{64}$")
        self.assertEqual(result, manual_review(data))
        self.assertEqual(digest, review_context(copy.deepcopy(data))["review_digest"])
        self.assertEqual(data, before)

    def test_selection_reuses_only_reviewed_values_in_local_order(self) -> None:
        data = review()
        context = review_context(data)
        proposal = {"schema_version": 1, "review_digest": context["review_digest"], "selected_ids": [2, 1]}
        before = copy.deepcopy(proposal)
        result = plan_selection(data, proposal)
        self.assertEqual(result["items"], context["items"][:2])
        self.assertEqual(result["authorization"], "none")
        self.assertEqual(result["effect"], "manual_advice")
        self.assertEqual(proposal, before)
        self.assertEqual(plan_selection(data, {**proposal, "selected_ids": []})["items"], [])

    def test_selection_cannot_choose_non_candidates(self) -> None:
        data = review()
        proposal = {"schema_version": 1, "review_digest": review_context(data)["review_digest"]}
        for ids in ([3], [4], [5], [6], [7], [8], [1, 3], [1, 1], [True],
                    [1.0], ["1"], [{}], "1", None, [1] * 129):
            with self.subTest(ids=ids), self.assertRaises(ReviewError):
                plan_selection(data, {**proposal, "selected_ids": ids})

    def test_selection_rejects_changed_review_and_claimed_authority(self) -> None:
        data = review()
        proposal = {"schema_version": 1, "review_digest": review_context(data)["review_digest"],
                    "selected_ids": [1]}
        for extra in ({"schema_version": True}, {"review_digest": "0" * 64},
                      {"authorization": "approved"}, {"desired": "enabled"},
                      {"path": "private.json"}, {"command": "execute"}):
            with self.subTest(extra=extra), self.assertRaises(ReviewError):
                plan_selection(data, {**proposal, **extra})
        for field, value in (("current", "unknown"), ("preference", "keep"),
                             ("control", "background_toggle")):
            changed = copy.deepcopy(data)
            changed["items"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ReviewError):
                plan_selection(changed, proposal)

    def test_plan_cli_uses_explicit_files_and_rejects_bad_selection(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "review.json"
            proposal = Path(directory) / "selection.json"
            source.write_text(json.dumps(review()), encoding="utf-8")
            with patch.object(sys, "argv", ["startup_review", "context", str(source)]), \
                 redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(), 0)
                context = json.loads(output.getvalue())
            proposal.write_text(json.dumps({
                "schema_version": 1, "review_digest": context["review_digest"], "selected_ids": [2],
            }), encoding="utf-8")
            args = ["startup_review", "plan", str(source), str(proposal)]
            with patch.object(sys, "argv", args), redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(), 0)
                self.assertEqual(json.loads(output.getvalue())["items"], [context["items"][1]])
            proposal.write_text('{"selected_ids":[],"selected_ids":[1]}', encoding="utf-8")
            with patch.object(sys, "argv", args), redirect_stderr(io.StringIO()), \
                 redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(), 2)
                self.assertEqual(output.getvalue(), "")
            self.assertEqual(json.loads(source.read_text(encoding="utf-8")), review())


if __name__ == "__main__":
    unittest.main()
