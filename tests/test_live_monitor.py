from __future__ import annotations

import json
import subprocess
import unittest
from typing import Any
from unittest.mock import Mock, patch

from gnome_deck.live_monitor import capture
from gnome_deck.monitor import MonitorError


def trace() -> dict[str, Any]:
    return {
        "schema_version": 1, "requested_samples": 1, "interval_seconds": 2,
        "gpu_requested": False, "samples": [{
            "elapsed_ms": 100, "cpu_percent": 12, "memory_available_bytes": 1000,
            "disk_bytes_per_second": 0, "gpu_max_instance_percent": None,
        }],
    }


class LiveMonitorTests(unittest.TestCase):
    @patch("gnome_deck.live_monitor.collector_command", return_value=["fixed-collector"])
    @patch("gnome_deck.live_monitor.subprocess.run")
    def test_validated_capture(self, run: Mock, command: Mock) -> None:
        run.return_value = subprocess.CompletedProcess(
            ["fixed-collector"], 0, json.dumps(trace()).encode(), b"",
        )
        self.assertEqual(capture(1, 2, False, 20), trace())
        command.assert_called_once_with(1, 2, False)
        run.assert_called_once_with(
            ["fixed-collector"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=20, check=False,
        )

    @patch("gnome_deck.live_monitor.collector_command", return_value=["fixed-collector"])
    @patch("gnome_deck.live_monitor.subprocess.run")
    def test_timeout_and_failure_do_not_accept_output(self, run: Mock, command: Mock) -> None:
        run.side_effect = subprocess.TimeoutExpired("fixed-collector", 20, output=b"private")
        with self.assertRaisesRegex(MonitorError, "timed out") as error:
            capture(1, 2, False, 20)
        self.assertNotIn("private", str(error.exception))
        run.side_effect = None
        run.return_value = subprocess.CompletedProcess([], 1, json.dumps(trace()).encode(), b"private")
        with self.assertRaises(MonitorError):
            capture(1, 2, False, 20)
        run.return_value = subprocess.CompletedProcess([], 0, b"not json", b"")
        with self.assertRaises(MonitorError):
            capture(1, 2, False, 20)

    @patch("gnome_deck.live_monitor.collector_command", return_value=["fixed-collector"])
    @patch("gnome_deck.live_monitor.subprocess.run")
    def test_mismatched_valid_trace_rejected(self, run: Mock, command: Mock) -> None:
        run.return_value = subprocess.CompletedProcess([], 0, json.dumps(trace()).encode(), b"")
        with self.assertRaisesRegex(MonitorError, "does not match"):
            capture(1, 2, True, 20)

    @patch("gnome_deck.live_monitor.collector_command")
    def test_bounds_checked_before_execution(self, command: Mock) -> None:
        for arguments in ((0, 2, False, 20), (31, 2, False, 20),
                          (1, 11, False, 20), (1, 2, 1, 20),
                          (3, 10, False, 20), (1, 2, False, 901)):
            with self.subTest(arguments=arguments), self.assertRaises(MonitorError):
                capture(*arguments)
        command.assert_not_called()


if __name__ == "__main__":
    unittest.main()
