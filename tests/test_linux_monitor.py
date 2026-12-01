from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from gnome_deck import linux_monitor as monitor
from gnome_deck.linux_diagnostics import DiagnosticError


class LinuxMonitorTests(unittest.TestCase):
    def test_cpu_aggregate_and_guest_overlap(self) -> None:
        before = monitor.parse_cpu("cpu 10 2 3 40 5 1 1 2 7 1\ncpu0 1 2 3 4")
        after = monitor.parse_cpu("cpu 30 2 13 90 10 3 4 12 27 1")
        self.assertEqual(before, (10, 2, 3, 40, 5, 1, 1, 2))
        self.assertEqual(monitor.cpu_active_percent(before, after), 35.0)

    def test_cpu_malformed_and_duplicate(self) -> None:
        for text in (None, "cpu0 1 2 3 4 5 6 7 8", "cpu 1 2",
                     "cpu 1 2 3 4 5 6 7 -8", "cpu 1 2 3 4 5 6 7 99999999999999999999",
                     "cpu 1 2 3 4 5 6 7 8\ncpu 1 2 3 4 5 6 7 8"):
            with self.subTest(text=text):
                self.assertIsNone(monitor.parse_cpu(text))

    def test_cpu_reset_no_ticks_or_missing(self) -> None:
        before = (1, 2, 3, 4, 5, 6, 7, 8)
        for after in (None, before, (2, 2, 3, 4, 4, 6, 7, 8)):
            self.assertIsNone(monitor.cpu_active_percent(before, after))
        self.assertEqual(monitor.cpu_active_percent(before, (1, 2, 3, 5, 5, 6, 7, 8)), 0)

    def test_memory_pressure_semantics(self) -> None:
        self.assertEqual(monitor.parse_memory_pressure(
            "some avg10=1.25 avg60=2.00 avg300=3.00 total=5\nfull avg10=0.00"), 1.25)
        self.assertEqual(monitor.parse_memory_pressure("some avg10=0.00"), 0)

    def test_pressure_invalid(self) -> None:
        for text in (None, "full avg10=1.00", "some avg10=100.01", "some avg10=NaN",
                     "some avg10=-1", "some avg10=1 avg10=2", "some avg10=1\nsome avg10=1"):
            self.assertIsNone(monitor.parse_memory_pressure(text))

    def test_thermal_units_and_range(self) -> None:
        for text, expected in (("47000\n", 47000), ("-5000", -5000), ("bad", None),
                               ("-273151", None), ("1000001", None)):
            with patch.object(monitor, "_text", return_value=text) as read:
                self.assertEqual(monitor._temperature(2), expected)
                read.assert_called_once_with("/sys/class/thermal/thermal_zone2/temp")

    def test_battery_selected_numeric_fields_only(self) -> None:
        with patch.object(monitor, "_text", side_effect=["Battery\n", "1", "75", "12000000", "30000000", "1"]) as read:
            self.assertEqual(monitor._battery(0), {
                "battery_percent": 75, "battery_power_uw": 12000000,
                "battery_energy_remaining_uwh": 30000000})
            self.assertEqual([call.args[0].rsplit("/", 1)[-1] for call in read.call_args_list],
                             ["type", "present", "capacity", "power_now", "energy_now", "present"])

    def test_battery_absent_invalid_and_removed(self) -> None:
        for responses in (["Mains", "1"], ["Battery", "0"],
                          ["Battery", "1", "80", "10", "20", "0"]):
            with patch.object(monitor, "_text", side_effect=responses):
                self.assertTrue(all(value is None for value in monitor._battery(1).values()))
        with patch.object(monitor, "_text", side_effect=["Battery", "1", "101", "-1", "0", "1"]):
            self.assertEqual(monitor._battery(1), {
                "battery_percent": None, "battery_power_uw": None,
                "battery_energy_remaining_uwh": 0})

    def test_summary_observed_partial_unavailable_and_not_requested(self) -> None:
        self.assertEqual(monitor._summarize([0, 10, None]), {
            "state": "partial", "observed_samples": 2, "missing_samples": 1,
            "min": 0, "mean": 5, "max": 10})
        self.assertEqual(monitor._summarize([0])["state"], "observed")
        self.assertEqual(monitor._summarize([None])["state"], "unavailable")
        self.assertEqual(monitor._summarize([None], False)["state"], "not_requested")

    def test_bounded_collection_and_no_optional_reads_by_default(self) -> None:
        with patch.object(sys, "platform", "linux"), \
             patch.object(monitor.time, "sleep") as sleep, \
             patch.object(monitor.time, "monotonic_ns", side_effect=[0, 2_500_000_000]), \
             patch.object(monitor, "_text", side_effect=[
                 "cpu 1 0 0 1 0 0 0 0", "cpu 2 0 0 2 0 0 0 0", "some avg10=0.00",
                 "cpu 3 0 0 3 0 0 0 0", None]), \
             patch.object(monitor, "_memory", side_effect=[
                 {"memory_available_bytes": 100}, {"memory_available_bytes": None}]), \
             patch.object(monitor, "_temperature") as temp, patch.object(monitor, "_battery") as battery:
            result = monitor.collect(2, 1)
        self.assertEqual(sleep.call_count, 2)
        temp.assert_not_called()
        battery.assert_not_called()
        self.assertEqual(result["elapsed_ms"], 2500)
        self.assertEqual(result["metrics"]["cpu_active_percent"]["mean"], 50)
        self.assertEqual(result["metrics"]["memory_available_bytes"]["state"], "partial")
        self.assertEqual(result["metrics"]["memory_pressure_some_avg10_percent"]["state"], "partial")
        self.assertEqual(result["metrics"]["battery_percent"]["state"], "not_requested")
        self.assertEqual(result["authorization"], "none")

    def test_opt_in_and_missing_cpu_baseline(self) -> None:
        with patch.object(sys, "platform", "linux"), patch.object(monitor.time, "sleep"), \
             patch.object(monitor, "_text", return_value=None), \
             patch.object(monitor, "_memory", return_value={"memory_available_bytes": None}), \
             patch.object(monitor, "_temperature", return_value=42000) as temp, \
             patch.object(monitor, "_battery", return_value={"battery_percent": 0}) as battery:
            result = monitor.collect(1, 1, thermal_zone=3, battery_index=1)
        temp.assert_called_once_with(3)
        battery.assert_called_once_with(1)
        self.assertEqual(result["metrics"]["cpu_active_percent"]["state"], "unavailable")
        self.assertEqual(result["metrics"]["battery_percent"]["min"], 0)
        self.assertEqual(result["metrics"]["battery_power_uw"]["state"], "unavailable")

    def test_invalid_bounds_fail_before_reads(self) -> None:
        with patch.object(sys, "platform", "linux"), patch.object(monitor, "_text") as read:
            for args, kwargs in (((0, 1), {}), ((31, 1), {}), ((True, 1), {}),
                                 ((1, 11), {}), ((1, 1), {"thermal_zone": 64}),
                                 ((1, 1), {"battery_index": -1}), ((1, 1), {"battery_index": True})):
                with self.assertRaises(DiagnosticError):
                    monitor.collect(*args, **kwargs)
            read.assert_not_called()
        with patch.object(sys, "platform", "win32"), patch.object(monitor, "_text") as read:
            with self.assertRaises(DiagnosticError):
                monitor.collect()
            read.assert_not_called()

    def test_cli_and_interruption(self) -> None:
        with patch.object(sys, "argv", ["linux_monitor", "--samples", "1", "--interval", "1"]), \
             patch.object(monitor, "collect", return_value={"schema_version": 1}) as collect, \
             redirect_stdout(io.StringIO()) as out:
            self.assertEqual(monitor.main(), 0)
            self.assertEqual(json.loads(out.getvalue()), {"schema_version": 1})
            collect.assert_called_once_with(1, 1, thermal_zone=None, battery_index=None)
        with patch.object(sys, "argv", ["linux_monitor"]), \
             patch.object(monitor, "collect", side_effect=KeyboardInterrupt), \
             redirect_stderr(io.StringIO()):
            self.assertEqual(monitor.main(), 2)


if __name__ == "__main__":
    unittest.main()
