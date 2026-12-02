"""Regression coverage for the operator-mediated assistant bridge."""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

from gnome_deck import assistant_bridge as bridge


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


class BridgeTests(unittest.TestCase):
    def test_description_is_not_permission(self) -> None:
        result = bridge.describe()
        self.assertEqual(result["request"], bridge.request_template())
        self.assertEqual(result["authorization"], "none")
        self.assertIs(result["execution_permitted"], False)

    def test_only_exact_request(self) -> None:
        valid = bridge.request_template()
        bridge.validate_request(json.dumps(valid))
        for value in (
            {**valid, "schema_version": True},
            {**valid, "route": "#OPTIMIZE"},
            {**valid, "operation": "shell"},
            {**valid, "approval": True},
            {**valid, "path": "private.txt"},
            [],
        ):
            with self.subTest(value=value), self.assertRaises(bridge.BridgeError):
                bridge.validate_request(json.dumps(value))
        for raw in ('{"schema_version":1,"schema_version":1}', "x" * 513):
            with self.assertRaises(bridge.BridgeError):
                bridge.validate_request(raw)

    def test_route_effect_must_be_canonical(self) -> None:
        with patch.object(bridge.Library, "route", return_value={
            "mode": "route", "command": "#SETUP", "domain": "system",
            "effect_ceiling": "manual_advice", "authorization": "none",
        }), self.assertRaises(bridge.BridgeError):
            bridge.describe()

    def test_noninteractive_denied_before_collection(self) -> None:
        with patch.object(sys, "stdin", io.StringIO()), patch.object(
            bridge, "_read_pointer_speed"
        ) as reader, self.assertRaises(bridge.BridgeError):
            bridge.collect()
        reader.assert_not_called()

    def test_consent_exact_and_single_read(self) -> None:
        raw = json.dumps(bridge.request_template()) + "\n"
        for reply, accepted in (("NO\n", False), ("READ!\n", False), ("READ\n", True)):
            with self.subTest(reply=reply), patch.object(sys, "platform", "win32"), patch.object(
                sys, "stdin", Terminal(raw + reply)
            ), patch.object(sys, "stdout", Terminal()), patch.object(
                sys, "stderr", Terminal()
            ), patch.object(bridge, "_read_pointer_speed", return_value=7) as reader:
                if accepted:
                    result = bridge.collect()
                    self.assertEqual(result["observed"], 7)
                    self.assertEqual(result["authorization"], "none")
                    reader.assert_called_once_with()
                else:
                    with self.assertRaises(bridge.BridgeError):
                        bridge.collect()
                    reader.assert_not_called()

    def test_invalid_request_never_reads(self) -> None:
        with patch.object(sys, "platform", "win32"), patch.object(
            sys, "stdin", Terminal('{"operation":"shell"}\nREAD\n')
        ), patch.object(sys, "stdout", Terminal()), patch.object(
            sys, "stderr", Terminal()
        ), patch.object(bridge, "_read_pointer_speed") as reader:
            with self.assertRaises(bridge.BridgeError):
                bridge.collect()
            reader.assert_not_called()

    def test_fixed_subprocess_and_minimal_result(self) -> None:
        payload = {"schema_version": 1, "setting": bridge.OPERATION, "observed": 9}
        with patch.object(sys, "platform", "win32"), patch.object(
            subprocess, "run", return_value=subprocess.CompletedProcess(
                [], 0, json.dumps(payload).encode(), b"private stderr"
            )
        ) as run:
            self.assertEqual(bridge._read_pointer_speed(), 9)
            args, kwargs = run.call_args
            self.assertEqual(args[0][0:2], [sys.executable, "-I"])
            self.assertTrue(args[0][2].endswith("windows_settings.py"))
            self.assertEqual(args[0][3:], ["read"])
            self.assertEqual(kwargs, {
                "capture_output": True, "timeout": 5, "check": False,
            })

    def test_native_failures_closed(self) -> None:
        payload = {"schema_version": 1, "setting": bridge.OPERATION, "observed": 9}
        variants = [
            (1, json.dumps(payload).encode()),
            (0, b"x" * 1025),
            (0, b"not JSON"),
            (0, json.dumps({**payload, "observed": True}).encode()),
            (0, json.dumps({**payload, "observed": 21}).encode()),
            (0, json.dumps({**payload, "private": "do not disclose"}).encode()),
        ]
        for status, raw in variants:
            with self.subTest(status=status, raw=raw), patch.object(
                sys, "platform", "win32"
            ), patch.object(subprocess, "run", return_value=subprocess.CompletedProcess(
                [], status, raw, b"private stderr"
            )), self.assertRaises(bridge.BridgeError):
                bridge._read_pointer_speed()
        with patch.object(sys, "platform", "win32"), patch.object(
            subprocess, "run", side_effect=subprocess.TimeoutExpired("fixed", 5)
        ), self.assertRaises(bridge.BridgeError):
            bridge._read_pointer_speed()

    def test_nonwindows_never_starts_subprocess(self) -> None:
        with patch.object(sys, "platform", "linux"), patch.object(
            subprocess, "run"
        ) as run, self.assertRaises(bridge.BridgeError):
            bridge._read_pointer_speed()
        run.assert_not_called()

    def test_diagnostic_requests_have_fixed_routes(self) -> None:
        for operation in (bridge.INVENTORY, bridge.MONITOR):
            request = bridge.request_template(operation)
            self.assertEqual(request["route"], "#DIAG")
            self.assertEqual(bridge.validate_request(json.dumps(request)), operation)
            self.assertEqual(bridge.describe(operation)["timeout_seconds"], 60)
            for extra in ({"route": "#SETUP"}, {"samples": 30}, {"gpu": True}):
                with self.assertRaises(bridge.BridgeError):
                    bridge.validate_request(json.dumps({**request, **extra}))

    def test_diagnostic_consent_is_per_operation(self) -> None:
        for operation in (bridge.INVENTORY, bridge.MONITOR):
            for reply in ("NO", "READ"):
                raw = json.dumps(bridge.request_template(operation)) + "\n" + reply + "\n"
                with patch.object(sys, "platform", "win32"), patch.object(
                    sys, "stdin", Terminal(raw)
                ), patch.object(sys, "stdout", Terminal()), patch.object(
                    sys, "stderr", Terminal()
                ), patch.object(bridge, "_diagnostic_summary", return_value={"schema_version": 1}) as reader:
                    if reply == "READ":
                        result = bridge.collect()
                        self.assertEqual(result["operation"], operation)
                        self.assertEqual(result["state"], "summarized")
                        self.assertEqual(result["authorization"], "none")
                        reader.assert_called_once_with(operation)
                    else:
                        with self.assertRaises(bridge.BridgeError):
                            bridge.collect()
                        reader.assert_not_called()

    def test_inventory_summary_does_not_expose_input_strings(self) -> None:
        snapshot = {
            "schema_version": 1, "collected_at_utc": "2026-01-01T00:00:00Z",
            **{name: {"status": "ok", "items": []} for name in bridge.inventory.SECTIONS},
        }
        snapshot["system"]["items"] = [{
            "Manufacturer": "private name", "Model": "private model", "TotalPhysicalMemory": 123,
        }]
        with patch.object(sys, "platform", "win32"), patch.dict(
            os.environ, {"SystemRoot": str(bridge.ROOT)}
        ), patch.object(subprocess, "run", return_value=subprocess.CompletedProcess(
            [], 0, json.dumps(snapshot).encode(), b"private stderr"
        )) as run:
            result = bridge._diagnostic_summary(bridge.INVENTORY)
            self.assertEqual(result["memory_bytes"], 123)
            self.assertNotIn("private", json.dumps(result))
            args, kwargs = run.call_args
            self.assertTrue(args[0][0].endswith("powershell.exe"))
            self.assertIn("-NoProfile", args[0])
            self.assertNotIn("-ExecutionPolicy", args[0])
            self.assertIn("inventory.ps1", args[0][-1])
            self.assertEqual(kwargs["timeout"], 60)
            self.assertEqual(kwargs["cwd"], bridge.ROOT)
            self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)

    def test_monitor_requires_exact_preset(self) -> None:
        trace = {
            "schema_version": 1, "requested_samples": 3,
            "interval_seconds": 1, "gpu_requested": False,
            "samples": [
                {"elapsed_ms": i * 1000, "cpu_percent": i,
                 "memory_available_bytes": None, "disk_bytes_per_second": 0,
                 "gpu_max_instance_percent": None}
                for i in range(3)
            ],
        }
        with patch.object(sys, "platform", "win32"), patch.dict(
            os.environ, {"SystemRoot": str(bridge.ROOT)}
        ), patch.object(subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, json.dumps(trace).encode(), b"")
            summary = bridge._diagnostic_summary(bridge.MONITOR)
            self.assertEqual(summary["sample_count"], 3)
            self.assertEqual(summary["metrics"]["cpu_percent"]["mean"], 1)
            self.assertEqual(summary["metrics"]["memory_available_bytes"]["state"], "unavailable")
            self.assertEqual(summary["metrics"]["gpu_max_instance_percent"]["state"], "not_requested")
            self.assertIn("-SampleCount 3 -IntervalSeconds 1", run.call_args.args[0][-1])
            for bad in ({**trace, "gpu_requested": True}, {**trace, "interval_seconds": 2}):
                run.return_value = subprocess.CompletedProcess([], 0, json.dumps(bad).encode(), b"")
                with self.assertRaises(bridge.BridgeError):
                    bridge._diagnostic_summary(bridge.MONITOR)
            run.return_value = subprocess.CompletedProcess([], 0, b"private invalid data", b"")
            with self.assertRaises(bridge.BridgeError):
                bridge._diagnostic_summary(bridge.MONITOR)
            run.side_effect = subprocess.TimeoutExpired("fixed", 60)
            with self.assertRaises(bridge.BridgeError):
                bridge._diagnostic_summary(bridge.MONITOR)

    def test_portable_requests_and_platform_mismatch(self) -> None:
        for operation, platform in (
            (bridge.LINUX_INVENTORY, "linux"),
            (bridge.LINUX_MONITOR, "linux"),
            (bridge.MACOS_INVENTORY, "macos"),
            (bridge.MACOS_MONITOR, "macos"),
        ):
            request = bridge.request_template(operation)
            self.assertEqual(request["route"], "#DIAG")
            self.assertEqual(bridge.validate_request(json.dumps(request)), operation)
            self.assertEqual(bridge.describe(operation)["platform"], platform)
            with self.assertRaises(bridge.BridgeError):
                bridge.validate_request(json.dumps({**request, "battery": True}))
            with patch.object(sys, "platform", "win32"), patch.object(
                subprocess, "run"
            ) as run, self.assertRaises(bridge.BridgeError):
                bridge._portable_summary(operation)
            run.assert_not_called()

    def test_portable_consent_and_wrong_platform(self) -> None:
        for operation, platform in (
            (bridge.LINUX_INVENTORY, "linux"),
            (bridge.LINUX_MONITOR, "linux"),
            (bridge.MACOS_INVENTORY, "darwin"),
            (bridge.MACOS_MONITOR, "darwin"),
        ):
            for actual, reply in ((platform, "READ"), (platform, "NO"), ("win32", "READ")):
                raw = json.dumps(bridge.request_template(operation)) + "\n" + reply + "\n"
                with patch.object(sys, "platform", actual), patch.object(
                    sys, "stdin", Terminal(raw)
                ), patch.object(sys, "stdout", Terminal()), patch.object(
                    sys, "stderr", Terminal()
                ), patch.object(bridge, "_portable_summary", return_value={"schema_version": 1}) as reader:
                    if actual == platform and reply == "READ":
                        result = bridge.collect()
                        self.assertEqual(result["operation"], operation)
                        self.assertEqual(result["state"], "summarized")
                        self.assertEqual(result["authorization"], "none")
                        reader.assert_called_once_with(operation)
                    else:
                        with self.assertRaises(bridge.BridgeError):
                            bridge.collect()
                        reader.assert_not_called()

    def test_portable_fixed_invocation_and_rejected_results(self) -> None:
        summary = {
            "schema_version": 1, "platform": "linux", "scope": "calling_environment",
            "authorization": "none", "sample_count": 3, "requested_interval_seconds": 1,
            "thermal_zone": None, "battery_index": None,
        }
        with patch.object(sys, "platform", "linux"), patch.object(subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, json.dumps(summary).encode(), b"")
            self.assertEqual(bridge._portable_summary(bridge.LINUX_MONITOR), summary)
            args, kwargs = run.call_args
            self.assertEqual(args[0][:3], [sys.executable, "-I", "-c"])
            self.assertEqual(args[0][4:], [
                str(bridge.ROOT), "gnome_deck.linux_monitor", "--samples", "3", "--interval", "1",
            ])
            self.assertEqual(kwargs["timeout"], 15)
            self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
            for extra in (
                {"sample_count": 4}, {"thermal_zone": 0}, {"battery_index": 0},
                {"platform": "macos"}, {"authorization": "approved"},
            ):
                run.return_value = subprocess.CompletedProcess(
                    [], 0, json.dumps({**summary, **extra}).encode(), b""
                )
                with self.assertRaises(bridge.BridgeError):
                    bridge._portable_summary(bridge.LINUX_MONITOR)
            run.side_effect = subprocess.TimeoutExpired("fixed", 15)
            with self.assertRaises(bridge.BridgeError):
                bridge._portable_summary(bridge.LINUX_MONITOR)

    def test_macos_monitor_preset_and_no_battery(self) -> None:
        summary = {
            "schema_version": 1, "platform": "macos", "scope": "calling_environment",
            "authorization": "none", "sample_count": 3, "requested_interval_seconds": 1,
            "battery_requested": False, "power_source_counts": None,
        }
        with patch.object(sys, "platform", "darwin"), patch.object(subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, json.dumps(summary).encode(), b"")
            self.assertEqual(bridge._portable_summary(bridge.MACOS_MONITOR), summary)
            args, kwargs = run.call_args
            self.assertEqual(args[0][4:], [
                str(bridge.ROOT), "gnome_deck.macos_monitor", "--samples", "3", "--interval", "1",
            ])
            self.assertEqual(kwargs["timeout"], 25)
            for extra in (
                {"sample_count": 4}, {"requested_interval_seconds": 2},
                {"sample_count": 3.0}, {"battery_requested": True},
                {"power_source_counts": {"ac": 3}}, {"platform": "linux"},
            ):
                run.return_value = subprocess.CompletedProcess(
                    [], 0, json.dumps({**summary, **extra}).encode(), b""
                )
                with self.assertRaises(bridge.BridgeError):
                    bridge._portable_summary(bridge.MACOS_MONITOR)
            missing = {key: value for key, value in summary.items() if key != "power_source_counts"}
            run.return_value = subprocess.CompletedProcess([], 0, json.dumps(missing).encode(), b"")
            with self.assertRaises(bridge.BridgeError):
                bridge._portable_summary(bridge.MACOS_MONITOR)

    @unittest.skipUnless(sys.platform == "linux", "Native Linux only")
    def test_native_linux_bridge(self) -> None:
        snapshot = bridge._portable_summary(bridge.LINUX_INVENTORY)
        self.assertGreater(snapshot["memory_total_bytes"], 0)
        self.assertIn(snapshot["distribution"], ("steamos", "other_linux", "unknown"))
        summary = bridge._portable_summary(bridge.LINUX_MONITOR)
        self.assertEqual(summary["sample_count"], 3)
        self.assertGreaterEqual(summary["elapsed_ms"], 3000)
        self.assertGreaterEqual(summary["metrics"]["cpu_active_percent"]["observed_samples"], 1)
        self.assertEqual(summary["metrics"]["battery_percent"]["state"], "not_requested")

    @unittest.skipUnless(sys.platform == "darwin", "Native macOS only")
    def test_native_macos_bridge(self) -> None:
        snapshot = bridge._portable_summary(bridge.MACOS_INVENTORY)
        self.assertIn(snapshot["architecture"], ("intel", "apple_silicon"))
        self.assertGreater(snapshot["memory_total_bytes"], 0)
        self.assertIs(snapshot["battery_requested"], False)
        self.assertIsNone(snapshot["battery_percent"])
        summary = bridge._portable_summary(bridge.MACOS_MONITOR)
        self.assertEqual(summary["sample_count"], 3)
        self.assertGreaterEqual(summary["elapsed_ms"], 3000)
        self.assertGreaterEqual(summary["metrics"]["cpu_active_percent"]["observed_samples"], 1)
        self.assertGreaterEqual(summary["metrics"]["memory_free_pages_bytes"]["observed_samples"], 1)
        self.assertEqual(summary["metrics"]["battery_percent"]["state"], "not_requested")
        self.assertIsNone(summary["power_source_counts"])

    @unittest.skipUnless(sys.platform == "win32", "Native Windows only")
    def test_native_diagnostic_bridge_in_controlled_ci_session(self) -> None:
        summary = bridge._diagnostic_summary(bridge.INVENTORY)
        self.assertEqual(summary["sections"]["os"]["state"], "observed")
        self.assertEqual(summary["sections"]["cpu"]["state"], "observed")
        summary = bridge._diagnostic_summary(bridge.MONITOR)
        self.assertEqual(summary["sample_count"], 3)
        self.assertGreaterEqual(summary["sample_span_ms"], 2000)
        self.assertGreaterEqual(summary["metrics"]["cpu_percent"]["observed_samples"], 1)

    @unittest.skipUnless(sys.platform == "win32", "Native Windows only")
    def test_native_adapter_in_controlled_ci_session(self) -> None:
        # This is a developer-run native smoke test, not agent consent.
        self.assertTrue(1 <= bridge._read_pointer_speed() <= 20)


if __name__ == "__main__":
    unittest.main()
