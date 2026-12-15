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
    MAX_OUTPUT, REMOTE_COMMAND, RemoteReadError, _run_bounded, build_argv, main,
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
            self.assertEqual(main([*args, "--read"]), 2)
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
