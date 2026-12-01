from __future__ import annotations

import ctypes
import io
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest.mock import Mock, patch

from gnome_deck import macos_monitor as monitor
from gnome_deck.macos_diagnostics import DiagnosticError


def memory_fixture(page_size: int = 4096) -> bytes:
    return (
        f"Mach Virtual Memory Statistics: (page size of {page_size} bytes)\n"
        "Pages free:                   10.\n"
        "Pages wired down:             20.\n"
        "Pages occupied by compressor:  0.\n"
        "Private unselected field: confidential\n"
    ).encode()


class MacOSMonitorTests(unittest.TestCase):
    def test_native_cpu_abi_and_release(self) -> None:
        def native(host: int, flavor: int, ticks: object, count: object) -> int:
            self.assertEqual((host, flavor), (17, 3))
            self.assertEqual(ctypes.cast(count, ctypes.POINTER(ctypes.c_uint32))[0], 4)
            array = ctypes.cast(ticks, ctypes.POINTER(ctypes.c_uint32))
            for i, value in enumerate((2**32 - 1, 200, 300, 400)):
                array[i] = value
            return 0

        lib = SimpleNamespace(mach_host_self=Mock(return_value=17),
                              host_statistics=Mock(side_effect=native),
                              mach_port_deallocate=Mock(return_value=0))
        with patch.object(ctypes, "CDLL", return_value=lib), \
             patch.object(monitor, "_task_port", return_value=19):
            self.assertEqual(monitor._cpu_ticks(), (2**32 - 1, 200, 300, 400))
        lib.mach_port_deallocate.assert_called_once_with(19, 17)

    def test_cpu_failure_releases_host(self) -> None:
        for failure in ("status", "count", "release"):
            def native(host: int, flavor: int, ticks: object, count: object) -> int:
                if failure == "count":
                    ctypes.cast(count, ctypes.POINTER(ctypes.c_uint32))[0] = 3
                return 1 if failure == "status" else 0
            lib = SimpleNamespace(mach_host_self=Mock(return_value=17),
                                  host_statistics=Mock(side_effect=native),
                                  mach_port_deallocate=Mock(return_value=int(failure == "release")))
            with patch.object(ctypes, "CDLL", return_value=lib), \
                 patch.object(monitor, "_task_port", return_value=19):
                self.assertIsNone(monitor._cpu_ticks())
            lib.mach_port_deallocate.assert_called_once_with(19, 17)

    def test_cpu_missing_symbols_and_invalid_ports(self) -> None:
        with patch.object(ctypes, "CDLL", side_effect=OSError):
            self.assertIsNone(monitor._cpu_ticks())
        for port in (0, 2**32 - 1):
            lib = SimpleNamespace(mach_host_self=Mock(return_value=port),
                                  host_statistics=Mock(), mach_port_deallocate=Mock())
            with patch.object(ctypes, "CDLL", return_value=lib), \
                 patch.object(monitor, "_task_port", return_value=19):
                self.assertIsNone(monitor._cpu_ticks())
            lib.host_statistics.assert_not_called()
            lib.mach_port_deallocate.assert_not_called()

    def test_cpu_interval_calculation(self) -> None:
        self.assertEqual(monitor.cpu_active_percent((100, 200, 300, 400), (110, 220, 360, 410)), 40)
        self.assertEqual(monitor.cpu_active_percent((0, 0, 0, 0), (0, 0, 100, 0)), 0)
        self.assertEqual(monitor.cpu_active_percent((0, 0, 0, 0), (5, 5, 0, 1)), 100)

    def test_cpu_invalid_or_ambiguous_intervals(self) -> None:
        before = (10, 20, 30, 40)
        for after in (None, before, (9, 20, 31, 40), (10, 20, 30),
                      (True, 20, 30, 40), (2**32, 20, 30, 40)):
            self.assertIsNone(monitor.cpu_active_percent(before, after))
        self.assertIsNone(monitor.cpu_active_percent(None, before))
        self.assertIsNone(monitor.cpu_active_percent((2**32 - 1, 0, 0, 0), (0, 0, 100, 0)))

    def test_memory_page_sizes_and_privacy(self) -> None:
        for size in (4096, 16384):
            result = monitor.parse_memory(memory_fixture(size))
            self.assertEqual(result, {"memory_free_pages_bytes": 10 * size,
                                      "memory_wired_bytes": 20 * size,
                                      "memory_compressor_bytes": 0})
            self.assertNotIn("confidential", json.dumps(result))

    def test_memory_rejects_malformed_headers_and_repeated_snapshots(self) -> None:
        for raw in (b"", b"\xff", b"x" * (monitor.MAX_BYTES + 1), memory_fixture(8192),
                    b"bad\n" + memory_fixture(), memory_fixture() * 2):
            self.assertTrue(all(value is None for value in monitor.parse_memory(raw).values()))

    def test_memory_invalid_and_duplicate_fields(self) -> None:
        for raw in (memory_fixture().replace(b"10.", b"-1."),
                    memory_fixture().replace(b"10.", b"10.5"),
                    memory_fixture().replace(b"10.", b"99999999999999999999."),
                    memory_fixture() + b"Pages free: 10.\n"):
            result = monitor.parse_memory(raw)
            self.assertIsNone(result["memory_free_pages_bytes"])
            self.assertEqual(result["memory_wired_bytes"], 81920)
        result = monitor.parse_memory(memory_fixture().replace(b"Pages free:", b"Other:"))
        self.assertIsNone(result["memory_free_pages_bytes"])

    def test_fixed_memory_command_and_failures(self) -> None:
        with patch.object(subprocess, "run", return_value=SimpleNamespace(
                returncode=0, stdout=memory_fixture())) as run:
            self.assertEqual(monitor._memory()["memory_free_pages_bytes"], 40960)
            run.assert_called_once_with(
                ["/usr/bin/vm_stat"], stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, timeout=5, check=False,
                env={"LC_ALL": "C", "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"})
        for error in (OSError, subprocess.TimeoutExpired("vm_stat", 5)):
            with patch.object(subprocess, "run", side_effect=error):
                self.assertTrue(all(value is None for value in monitor._memory().values()))
        with patch.object(subprocess, "run", return_value=SimpleNamespace(
                returncode=1, stdout=memory_fixture())):
            self.assertTrue(all(value is None for value in monitor._memory().values()))

    def test_bounded_sampling_and_no_default_battery_read(self) -> None:
        with patch.object(sys, "platform", "darwin"), \
             patch.object(monitor.time, "sleep") as sleep, \
             patch.object(monitor.time, "monotonic_ns", side_effect=[0, 2_500_000_000]), \
             patch.object(monitor, "_cpu_ticks", side_effect=[(0, 0, 0, 0), (10, 0, 10, 0), None]), \
             patch.object(monitor, "_memory", side_effect=[
                 monitor.parse_memory(memory_fixture()), monitor.parse_memory(b"")]), \
             patch.object(monitor, "_battery") as battery:
            result = monitor.collect(2, 1)
        self.assertEqual(sleep.call_count, 2)
        battery.assert_not_called()
        self.assertEqual(result["elapsed_ms"], 2500)
        self.assertEqual(result["metrics"]["cpu_active_percent"]["mean"], 50)
        self.assertEqual(result["metrics"]["memory_free_pages_bytes"]["state"], "partial")
        self.assertEqual(result["metrics"]["battery_percent"]["state"], "not_requested")
        self.assertIsNone(result["power_source_counts"])
        self.assertEqual(result["authorization"], "none")

    def test_optional_battery_source_and_missing_intervals(self) -> None:
        with patch.object(sys, "platform", "darwin"), patch.object(monitor.time, "sleep"), \
             patch.object(monitor, "_cpu_ticks", side_effect=[None, (0, 0, 0, 0), (1, 0, 1, 0)]), \
             patch.object(monitor, "_memory", return_value=monitor.parse_memory(b"")), \
             patch.object(monitor, "_battery", side_effect=[
                 {"power_source": "ac", "battery_percent": 0},
                 {"power_source": None, "battery_percent": None}]) as battery:
            result = monitor.collect(2, 1, include_battery=True)
        self.assertEqual(battery.call_count, 2)
        self.assertEqual(result["power_source_counts"], {"ac": 1, "battery": 0, "unknown": 1})
        self.assertEqual(result["metrics"]["battery_percent"]["min"], 0)
        self.assertEqual(result["metrics"]["battery_percent"]["state"], "partial")
        self.assertEqual(result["metrics"]["cpu_active_percent"]["observed_samples"], 1)

    def test_invalid_scope_or_bounds_before_native_reads(self) -> None:
        with patch.object(monitor, "_cpu_ticks") as read:
            with patch.object(sys, "platform", "linux"), self.assertRaises(DiagnosticError):
                monitor.collect()
            with patch.object(sys, "platform", "darwin"):
                for args, kwargs in (((0, 1), {}), ((31, 1), {}), ((True, 1), {}),
                                     ((1, 11), {}), ((1, 1), {"include_battery": 1})):
                    with self.assertRaises(DiagnosticError):
                        monitor.collect(*args, **kwargs)
            read.assert_not_called()

    def test_cli_and_interruption(self) -> None:
        with patch.object(sys, "argv", ["macos_monitor", "--samples", "1", "--interval", "1", "--battery"]), \
             patch.object(monitor, "collect", return_value={"schema_version": 1}) as collect, \
             redirect_stdout(io.StringIO()) as out:
            self.assertEqual(monitor.main(), 0)
            self.assertEqual(json.loads(out.getvalue()), {"schema_version": 1})
            collect.assert_called_once_with(1, 1, include_battery=True)
        with patch.object(sys, "argv", ["macos_monitor"]), \
             patch.object(monitor, "collect", side_effect=KeyboardInterrupt), \
             redirect_stderr(io.StringIO()):
            self.assertEqual(monitor.main(), 2)


if __name__ == "__main__":
    unittest.main()
