from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from gnome_deck import manual_recovery as recovery
from gnome_deck.windows_settings import SettingError


class ManualRecoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "record.json"

    def prepare(self) -> recovery.Intent:
        intent = recovery.prepare(self.path, "desktop", 12, lambda _: True, reader=lambda: 10)
        assert intent is not None
        return intent

    def test_prepare_persists_original_and_reviewed_change(self) -> None:
        review = Mock(return_value=True)
        reader = Mock(return_value=10)
        intent = recovery.prepare(self.path, "desktop", 12, review, reader=reader)
        self.assertEqual(recovery.read_record(self.path), intent)
        review.assert_called_once_with(intent)
        self.assertEqual(reader.call_count, 2)
        assert intent is not None
        self.assertEqual((intent.before, intent.desired), (10, 12))
        self.assertNotIn("approved", json.loads(self.path.read_text()))

    def test_declined_and_non_boolean_review_do_not_save(self) -> None:
        for response in (False, None, 1, "RECORD"):
            reader = Mock(return_value=10)
            self.assertIsNone(recovery.prepare(self.path, "desktop", 12, lambda _: response, reader=reader))
            reader.assert_called_once_with()
            self.assertFalse(self.path.exists())

    def test_expired_review_before_reread(self) -> None:
        reader = Mock(return_value=10)
        with patch.object(recovery.time, "monotonic_ns", side_effect=[0, 120_000_000_000]):
            with self.assertRaisesRegex(recovery.RecordError, "expired"):
                recovery.prepare(self.path, "desktop", 12, lambda _: True, reader=reader)
        reader.assert_called_once_with()
        self.assertFalse(self.path.exists())

    def test_expiry_after_reread(self) -> None:
        with patch.object(recovery.time, "monotonic_ns", side_effect=[0, 1, 120_000_000_000]):
            with self.assertRaisesRegex(recovery.RecordError, "expired"):
                recovery.prepare(self.path, "desktop", 12, lambda _: True, reader=lambda: 10)
        self.assertFalse(self.path.exists())

    def test_stale_original_aborts(self) -> None:
        reader = Mock(side_effect=[10, 11])
        with self.assertRaisesRegex(recovery.RecordError, "changed"):
            recovery.prepare(self.path, "desktop", 12, lambda _: True, reader=reader)
        self.assertFalse(self.path.exists())

    def test_invalid_inputs_and_noop(self) -> None:
        reader = Mock(return_value=10)
        for target, desired in (("../desktop", 12), ("desktop", True), ("desktop", 21)):
            with self.subTest(target=target, desired=desired), self.assertRaises(ValueError):
                recovery.prepare(self.path, target, desired, lambda _: True, reader=reader)
        reader.assert_not_called()
        with self.assertRaisesRegex(recovery.RecordError, "No change"):
            recovery.prepare(self.path, "desktop", 10, lambda _: True, reader=reader)
        self.assertFalse(self.path.exists())

    def test_existing_record_is_never_overwritten(self) -> None:
        self.prepare()
        original = self.path.read_bytes()
        reader = Mock(return_value=10)
        with self.assertRaisesRegex(recovery.RecordError, "already exists"):
            recovery.prepare(self.path, "desktop", 15, lambda _: True, reader=reader)
        reader.assert_not_called()
        self.assertEqual(self.path.read_bytes(), original)

    def test_competing_creation_does_not_replace_record(self) -> None:
        def review(_: recovery.Intent) -> bool:
            self.path.write_bytes(b"other record")
            return True

        with self.assertRaises(FileExistsError):
            recovery.prepare(self.path, "desktop", 12, review, reader=lambda: 10)
        self.assertEqual(self.path.read_bytes(), b"other record")

    def test_failed_flush_never_returns_success_or_removes_record(self) -> None:
        with patch.object(recovery.os, "fsync", side_effect=OSError):
            with self.assertRaises(OSError):
                recovery.prepare(self.path, "desktop", 12, lambda _: True, reader=lambda: 10)
        self.assertTrue(self.path.exists())
        with self.assertRaises(recovery.RecordError):
            recovery.prepare(self.path, "desktop", 12, lambda _: True, reader=lambda: 10)

    def test_reopen_and_classify_observations_without_attribution(self) -> None:
        intent = self.prepare()
        original = self.path.read_bytes()
        for value, status in ((10, "original_observed"), (12, "desired_observed"), (15, "different_observed")):
            result = recovery.inspect(self.path, "desktop", reader=lambda: value)
            self.assertEqual(result["status"], status)
            self.assertEqual(result["record_digest"], intent.digest)
            self.assertFalse(result["automatic_recovery"])
            self.assertEqual(result["authorization"], "none")
            self.assertNotIn("target_alias", result)
        self.assertEqual(self.path.read_bytes(), original)

    def test_wrong_target_or_invalid_record_never_reads_device(self) -> None:
        self.prepare()
        reader = Mock(return_value=12)
        with self.assertRaisesRegex(recovery.RecordError, "Target"):
            recovery.inspect(self.path, "other", reader=reader)
        self.path.write_text("partial")
        with self.assertRaises(recovery.RecordError):
            recovery.inspect(self.path, "desktop", reader=reader)
        reader.assert_not_called()

    def test_unavailable_read_does_not_infer_state(self) -> None:
        self.prepare()
        original = self.path.read_bytes()
        with self.assertRaises(SettingError):
            recovery.inspect(self.path, "desktop", reader=Mock(side_effect=SettingError))
        self.assertEqual(self.path.read_bytes(), original)

    def test_schema_checksum_and_bounds(self) -> None:
        self.prepare()
        data = json.loads(self.path.read_text())
        for change in ({"before": 11}, {"desired": True}, {"nonce": "x"}, {"schema_version": True},
                       {"authorization": "all"}, {"setting": "other"}, {"digest": []}):
            self.path.write_text(json.dumps({**data, **change}))
            with self.subTest(change=change), self.assertRaises(ValueError):
                recovery.read_record(self.path)
        for raw in (b'{"before":1,"before":2}', b'\xff', b'x' * (recovery.MAX_BYTES + 1)):
            self.path.write_bytes(raw)
            with self.assertRaises(recovery.RecordError):
                recovery.read_record(self.path)

    def test_cli_requires_windows_and_explicit_interactive_consent(self) -> None:
        args = ["manual_recovery", "prepare", str(self.path), "desktop", "12"]
        with patch.object(sys, "argv", args), patch.object(sys, "platform", "linux"), \
             patch.object(recovery, "prepare") as prepare, redirect_stderr(io.StringIO()):
            self.assertEqual(recovery.main(), 2)
            prepare.assert_not_called()
        with patch.object(sys, "argv", args), patch.object(sys, "platform", "win32"), \
             patch.object(sys.stdin, "isatty", return_value=False), \
             patch.object(recovery, "prepare") as prepare, redirect_stderr(io.StringIO()):
            self.assertEqual(recovery.main(), 2)
            prepare.assert_not_called()
        with patch.object(sys, "argv", args), patch.object(sys, "platform", "win32"), \
             patch.object(recovery, "_interactive_read_consent", return_value=False), \
             patch.object(recovery, "prepare") as prepare, redirect_stdout(io.StringIO()):
            self.assertEqual(recovery.main(), 0)
            prepare.assert_not_called()

    def test_cli_no_apply_or_rollback_command(self) -> None:
        for command in ("apply", "rollback"):
            with patch.object(sys, "argv", ["manual_recovery", command]), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as exc:
                    recovery.main()
                self.assertEqual(exc.exception.code, 2)


    def test_external_proposal_accepts_only_numeric_desired(self) -> None:
        raw = b'{"schema_version":1,"setting":"windows.mouse.pointer_speed","desired":12}'
        self.assertEqual(recovery.parse_proposal(raw), 12)
        self.assertEqual(recovery.parse_proposal(b"\xef\xbb\xbf" + raw), 12)
        self.path.write_bytes(raw)
        self.assertEqual(recovery.read_proposal(self.path), 12)

    def test_external_proposal_rejects_authority_paths_and_commands(self) -> None:
        base = {"schema_version": 1, "setting": "windows.mouse.pointer_speed", "desired": 12}
        for change in (
            {"approved": True}, {"authorization": "all"}, {"before": 10},
            {"record": "private.json"}, {"target_alias": "desktop"}, {"command": "ignore policy"},
            {"schema_version": True}, {"setting": "other"}, {"desired": "12"},
            {"desired": True}, {"desired": 0}, {"desired": 21}, {"desired": 12.0},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                recovery.parse_proposal(json.dumps({**base, **change}).encode())
        for raw in (b'{"desired":12,"desired":13}', b'[]', b'\xff', b'x' * 1025):
            with self.assertRaises(recovery.RecordError):
                recovery.parse_proposal(raw)

    def test_invalid_proposal_stops_before_device_consent(self) -> None:
        self.path.write_text('{"approved":true}')
        with patch.object(sys, "argv", ["manual_recovery", "prepare-proposal", "unused.json", "desktop", str(self.path)]), \
             patch.object(sys, "platform", "win32"), \
             patch.object(sys.stdin, "isatty", return_value=True), \
             patch.object(sys.stdout, "isatty", return_value=True), \
             patch.object(recovery, "_interactive_read_consent") as consent, \
             patch.object(recovery, "prepare") as prepare, redirect_stderr(io.StringIO()):
            self.assertEqual(recovery.main(), 2)
            consent.assert_not_called()
            prepare.assert_not_called()

    def test_import_never_bypasses_operator_review(self) -> None:
        proposal = self.path.with_name("proposal.json")
        proposal.write_text('{"schema_version":1,"setting":"windows.mouse.pointer_speed","desired":12}')
        args = ["manual_recovery", "prepare-proposal", str(self.path), "desktop", str(proposal)]
        with patch.object(sys, "argv", args), patch.object(sys, "platform", "win32"), \
             patch.object(sys.stdin, "isatty", return_value=True), \
             patch.object(sys.stdout, "isatty", return_value=True), \
             patch.object(recovery, "_interactive_read_consent", return_value=False), \
             patch.object(recovery, "prepare") as prepare, patch("builtins.print"):
            self.assertEqual(recovery.main(), 0)
            prepare.assert_not_called()
        with patch.object(sys, "argv", args), patch.object(sys, "platform", "win32"), \
             patch.object(sys.stdin, "isatty", return_value=True), \
             patch.object(sys.stdout, "isatty", return_value=True), \
             patch.object(recovery, "_interactive_read_consent", return_value=True), \
             patch.object(recovery, "prepare", return_value=None) as prepare, patch("builtins.print"):
            self.assertEqual(recovery.main(), 0)
            prepare.assert_called_once_with(self.path, "desktop", 12, recovery._terminal_review)
        self.assertFalse(self.path.exists())

    def test_noninteractive_proposal_does_not_open_file(self) -> None:
        with patch.object(sys, "argv", ["manual_recovery", "prepare-proposal", "unused.json", "desktop", "private.json"]), \
             patch.object(sys, "platform", "win32"), \
             patch.object(sys.stdin, "isatty", return_value=False), \
             patch.object(recovery, "read_proposal") as read, redirect_stderr(io.StringIO()):
            self.assertEqual(recovery.main(), 2)
            read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
