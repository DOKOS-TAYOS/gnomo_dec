from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from gnome_deck.remote_read import (
    ACCESS_PROFILES, MAX_OUTPUT, REMOTE_COMMAND, RemoteReadError, _run_bounded, build_argv, main,
    parse_snapshot, validate_target,
)

SAMPLE = b"schema=1\ncpu_online=4\nmem_total_kib=8192\nmem_available_kib=4096\nuptime_seconds=120\nboot_epoch=1700000000\nreboot_hint=not_observed\n"


class RemoteReadTests(unittest.TestCase):
    def test_fixed_command_and_strict_transport(self) -> None:
        args = build_argv(str(Path(sys.executable).resolve()), "vm.example.org", "operator", 2222)
        self.assertEqual(args[-3:], ["--", "vm.example.org", REMOTE_COMMAND])
        for option in ("StrictHostKeyChecking=yes", "BatchMode=yes", "ClearAllForwardings=yes",
                       "ForwardAgent=no", "UpdateHostKeys=no", "ProxyCommand=none"):
            self.assertIn(option, args)
        self.assertEqual(args[1:5], ["-F", "none", "-n", "-T"])
        validate_target("2001:db8::1", "operator", 22)

    def test_invalid_target(self) -> None:
        for host in ("-oProxyCommand=bad", "x;id", "x\n", "user@host", "host/path", "a..b", "999.1.1.1"):
            with self.subTest(host=host), self.assertRaises(RemoteReadError):
                validate_target(host, "operator", 22)
        for user in ("-o", "a b", "a@host", "a;id"):
            with self.subTest(user=user), self.assertRaises(RemoteReadError):
                validate_target("vm.example.org", user, 22)
        for port in (0, 65536, True):
            with self.subTest(port=port), self.assertRaises(RemoteReadError):
                validate_target("vm.example.org", "operator", port)

    def test_parse_minimal_and_missing(self) -> None:
        result = parse_snapshot(SAMPLE)
        self.assertEqual(result["memory_total_bytes"], 8192 * 1024)
        self.assertEqual(result["memory_available_bytes"], 4096 * 1024)
        self.assertEqual(result["authorization"], "none")
        self.assertNotIn("host", result)
        result = parse_snapshot(SAMPLE.replace(b"mem_available_kib=4096\n", b""))
        self.assertIsNone(result["memory_available_bytes"])

    def test_malformed_output(self) -> None:
        for raw in (SAMPLE + b"host=private\n", SAMPLE + b"cpu_online=3\n", SAMPLE[:-5],
                    SAMPLE.replace(b"8192", b"1"), SAMPLE.replace(b"120", b"-1"),
                    SAMPLE.replace(b"schema=1", b"schema=2"), b"\xff", b"x" * (MAX_OUTPUT + 1)):
            with self.subTest(raw=raw[:20]), self.assertRaises(RemoteReadError):
                parse_snapshot(raw)

    def test_bounded_subprocess(self) -> None:
        self.assertEqual(_run_bounded([sys.executable, "-c", "print('ok')"]),
                         b"ok" + os.linesep.encode())
        for code in ("import sys; sys.exit(1)", "print('x' * 8192)", "import time; time.sleep(5)"):
            with self.subTest(code=code), self.assertRaises(RemoteReadError):
                _run_bounded([sys.executable, "-c", code], timeout=0.5)

    def test_plan_and_noninteractive_read_do_not_connect(self) -> None:
        args = ["--host", "vm.example.org", "--user", "operator"]
        with patch("gnome_deck.remote_read._run_bounded") as run, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(args), 0)
            self.assertEqual(json.loads(out.getvalue())["mode"], "plan_only")
            run.assert_not_called()
        with patch("gnome_deck.remote_read._run_bounded") as run, patch("sys.stdin", io.StringIO("READ\n")), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main([*args, "--profile", "ssh", "--read"]), 2)
            run.assert_not_called()


    def _invoke(self, profile: str | None, confirmations: str, *, fail: bool = False) -> tuple[int, int, str, str]:
        args = ["--host", "vm.example.org", "--user", "operator", "--read"]
        if profile is not None:
            args.extend(("--profile", profile))
        stdin = io.StringIO(confirmations)
        stderr = io.StringIO()
        stdout = io.StringIO()
        with patch.object(stdin, "isatty", return_value=True), patch.object(stderr, "isatty", return_value=True), \
                patch("sys.stdin", stdin), contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(stdout), \
                patch("gnome_deck.remote_read.shutil.which", return_value=sys.executable), \
                patch("gnome_deck.remote_read._run_bounded", return_value=SAMPLE) as run:
            if fail:
                run.side_effect = RemoteReadError("SSH failed")
            result = main(args)
            if run.called:
                self.assertEqual(run.call_args.args[0][-3:], ["--", "vm.example.org", REMOTE_COMMAND])
            return result, run.call_count, stdout.getvalue(), stderr.getvalue()

    def test_all_profiles_require_ordered_operator_steps(self) -> None:
        expected = {
            "ssh": (), "knock_ssh": ("knock",), "spa_ssh": ("spa",),
            "knock_spa_ssh": ("knock", "spa"), "vpn_ssh": ("vpn",),
            "vpn_knock_ssh": ("vpn", "knock"), "vpn_spa_ssh": ("vpn", "spa"),
            "vpn_knock_spa_ssh": ("vpn", "knock", "spa"),
        }
        self.assertEqual(ACCESS_PROFILES, expected)
        for profile, layers in expected.items():
            with self.subTest(profile=profile):
                inputs = ["READ", *(layer.upper() + " READY" for layer in layers)]
                result, calls, output, prompts = self._invoke(profile, "\n".join(inputs) + "\n")
                self.assertEqual((result, calls), (0, 1))
                self.assertEqual(json.loads(output), parse_snapshot(SAMPLE))
                positions = [prompts.index("Type " + token) for token in inputs]
                self.assertEqual(positions, sorted(positions))
                for i in range(len(inputs)):
                    declined = "\n".join([*inputs[:i], "NO", *inputs[i + 1:]]) + "\n"
                    self.assertEqual(self._invoke(profile, declined)[:2], (2, 0))

    def test_missing_profile_or_wrong_order_does_not_connect(self) -> None:
        self.assertEqual(self._invoke(None, "READ\n")[:2], (2, 0))
        for inputs in ("READ\nSPA READY\nKNOCK READY\n", "READ\nKNOCK READY\n", "READ\n"):
            self.assertEqual(self._invoke("knock_spa_ssh", inputs)[:2], (2, 0))

    def test_failure_does_not_fall_back(self) -> None:
        self.assertEqual(self._invoke("knock_spa_ssh", "READ\nKNOCK READY\nSPA READY\n", fail=True)[:2], (2, 1))

    def test_combined_plan_is_offline_and_explicit(self) -> None:
        args = ["--host", "vm.example.org", "--user", "operator", "--profile", "vpn_knock_spa_ssh"]
        with patch("gnome_deck.remote_read._run_bounded") as run, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(args), 0)
            plan = json.loads(out.getvalue())
            self.assertEqual(plan["access_profile"], "vpn_knock_spa_ssh")
            self.assertEqual(plan["operator_steps"], ["vpn", "knock", "spa"])
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
