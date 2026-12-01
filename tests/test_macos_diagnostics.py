from __future__ import annotations

import ctypes
import errno
import io
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest.mock import Mock, patch

from gnome_deck import macos_diagnostics as diag


BATTERY = (
    b"Now drawing from 'Battery Power'\n"
    b" -InternalBattery-0 (id=12345678)\t75%; discharging; 3:10 remaining present: true\n"
)


class MacOSDiagnosticsTests(unittest.TestCase):
    def test_architecture_and_translation(self) -> None:
        for machine, translated, expected in (
            ("arm64", 0, "apple_silicon"), ("arm64", None, "apple_silicon"),
            ("x86_64", 1, "apple_silicon"), ("x86_64", 0, "intel"),
            ("x86_64", None, "unknown"), ("arm64", 1, "unknown"),
            ("other", 0, "unknown"),
        ):
            with self.subTest(machine=machine, translated=translated):
                self.assertEqual(diag.classify_architecture(machine, translated), expected)

    def test_sysctl_abi_and_read_only_arguments(self) -> None:
        for name, value_type, expected in (
            ("hw.memsize", ctypes.c_uint64, 32 * 1024**3),
            ("hw.logicalcpu", ctypes.c_int, 12),
            ("hw.physicalcpu", ctypes.c_int, 8),
            ("sysctl.proc_translated", ctypes.c_int, 1),
        ):
            def native(key: bytes, old: object, size: object, new: object, newlen: int) -> int:
                self.assertEqual(key, name.encode("ascii"))
                self.assertIsNone(new)
                self.assertEqual(newlen, 0)
                self.assertEqual(ctypes.cast(size, ctypes.POINTER(ctypes.c_size_t))[0],
                                 ctypes.sizeof(value_type))
                ctypes.cast(old, ctypes.POINTER(value_type))[0] = expected
                return 0
            getter = Mock(side_effect=native)
            with patch.object(ctypes, "CDLL", return_value=SimpleNamespace(sysctlbyname=getter)) as load:
                self.assertEqual(diag._sysctl(name), expected)
                load.assert_called_once_with("/usr/lib/libSystem.B.dylib", use_errno=True)
            getter.assert_called_once()

    def test_sysctl_failure_and_missing_translation_flag(self) -> None:
        def fail(*args: object) -> int:
            ctypes.set_errno(errno.ENOENT)
            return -1

        with patch.object(ctypes, "CDLL", return_value=SimpleNamespace(sysctlbyname=Mock(side_effect=fail))):
            self.assertEqual(diag._sysctl("sysctl.proc_translated"), 0)
            self.assertIsNone(diag._sysctl("hw.memsize"))
        with patch.object(ctypes, "CDLL", side_effect=OSError):
            self.assertIsNone(diag._sysctl("hw.logicalcpu"))

    def test_sysctl_wrong_size_and_unapproved_key(self) -> None:
        def short(key: bytes, old: object, size: object, new: object, newlen: int) -> int:
            ctypes.cast(size, ctypes.POINTER(ctypes.c_size_t))[0] = 4
            return 0

        with patch.object(ctypes, "CDLL", return_value=SimpleNamespace(sysctlbyname=Mock(side_effect=short))):
            self.assertIsNone(diag._sysctl("hw.memsize"))
        with patch.object(ctypes, "CDLL") as load:
            with self.assertRaises(diag.DiagnosticError):
                diag._sysctl("kern.hostname")
            load.assert_not_called()

    def test_battery_parse_and_privacy(self) -> None:
        result = diag.parse_battery(BATTERY)
        self.assertEqual(result, {"power_source": "battery", "battery_percent": 75})
        self.assertNotIn("12345678", json.dumps(result))
        self.assertEqual(diag.parse_battery(BATTERY.replace(b"75%", b"0%"))["battery_percent"], 0)
        self.assertEqual(diag.parse_battery(BATTERY.replace(b"75%", b"100%"))["battery_percent"], 100)

    def test_ac_without_internal_battery(self) -> None:
        self.assertEqual(diag.parse_battery(b"Now drawing from 'AC Power'\n"),
                         {"power_source": "ac", "battery_percent": None})
        self.assertEqual(diag.parse_battery(BATTERY.replace(b"Battery Power", b"AC Power"))["power_source"], "ac")

    def test_invalid_missing_and_multiple_batteries(self) -> None:
        for raw in (
            b"", b"\xff", b"x" * (diag.MAX_BATTERY_OUTPUT + 1),
            BATTERY.replace(b"75%", b"101%"),
            BATTERY.replace(b"75%", b"-1%"),
            BATTERY.replace(b"75%", b"NaN%"),
            BATTERY.replace(b"present: true", b"present: false"),
            BATTERY.replace(b"present: true", b""),
            BATTERY.replace(b"InternalBattery-", b"UPS-"),
            BATTERY + BATTERY.splitlines()[1] + b"\n",
        ):
            with self.subTest(raw=raw[:90]):
                self.assertIsNone(diag.parse_battery(raw)["battery_percent"])
        self.assertIsNone(diag.parse_battery(b"Now drawing from 'UPS Power'\n")["power_source"])

    def test_fixed_native_battery_command(self) -> None:
        with patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout=BATTERY)) as run:
            self.assertEqual(diag._battery()["battery_percent"], 75)
            run.assert_called_once_with(
                ["/usr/bin/pmset", "-g", "batt"], stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, timeout=5, check=False,
                env={"LC_ALL": "C", "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"})

    def test_battery_command_failure_is_unknown(self) -> None:
        for error in (OSError, subprocess.TimeoutExpired("pmset", 5)):
            with patch.object(subprocess, "run", side_effect=error):
                self.assertEqual(diag._battery(), {"power_source": None, "battery_percent": None})
        with patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=1, stdout=BATTERY)):
            self.assertIsNone(diag._battery()["battery_percent"])

    def test_collect_default_does_not_read_battery(self) -> None:
        with patch.object(sys, "platform", "darwin"), \
             patch.object(diag.os, "uname", create=True, return_value=SimpleNamespace(machine="arm64", nodename="private")), \
             patch.object(diag, "_sysctl", side_effect=[0, 10, 10, 16 * 1024**3]) as sysctl, \
             patch.object(diag, "_battery") as battery:
            result = diag.collect()
        battery.assert_not_called()
        self.assertEqual([call.args[0] for call in sysctl.call_args_list],
                         ["sysctl.proc_translated", "hw.logicalcpu", "hw.physicalcpu", "hw.memsize"])
        self.assertEqual(result["architecture"], "apple_silicon")
        self.assertEqual(result["logical_cpus_reported"], 10)
        self.assertEqual(result["memory_total_bytes"], 16 * 1024**3)
        self.assertFalse(result["rosetta_translated"])
        self.assertFalse(result["battery_requested"])
        self.assertEqual(result["authorization"], "none")
        self.assertNotIn("private", json.dumps(result))

    def test_collect_optional_and_inconsistent_values(self) -> None:
        with patch.object(sys, "platform", "darwin"), \
             patch.object(diag.os, "uname", create=True, return_value=SimpleNamespace(machine="x86_64")), \
             patch.object(diag, "_sysctl", side_effect=[1, 4, 8, 0]), \
             patch.object(diag, "_battery", return_value=diag.parse_battery(BATTERY)) as battery:
            result = diag.collect(include_battery=True)
        battery.assert_called_once_with()
        self.assertTrue(result["rosetta_translated"])
        self.assertEqual(result["architecture"], "apple_silicon")
        self.assertIsNone(result["physical_cpus_reported"])
        self.assertIsNone(result["memory_total_bytes"])
        self.assertEqual(result["battery_percent"], 75)

    def test_missing_machine_and_native_values(self) -> None:
        with patch.object(sys, "platform", "darwin"), \
             patch.object(diag.os, "uname", create=True, side_effect=OSError), \
             patch.object(diag, "_sysctl", side_effect=[2, True, -1, None]):
            result = diag.collect()
        self.assertEqual(result["machine_reported"], "unknown")
        self.assertEqual(result["architecture"], "unknown")
        self.assertIsNone(result["rosetta_translated"])
        self.assertIsNone(result["logical_cpus_reported"])
        self.assertIsNone(result["physical_cpus_reported"])
        self.assertIsNone(result["memory_total_bytes"])

    def test_reject_platform_and_wrong_type_before_native_reads(self) -> None:
        with patch.object(diag, "_sysctl") as getter:
            with patch.object(sys, "platform", "linux"), self.assertRaises(diag.DiagnosticError):
                diag.collect()
            with patch.object(sys, "platform", "darwin"), self.assertRaises(diag.DiagnosticError):
                diag.collect(include_battery=1)
            getter.assert_not_called()

    def test_cli_and_interruption(self) -> None:
        with patch.object(sys, "argv", ["macos_diagnostics", "--battery"]), \
             patch.object(diag, "collect", return_value={"schema_version": 1}) as collect, \
             redirect_stdout(io.StringIO()) as out:
            self.assertEqual(diag.main(), 0)
            self.assertEqual(json.loads(out.getvalue()), {"schema_version": 1})
            collect.assert_called_once_with(include_battery=True)
        with patch.object(sys, "argv", ["macos_diagnostics"]), \
             patch.object(diag, "collect", side_effect=KeyboardInterrupt), \
             redirect_stderr(io.StringIO()):
            self.assertEqual(diag.main(), 2)


if __name__ == "__main__":
    unittest.main()
