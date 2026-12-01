from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from gnome_deck import linux_diagnostics as diag


MEMINFO = """MemTotal:       16384 kB
MemAvailable:     8192 kB
SwapTotal:           0 kB
SwapFree:            0 kB
Other:        private
"""


class LinuxDiagnosticsTests(unittest.TestCase):
    def test_memory_units_and_observed_zero(self) -> None:
        self.assertEqual(diag.parse_memory(MEMINFO), {
            "memory_total_bytes": 16384 * 1024,
            "memory_available_bytes": 8192 * 1024,
            "swap_total_bytes": 0,
            "swap_free_bytes": 0,
        })

    def test_missing_and_malformed_memory(self) -> None:
        for value in ("-1 kB", "1 MB", "NaN kB", "1.5 kB", "1 kB extra",
                      "9999999999999999 kB", "", "０ kB"):
            with self.subTest(value=value):
                result = diag.parse_memory("MemTotal: 10 kB\nMemAvailable:" + value)
                self.assertEqual(result["memory_total_bytes"], 10240)
                self.assertIsNone(result["memory_available_bytes"])
                self.assertIsNone(result["swap_total_bytes"])

    def test_duplicate_selected_fields_are_unknown(self) -> None:
        result = diag.parse_memory(MEMINFO + "MemAvailable: 8192 kB\nMemAvailable: 8192 kB\n")
        self.assertIsNone(result["memory_available_bytes"])
        self.assertEqual(result["swap_free_bytes"], 0)

    def test_invalid_capacity_relationships(self) -> None:
        result = diag.parse_memory("MemTotal: 1 kB\nMemAvailable: 2 kB\nSwapTotal: 0 kB\nSwapFree: 1 kB")
        self.assertIsNone(result["memory_available_bytes"])
        self.assertIsNone(result["swap_free_bytes"])
        self.assertIsNone(diag.parse_memory("MemTotal: 0 kB")["memory_total_bytes"])

    def test_distribution_recognizes_only_fixed_classifications(self) -> None:
        for value in ("steamos", '"steamos"', "'steamos'"):
            self.assertEqual(diag.classify_distribution(f"NAME=private\nID={value}"), "steamos")
        self.assertEqual(diag.classify_distribution("ID=ubuntu\nVERSION_ID=24.04"), "other_linux")
        for value in ("", "ID=$(command)", "ID=steamos\nID=ubuntu", "ID=", "ID=" + "a" * 129):
            self.assertEqual(diag.classify_distribution(value), "unknown")

    def test_release_fallback_only_when_primary_missing(self) -> None:
        with patch.object(diag, "_read_text", side_effect=[FileNotFoundError(), "ID=steamos"]) as read:
            self.assertEqual(diag._distribution(), "steamos")
            self.assertEqual([call.args[0] for call in read.call_args_list],
                             [Path("/etc/os-release"), Path("/usr/lib/os-release")])
        with patch.object(diag, "_read_text", side_effect=PermissionError) as read:
            self.assertEqual(diag._distribution(), "unknown")
            read.assert_called_once_with(Path("/etc/os-release"))

    def test_bounded_file_read(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture"
            path.write_bytes(b"x" * (diag.MAX_BYTES + 1))
            with self.assertRaises(diag.DiagnosticError):
                diag._read_text(path)

    def test_unavailable_memory_is_not_zero(self) -> None:
        for error in (OSError, UnicodeError, diag.DiagnosticError):
            with patch.object(diag, "_read_text", side_effect=error):
                self.assertEqual(diag._memory(), dict.fromkeys(diag.MEMORY_FIELDS.values()))

    def test_collect_uses_only_fixed_reads_and_minimal_output(self) -> None:
        with patch.object(sys, "platform", "linux"), \
             patch.object(diag.os, "cpu_count", return_value=8), \
             patch.object(diag.os, "sched_getaffinity", create=True, return_value={0, 1}), \
             patch.object(diag, "_read_text", side_effect=[MEMINFO, "ID=steamos\nNAME=private"]) as read:
            result = diag.collect()
            self.assertEqual(result["logical_cpus_reported"], 8)
            self.assertEqual(result["logical_cpus_in_affinity"], 2)
            self.assertEqual(result["scope"], "calling_environment")
            self.assertEqual(result["distribution"], "steamos")
            self.assertEqual(result["authorization"], "none")
            self.assertNotIn("private", json.dumps(result))
            self.assertEqual([call.args[0] for call in read.call_args_list],
                             [Path("/proc/meminfo"), Path("/etc/os-release")])

    def test_unavailable_and_inconsistent_cpu_counts(self) -> None:
        for logical, affinity, expected in ((None, set(), None), (2, {0, 1, 2}, None),
                                             (True, {0}, 1), (8, {0, 1}, 2)):
            with patch.object(sys, "platform", "linux"), \
                 patch.object(diag.os, "cpu_count", return_value=logical), \
                 patch.object(diag.os, "sched_getaffinity", create=True, return_value=affinity), \
                 patch.object(diag, "_read_text", side_effect=OSError):
                result = diag.collect()
                self.assertEqual(result["logical_cpus_in_affinity"], expected)
                if logical is True or logical is None:
                    self.assertIsNone(result["logical_cpus_reported"])

    def test_non_linux_rejected_before_collection(self) -> None:
        with patch.object(sys, "platform", "win32"), patch.object(diag, "_read_text") as read:
            with self.assertRaises(diag.DiagnosticError):
                diag.collect()
            read.assert_not_called()

    def test_cli_no_paths_or_arbitrary_arguments(self) -> None:
        with patch.object(sys, "argv", ["linux_diagnostics", "/etc/passwd"]), \
             patch.object(diag, "collect") as collect, redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as exc:
                diag.main()
            self.assertEqual(exc.exception.code, 2)
            collect.assert_not_called()
        with patch.object(sys, "argv", ["linux_diagnostics"]), \
             patch.object(diag, "collect", return_value={"schema_version": 1}), \
             redirect_stdout(io.StringIO()) as out:
            self.assertEqual(diag.main(), 0)
            self.assertEqual(json.loads(out.getvalue()), {"schema_version": 1})


if __name__ == "__main__":
    unittest.main()
