from __future__ import annotations

import ctypes
import io
import json
import socket
import tempfile
import unittest
from pathlib import Path
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

from gnome_deck import _pointer_execution as pilot
from gnome_deck.manual_recovery import RecordError, read_record
from gnome_deck.windows_settings import SETTING, SettingError


def proposal(desired: int) -> bytes:
    return json.dumps({"schema_version": 1, "setting": SETTING, "desired": desired}).encode()


def frame(payload: bytes) -> bytes:
    return len(payload).to_bytes(2, "big") + payload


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
        self.assertEqual(json.loads((self.directory / "01.observed.json").read_text()), {
            "schema_version": 1, "intent_digest": first.digest,
            "status": "desired_observed", "observed": 12,
        })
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
                self.assertFalse((self.directory / "01.observed.json").exists())
                with self.assertRaises(RecordError):
                    session.apply(proposal(13))
                with self.assertRaises(RecordError):
                    self.supervised()
                self.write.assert_called_once_with(12)

    def test_failed_intent_persistence_prevents_native_write(self) -> None:
        session = self.supervised()
        with patch.object(pilot.os, "fsync", side_effect=OSError("disk failure")):
            with self.assertRaises(OSError):
                session.apply(proposal(12))
        self.write.assert_not_called()
        self.assertFalse((self.directory / "01.observed.json").exists())
        with self.assertRaises(RecordError):
            session.apply(proposal(13))

    def test_failed_receipt_persistence_stops_after_write(self) -> None:
        session = self.supervised()
        with patch.object(pilot, "_record_observation", side_effect=OSError("disk failure")):
            with self.assertRaises(OSError):
                session.apply(proposal(12))
        self.write.assert_called_once_with(12)
        self.assertEqual(self.speed, 12)
        self.assertEqual(read_record(self.directory / "01.json").before, 10)
        self.assertFalse((self.directory / "01.observed.json").exists())
        with self.assertRaises(RecordError):
            session.apply(proposal(13))
        with self.assertRaises(RecordError):
            self.supervised()

    def test_connected_channel_applies_preapproved_proposals(self) -> None:
        session = self.autonomous(pilot.Scope(8, 14, 2, 60))
        server, client = socket.socketpair()
        with server, client:
            client.sendall(frame(proposal(12)) + frame(proposal(13)))
            client.shutdown(socket.SHUT_WR)
            pilot._serve_channel(session, server)
            client.settimeout(1)
            replies = client.recv(2)
            if len(replies) == 1:
                replies += client.recv(1)
            self.assertEqual(replies, b"OO")
        self.review_scope.assert_called_once()
        self.review.assert_not_called()
        self.assertEqual(self.write.call_count, 2)
        self.assertEqual(self.speed, 13)
        self.assertTrue((self.directory / "02.observed.json").is_file())
        with self.assertRaises(RecordError):
            session.apply(proposal(14))

    def test_bad_frames_stop_without_read_or_write(self) -> None:
        for payload in (b"\x00\x00", (1025).to_bytes(2, "big"), b"\x00",
                        b"\x00\x08{}", frame(b'{"approval":true}')):
            with self.subTest(payload=payload):
                session = self.supervised()
                self.read.reset_mock()
                server, client = socket.socketpair()
                with server, client:
                    client.sendall(payload)
                    client.shutdown(socket.SHUT_WR)
                    with self.assertRaises(RecordError):
                        pilot._serve_channel(session, server)
                self.read.assert_not_called()
                self.write.assert_not_called()
                self.assertEqual(list(self.directory.iterdir()), [])
                with self.assertRaises(RecordError):
                    session.apply(proposal(12))

    def test_channel_timeout_stops_without_read_or_write(self) -> None:
        session = self.supervised()
        self.read.reset_mock()
        server, client = socket.socketpair()
        with server, client, patch.object(pilot, "CHANNEL_TIMEOUT_SECONDS", 0):
            with self.assertRaisesRegex(RecordError, "timed out"):
                pilot._serve_channel(session, server)
        self.read.assert_not_called()
        self.write.assert_not_called()

    def test_lost_reply_preserves_evidence_and_disallows_replay(self) -> None:
        session = self.supervised()
        payload = proposal(12)
        channel = Mock(spec=socket.socket)
        channel.recv.side_effect = [len(payload).to_bytes(2, "big"), payload]
        channel.sendall.side_effect = BrokenPipeError()
        with self.assertRaises(BrokenPipeError):
            pilot._serve_channel(session, channel)
        self.write.assert_called_once_with(12)
        self.assertTrue((self.directory / "01.observed.json").is_file())
        with self.assertRaises(RecordError):
            session.apply(proposal(12))

    def test_recovery_inspection_separates_past_receipt_from_current_value(self) -> None:
        session = self.supervised()
        session.apply(proposal(12))
        path = self.directory / "01.json"
        receipt = self.directory / "01.observed.json"
        saved = receipt.read_bytes()
        self.speed = 11
        result = pilot._inspect_pilot_record(path, "desktop")
        self.assertEqual(result["status"], "different_observed")
        self.assertEqual(result["observation_receipt"], "matches_intent")
        self.assertEqual(result["authorization"], "none")
        self.assertFalse(result["automatic_recovery"])
        receipt.write_bytes(saved + b"x")
        self.assertEqual(pilot._inspect_pilot_record(path, "desktop")["observation_receipt"],
                         "invalid_or_unavailable")
        receipt.unlink()
        self.assertEqual(pilot._inspect_pilot_record(path, "desktop")["observation_receipt"],
                         "missing")
        self.write.assert_called_once_with(12)

    def test_channel_decline_returns_no_change_approval(self) -> None:
        self.review.return_value = False
        session = self.supervised()
        server, client = socket.socketpair()
        with server, client:
            client.sendall(frame(proposal(12)))
            pilot._serve_channel(session, server)
            client.settimeout(1)
            self.assertEqual(client.recv(1), b"D")
        self.write.assert_not_called()
        self.assertEqual(list(self.directory.iterdir()), [])
        with self.assertRaises(RecordError):
            session.apply(proposal(12))

    def test_release_gate_blocks_session_before_any_read(self) -> None:
        with patch.object(pilot, "_NATIVE_WRITES_ENABLED", False):
            with self.assertRaises(RecordError):
                self.supervised()
        self.read.assert_not_called()
        self.write.assert_not_called()


class ConsolePreflightTests(unittest.TestCase):
    def test_native_console_and_token_query(self) -> None:
        for active_id, elevated, allowed in ((7, 0, True), (8, 0, False),
                                             (0xFFFFFFFF, 0, False), (7, 1, False)):
            with self.subTest(active=active_id, elevated=elevated), \
                 patch.object(pilot.sys, "platform", "win32"), \
                 patch.object(pilot, "_require_terminal"), \
                 patch.object(pilot.ctypes, "WinDLL", create=True) as load:
                kernel, security = Mock(), Mock()
                load.side_effect = [kernel, security]

                def get_session(pid: int, output: object) -> int:
                    ctypes.cast(output, ctypes.POINTER(pilot.wintypes.DWORD)).contents.value = 7
                    return 1

                def open_token(process: object, access: int, output: object) -> int:
                    self.assertEqual(access, pilot.TOKEN_QUERY)
                    ctypes.cast(output, ctypes.POINTER(pilot.wintypes.HANDLE)).contents.value = 123
                    return 1

                def token_info(token: object, kind: int, output: object,
                               size: int, returned: object) -> int:
                    self.assertEqual((token.value, kind), (123, pilot.TOKEN_ELEVATION_CLASS))
                    ctypes.cast(output, ctypes.POINTER(pilot.wintypes.DWORD)).contents.value = elevated
                    ctypes.cast(returned, ctypes.POINTER(pilot.wintypes.DWORD)).contents.value = size
                    return 1

                kernel.ProcessIdToSessionId.side_effect = get_session
                kernel.WTSGetActiveConsoleSessionId.return_value = active_id
                security.OpenProcessToken.side_effect = open_token
                security.GetTokenInformation.side_effect = token_info
                kernel.CloseHandle.return_value = 1
                if allowed:
                    self.assertEqual(pilot._console_session(), 7)
                else:
                    with self.assertRaises(RecordError):
                        pilot._console_session()
                if active_id == 7:
                    kernel.CloseHandle.assert_called_once()
                else:
                    security.OpenProcessToken.assert_not_called()

    def test_console_transition_and_failed_token_query(self) -> None:
        for reason in ("session_transition", "token_failure", "unexpected_size", "close_failure"):
            with self.subTest(reason=reason), patch.object(pilot.sys, "platform", "win32"), \
                 patch.object(pilot, "_require_terminal"), \
                 patch.object(pilot.ctypes, "WinDLL", create=True) as load:
                kernel, security = Mock(), Mock()
                load.side_effect = [kernel, security]

                def get_session(pid: int, output: object) -> int:
                    ctypes.cast(output, ctypes.POINTER(pilot.wintypes.DWORD)).contents.value = 7
                    return 1

                def open_token(process: object, access: int, output: object) -> int:
                    ctypes.cast(output, ctypes.POINTER(pilot.wintypes.HANDLE)).contents.value = 123
                    return 1

                def info(token: object, kind: int, output: object,
                         size: int, returned: object) -> int:
                    if reason == "token_failure":
                        return 0
                    if reason != "unexpected_size":
                        ctypes.cast(returned, ctypes.POINTER(pilot.wintypes.DWORD)).contents.value = size
                    return 1

                kernel.ProcessIdToSessionId.side_effect = get_session
                kernel.WTSGetActiveConsoleSessionId.side_effect = [7, 8 if reason == "session_transition" else 7]
                security.OpenProcessToken.side_effect = open_token
                security.GetTokenInformation.side_effect = info
                kernel.CloseHandle.return_value = reason != "close_failure"
                with self.assertRaises(RecordError):
                    pilot._console_session()
                kernel.CloseHandle.assert_called_once()

    def test_non_windows_fails_before_loading_dlls(self) -> None:
        with patch.object(pilot.sys, "platform", "linux"), \
             patch.object(pilot.ctypes, "WinDLL", create=True) as load:
            with self.assertRaises(RecordError):
                pilot._console_session()
            load.assert_not_called()


class OperatorHostTests(unittest.TestCase):
    def test_disabled_host_never_prompts_or_probes(self) -> None:
        with patch.object(pilot, "_NATIVE_WRITES_ENABLED", False), \
             patch("builtins.input") as prompt, patch.object(pilot, "_console_session") as probe:
            with self.assertRaises(RecordError):
                pilot._operator_session(Path("unused"), "desktop", "a" * 40)
            prompt.assert_not_called()
            probe.assert_not_called()

    def test_local_approval_and_stop(self) -> None:
        for scope in (None, pilot.Scope(8, 14, 2, 60)):
            with self.subTest(scope=scope), tempfile.TemporaryDirectory() as directory:
                speed = 10

                def fake_write(desired: int) -> None:
                    nonlocal speed
                    speed = desired

                approval = "APPLY" if scope is None else "AUTHORIZE"
                with patch.object(pilot, "_NATIVE_WRITES_ENABLED", True), \
                     patch.object(pilot, "_require_terminal"), \
                     patch("gnome_deck.manual_recovery._require_terminal"), \
                     patch.object(pilot, "_console_session", return_value=7), \
                     patch.object(pilot, "read_speed", side_effect=lambda: speed), \
                     patch.object(pilot, "_write_speed", side_effect=fake_write) as write, \
                     patch("builtins.input", side_effect=["ISOLATED", "READ", approval]) as prompt, \
                     patch.object(pilot.sys, "stdin", io.StringIO(proposal(12).decode() + "\nSTOP\n")), \
                     redirect_stdout(io.StringIO()):
                    pilot._operator_session(Path(directory), "desktop", "a" * 40, scope=scope)
                self.assertEqual(prompt.call_count, 3)
                write.assert_called_once_with(12)
                self.assertEqual(read_record(Path(directory) / "01.json").before, 10)

    def test_channel_proposals_do_not_supply_local_approval(self) -> None:
        server, client = socket.socketpair()
        with server, client, tempfile.TemporaryDirectory() as directory:
            client.sendall(frame(proposal(12)))
            client.shutdown(socket.SHUT_WR)
            speed = 10

            def fake_write(desired: int) -> None:
                nonlocal speed
                speed = desired

            with patch.object(pilot, "_NATIVE_WRITES_ENABLED", True), \
                 patch.object(pilot, "_require_terminal"), \
                 patch("gnome_deck.manual_recovery._require_terminal"), \
                 patch.object(pilot, "_console_session", return_value=7), \
                 patch.object(pilot, "read_speed", side_effect=lambda: speed), \
                 patch.object(pilot, "_write_speed", side_effect=fake_write) as write, \
                 patch("builtins.input", side_effect=["ISOLATED", "READ", "APPLY"]) as prompt, \
                 redirect_stdout(io.StringIO()):
                pilot._operator_session(Path(directory), "desktop", "a" * 40, channel=server)
            self.assertEqual(prompt.call_count, 3)
            write.assert_called_once_with(12)
            client.settimeout(1)
            self.assertEqual(client.recv(1), b"O")

    def test_declined_isolation_or_read_has_no_probe(self) -> None:
        for responses in (["NO"], ["ISOLATED", "NO"]):
            with self.subTest(responses=responses), \
                 patch.object(pilot, "_NATIVE_WRITES_ENABLED", True), \
                 patch.object(pilot, "_require_terminal"), \
                 patch("gnome_deck.manual_recovery._require_terminal"), \
                 patch("builtins.input", side_effect=responses), \
                 patch.object(pilot, "_console_session") as probe, redirect_stdout(io.StringIO()):
                pilot._operator_session(Path("unused"), "desktop", "a" * 40)
                probe.assert_not_called()

    def test_proposal_cannot_replace_operator_approval(self) -> None:
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(pilot, "_NATIVE_WRITES_ENABLED", True), \
             patch.object(pilot, "_require_terminal"), \
             patch("gnome_deck.manual_recovery._require_terminal"), \
             patch.object(pilot, "_console_session", return_value=7), \
             patch.object(pilot, "read_speed", return_value=10), \
             patch.object(pilot, "_write_speed") as write, \
             patch("builtins.input", side_effect=["ISOLATED", "READ"]) as prompt, \
             patch.object(pilot.sys, "stdin", io.StringIO("APPLY\n")), redirect_stdout(io.StringIO()):
            with self.assertRaises(RecordError):
                pilot._operator_session(Path(directory), "desktop", "a" * 40)
            prompt.assert_called()
            self.assertEqual(prompt.call_count, 2)
            write.assert_not_called()
            self.assertEqual(list(Path(directory).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
