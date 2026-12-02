"""Regression coverage for the operator-mediated assistant bridge."""
from __future__ import annotations

import io
import json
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

    @unittest.skipUnless(sys.platform == "win32", "Native Windows only")
    def test_native_adapter_in_controlled_ci_session(self) -> None:
        # This is a developer-run native smoke test, not agent consent.
        self.assertTrue(1 <= bridge._read_pointer_speed() <= 20)


if __name__ == "__main__":
    unittest.main()
