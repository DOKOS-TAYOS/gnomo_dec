from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from gnome_deck import _pointer_execution as pilot
from gnome_deck.manual_recovery import RecordError, read_record
from gnome_deck.windows_settings import SETTING, SettingError


def proposal(desired: int) -> bytes:
    return json.dumps({"schema_version": 1, "setting": SETTING, "desired": desired}).encode()


class NativeAdapterTests(unittest.TestCase):
    def test_native_write_disabled_without_release(self) -> None:
        with patch.object(pilot, "_NATIVE_WRITES_ENABLED", False), \
             patch.object(pilot.ctypes, "WinDLL", create=True) as load:
            with self.assertRaises(SettingError):
                pilot._write_speed(12)
            load.assert_not_called()

    def test_fixed_native_abi_and_failure(self) -> None:
        with patch.object(pilot, "_NATIVE_WRITES_ENABLED", True), \
             patch.object(pilot.sys, "platform", "win32"), \
             patch.object(pilot.ctypes, "WinDLL", create=True) as load:
            change = load.return_value.SystemParametersInfoW
            change.return_value = 1
            pilot._write_speed(12)
            load.assert_called_once_with("user32.dll", use_last_error=True, winmode=0x800)
            action, ui_param, pv_param, flags = change.call_args.args
            self.assertEqual((action, ui_param, pv_param.value, flags), (0x71, 0, 12, 3))
            self.assertEqual(change.argtypes, [pilot.wintypes.UINT, pilot.wintypes.UINT,
                                              pilot.wintypes.LPVOID, pilot.wintypes.UINT])
            self.assertIs(change.restype, pilot.wintypes.BOOL)
            change.return_value = 0
            with self.assertRaises(SettingError):
                pilot._write_speed(12)
            change.reset_mock()
            for value in (True, 0, 21):
                with self.subTest(value=value), self.assertRaises(SettingError):
                    pilot._write_speed(value)
            change.assert_not_called()

    def test_non_windows_never_loads_library(self) -> None:
        with patch.object(pilot, "_NATIVE_WRITES_ENABLED", True), \
             patch.object(pilot.sys, "platform", "linux"), \
             patch.object(pilot.ctypes, "WinDLL", create=True) as load:
            with self.assertRaises(SettingError):
                pilot._write_speed(12)
            load.assert_not_called()


class PointerSessionTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.binding = "verified-test-context"
        self.speed = 10
        self.review = Mock(return_value=True)
        self.review_scope = Mock(return_value=True)
        enabled = patch.object(pilot, "_NATIVE_WRITES_ENABLED", True)
        self.addCleanup(enabled.stop)
        enabled.start()
        reader = patch.object(pilot, "read_speed", side_effect=lambda: self.speed)
        self.addCleanup(reader.stop)
        self.read = reader.start()
        writer = patch.object(pilot, "_write_speed", side_effect=self.fake_write)
        self.addCleanup(writer.stop)
        self.write = writer.start()

    def fake_write(self, desired: int) -> None:
        records = sorted(self.directory.glob("*.json"))
        self.assertTrue(records)
        intent = read_record(records[-1])
        self.assertEqual((intent.before, intent.desired), (self.speed, desired))
        self.speed = desired

    def supervised(self) -> pilot.PointerSession:
        return pilot.PointerSession(self.directory, "desktop", "verified-test-context",
                                    lambda: self.binding, review=self.review)

    def autonomous(self, scope: pilot.Scope) -> pilot.PointerSession:
        return pilot.PointerSession(self.directory, "desktop", "verified-test-context",
                                    lambda: self.binding, scope=scope,
                                    review_scope=self.review_scope)

    def test_supervised_reviews_each_operation_and_preserves_records(self) -> None:
        session = self.supervised()
        first = session.apply(proposal(12))
        self.assertEqual(first, read_record(self.directory / "01.json"))
        self.review.assert_called_once_with(first, self.binding)
        second = session.apply(proposal(10))
        self.assertEqual(second, read_record(self.directory / "02.json"))
        self.assertEqual(self.review.call_count, 2)
        self.assertEqual(self.speed, 10)
        self.assertEqual(self.write.call_count, 2)
        with self.assertRaises(RecordError):
            self.supervised()

    def test_declined_review_does_not_write_or_save(self) -> None:
        self.review.return_value = False
        session = self.supervised()
        self.assertIsNone(session.apply(proposal(12)))
        self.write.assert_not_called()
        self.assertEqual(list(self.directory.iterdir()), [])
        with self.assertRaises(RecordError):
            session.apply(proposal(13))

    def test_autonomous_scope_approved_once_and_budget_enforced(self) -> None:
        scope = pilot.Scope(8, 14, 2, 60)
        session = self.autonomous(scope)
        self.review_scope.assert_called_once_with(scope, 10, self.binding)
        session.apply(proposal(12))
        session.apply(proposal(13))
        with self.assertRaisesRegex(RecordError, "budget"):
            session.apply(proposal(14))
        self.review_scope.assert_called_once()
        self.review.assert_not_called()
        self.assertEqual(self.write.call_count, 2)

    def test_declined_scope_does_not_write_or_save(self) -> None:
        self.review_scope.return_value = False
        with self.assertRaises(RecordError):
            self.autonomous(pilot.Scope(8, 14, 2, 60))
        self.write.assert_not_called()
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_scope_bounds_and_type(self) -> None:
        for args in ((0, 14, 2, 60), (14, 8, 2, 60), (8, 14, True, 60),
                     (8, 14, 9, 60), (8, 14, 2, 301)):
            with self.subTest(args=args), self.assertRaises((RecordError, SettingError)):
                pilot.Scope(*args)
        session = self.autonomous(pilot.Scope(8, 14, 2, 60))
        self.read.reset_mock()
        with self.assertRaisesRegex(RecordError, "outside approved"):
            session.apply(proposal(15))
        self.read.assert_not_called()
        self.write.assert_not_called()

    def test_expired_scope_and_supervised_review(self) -> None:
        with patch.object(pilot.time, "monotonic_ns", return_value=0) as clock:
            session = self.autonomous(pilot.Scope(8, 14, 2, 1))
            clock.return_value = 1_000_000_000
            with self.assertRaisesRegex(RecordError, "expired"):
                session.apply(proposal(12))
        self.write.assert_not_called()
        with patch.object(pilot.time, "monotonic_ns", return_value=0) as clock:
            session = self.supervised()

            def expire_review(intent: pilot.Intent, binding: str) -> bool:
                clock.return_value = 121_000_000_000
                return True

            self.review.side_effect = expire_review
            with self.assertRaises(RecordError):
                session.apply(proposal(12))
        self.write.assert_not_called()
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_context_change_after_review_blocks_write(self) -> None:
        session = self.supervised()

        def change_context(intent: pilot.Intent, binding: str) -> bool:
            self.binding = "different-context"
            return True

        self.review.side_effect = change_context
        with self.assertRaises(RecordError):
            session.apply(proposal(12))
        self.write.assert_not_called()
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_stop_and_malformed_requests_do_not_read_or_write(self) -> None:
        session = self.supervised()
        self.read.reset_mock()
        with self.assertRaises(RecordError):
            session.apply(b'{"schema_version":1,"setting":"windows.mouse.pointer_speed","desired":12,"approval":true}')
        self.read.assert_not_called()
        session.stop()
        with self.assertRaises(RecordError):
            session.apply(proposal(12))
        self.read.assert_not_called()
        self.write.assert_not_called()

    def test_drift_before_and_after_record(self) -> None:
        session = self.supervised()
        self.speed = 11
        with self.assertRaises(RecordError):
            session.apply(proposal(12))
        self.write.assert_not_called()
        self.assertEqual(list(self.directory.iterdir()), [])
        self.speed = 10
        self.read.side_effect = [10, 10, 10, 11]
        session = self.supervised()
        with self.assertRaises(RecordError):
            session.apply(proposal(12))
        self.write.assert_not_called()
        self.assertEqual(read_record(self.directory / "01.json").before, 10)

    def test_write_failure_or_mismatch_blocks_and_retains_record(self) -> None:
        for name, effect, expected in (("failure", SettingError("failed"), SettingError),
                                       ("mismatch", lambda desired: None, RecordError)):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                self.directory = Path(directory)
                self.speed = 10
                self.write.reset_mock()
                self.write.side_effect = effect
                session = self.supervised()
                with self.assertRaises(expected):
                    session.apply(proposal(12))
                self.assertEqual(read_record(self.directory / "01.json").before, 10)
                with self.assertRaises(RecordError):
                    session.apply(proposal(13))
                with self.assertRaises(RecordError):
                    self.supervised()
                self.write.assert_called_once_with(12)

    def test_release_gate_blocks_session_before_any_read(self) -> None:
        with patch.object(pilot, "_NATIVE_WRITES_ENABLED", False):
            with self.assertRaises(RecordError):
                self.supervised()
        self.read.assert_not_called()
        self.write.assert_not_called()


if __name__ == "__main__":
    unittest.main()
