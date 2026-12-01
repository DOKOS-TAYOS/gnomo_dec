from __future__ import annotations

import ctypes
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from gnome_deck import windows_settings as settings


class WindowsSettingTests(unittest.TestCase):
    def test_validate_exact_range_and_type(self) -> None:
        for value in (1, 10, 20):
            self.assertEqual(settings.validate_speed(value), value)
        for value in (0, 21, -1, True, 10.0, "10", None, {}):
            with self.subTest(value=value), self.assertRaises(settings.SettingError):
                settings.validate_speed(value)

    def test_manual_plan_preserves_original_and_grants_no_permission(self) -> None:
        self.assertEqual(settings.manual_plan(10, 12), {
            "schema_version": 1,
            "setting": settings.SETTING,
            "effect": "manual_advice",
            "before": 10,
            "desired": 12,
            "rollback_value": 10,
            "status": "manual_change_proposed",
            "authorization": "none",
        })

    def test_noop_plan(self) -> None:
        self.assertEqual(settings.manual_plan(10, 10)["status"], "no_change_needed")

    def test_verification_is_observation_only(self) -> None:
        self.assertEqual(settings.compare_speed(10, 10)["status"], "matches_expected")
        self.assertEqual(settings.compare_speed(10, 11)["status"], "mismatch")
        self.assertNotIn("applied", settings.compare_speed(10, 10).values())

    def test_invalid_plan_and_verification(self) -> None:
        for operation in (settings.manual_plan, settings.compare_speed):
            for args in ((True, 10), (10, 21)):
                with self.subTest(operation=operation, args=args), self.assertRaises(settings.SettingError):
                    operation(*args)

    def test_non_windows_fails_closed(self) -> None:
        with patch.object(settings.sys, "platform", "linux"):
            with self.assertRaisesRegex(settings.SettingError, "Windows"):
                settings.read_speed()

    def test_native_query_uses_fixed_read_only_operation(self) -> None:
        with patch.object(settings.sys, "platform", "win32"), \
             patch.object(settings.ctypes, "WinDLL", create=True) as load:
            query = load.return_value.SystemParametersInfoW

            def fake_query(action: int, param: int, output: object, flags: int) -> int:
                self.assertEqual((action, param, flags), (0x0070, 0, 0))
                ctypes.cast(output, ctypes.POINTER(ctypes.c_int)).contents.value = 12
                return 1

            query.side_effect = fake_query
            self.assertEqual(settings.read_speed(), 12)
            load.assert_called_once_with("user32.dll", use_last_error=True, winmode=0x800)
            query.assert_called_once()

    def test_native_failure_is_not_a_default_speed(self) -> None:
        with patch.object(settings.sys, "platform", "win32"), \
             patch.object(settings.ctypes, "WinDLL", create=True) as load:
            load.return_value.SystemParametersInfoW.return_value = 0
            with self.assertRaises(settings.SettingError):
                settings.read_speed()
            load.side_effect = OSError("private path")
            with self.assertRaises(settings.SettingError) as error:
                settings.read_speed()
            self.assertNotIn("private path", str(error.exception))

    def test_native_out_of_range_is_rejected(self) -> None:
        with patch.object(settings.sys, "platform", "win32"), \
             patch.object(settings.ctypes, "WinDLL", create=True) as load:
            load.return_value.SystemParametersInfoW.return_value = 1
            # The output remains zero despite the success flag.
            with self.assertRaises(settings.SettingError):
                settings.read_speed()

    def test_cli_mismatch_and_read(self) -> None:
        for args, status, field, value in (
            (["read"], 0, "observed", 10),
            (["plan", "12"], 0, "rollback_value", 10),
            (["verify", "10"], 0, "status", "matches_expected"),
            (["verify", "12"], 3, "status", "mismatch"),
        ):
            with self.subTest(args=args), patch.object(sys, "argv", ["settings", *args]), \
                 patch.object(settings, "read_speed", return_value=10), \
                 redirect_stdout(io.StringIO()) as output:
                self.assertEqual(settings.main(), status)
                self.assertEqual(json.loads(output.getvalue())[field], value)

    def test_cli_invalid_desired_does_not_read_device(self) -> None:
        with patch.object(sys, "argv", ["settings", "plan", "21"]), \
             patch.object(settings, "read_speed") as read, redirect_stderr(io.StringIO()):
            self.assertEqual(settings.main(), 2)
            read.assert_not_called()

    def test_cli_has_no_write_subcommand(self) -> None:
        with patch.object(sys, "argv", ["settings", "apply", "12"]), \
             patch.object(settings, "read_speed") as read, redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                settings.main()
            self.assertEqual(error.exception.code, 2)
            read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
