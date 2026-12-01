from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gnome_deck.durable import DurableSimulator, parse_request, terminal_review
from gnome_deck.supervised import ACTIONS, PolicyError

STARTUP, BACKGROUND = ACTIONS


class DurableTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "simulation.sqlite3"
        self.store = DurableSimulator.initialize(self.path)

    def test_strict_proposal_only(self) -> None:
        self.assertEqual(parse_request(json.dumps({"action": STARTUP, "desired": False}).encode()), (STARTUP, False))
        for raw in (
            b'{"action":"demo.startup_enabled","desired":false,"approved":true}',
            b'{"action":"demo.startup_enabled","desired":false,"desired":true}',
            b'{"action":"demo.startup_enabled","desired":0}',
            b'{"action":"shell.execute","desired":true}',
            b'{"action":"demo.startup_enabled","desired":"APPLY"}',
            b'[]', b'NaN', b'\xff', b'x' * 4097,
        ):
            with self.subTest(raw=raw[:80]), self.assertRaises(PolicyError):
                parse_request(raw)

    def test_no_decision_no_write(self) -> None:
        for response in (False, None, "APPLY", 1):
            result = self.store.review_and_apply(STARTUP, False, lambda _: response)
            self.assertEqual(result.status, "declined")
        self.assertEqual(self.store.snapshot(), (0, dict.fromkeys(ACTIONS, True)))
        self.assertEqual(self.store.journal(), [])

    def test_approval_and_state_survive_reopen(self) -> None:
        result = self.store.review_and_apply(STARTUP, False, lambda plan: plan.before and not plan.after)
        reopened = DurableSimulator(self.path)
        self.assertEqual(result.status, "applied")
        self.assertEqual(reopened.snapshot(), (1, {STARTUP: False, BACKGROUND: True}))
        self.assertEqual(reopened.journal(), [(result.plan_digest, "applied")])
        self.assertEqual(reopened.recover_interrupted(), [])

    def test_undo_requires_fresh_review(self) -> None:
        self.store.review_and_apply(STARTUP, False, lambda _: True)
        reopened = DurableSimulator(self.path)
        self.assertEqual(reopened.review_and_apply(STARTUP, True, lambda _: False).status, "declined")
        self.assertFalse(reopened.snapshot()[1][STARTUP])
        reopened.review_and_apply(STARTUP, True, lambda _: True)
        self.assertEqual(reopened.snapshot(), (2, dict.fromkeys(ACTIONS, True)))

    def test_expired_review(self) -> None:
        with patch("gnome_deck.durable.time.monotonic_ns", side_effect=[0, 1_000_000_000]):
            with self.assertRaisesRegex(PolicyError, "expired"):
                self.store.review_and_apply(STARTUP, False, lambda _: True, 1)
        self.assertEqual(self.store.snapshot()[0], 0)
        self.assertEqual(self.store.journal(), [])

    def test_concurrent_state_change_invalidates_review(self) -> None:
        def review(_: object) -> bool:
            DurableSimulator(self.path).review_and_apply(BACKGROUND, False, lambda _: True)
            return True

        with self.assertRaisesRegex(PolicyError, "state changed"):
            self.store.review_and_apply(STARTUP, False, review)
        self.assertEqual(self.store.snapshot(), (1, {STARTUP: True, BACKGROUND: False}))

    def test_interruption_after_preparation_requires_recovery(self) -> None:
        with patch.object(self.store, "_apply", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.store.review_and_apply(STARTUP, False, lambda _: True)
        reopened = DurableSimulator(self.path)
        digest, status = reopened.journal()[0]
        self.assertEqual(status, "prepared")
        with self.assertRaisesRegex(PolicyError, "Unresolved"):
            reopened.review_and_apply(BACKGROUND, False, lambda _: True)
        self.assertEqual(reopened.recover_interrupted(), [(digest, "interrupted")])
        self.assertEqual(reopened.recover_interrupted(), [])
        self.assertEqual(reopened.snapshot(), (0, dict.fromkeys(ACTIONS, True)))
        reopened.review_and_apply(STARTUP, False, lambda _: True)
        self.assertEqual(reopened.snapshot()[0], 1)

    def test_abrupt_process_exit_rolls_back_uncommitted_state(self) -> None:
        plan = self.store._propose(STARTUP, False, 60)
        self.store._prepare(plan)
        # Exit while a synthetic SQLite transaction is open, without cleanup.
        script = """
import os, sys
from pathlib import Path
from gnome_deck.durable import DurableSimulator
store = DurableSimulator(Path(sys.argv[1]))
with store._transaction() as db:
    db.execute("UPDATE preferences SET value=0")
    db.execute("UPDATE meta SET revision=revision+1")
    os._exit(17)
"""
        result = subprocess.run([sys.executable, "-c", script, str(self.path)],
                                capture_output=True, timeout=15, check=False)
        self.assertEqual(result.returncode, 17, result.stderr.decode(errors="replace"))
        reopened = DurableSimulator(self.path)
        self.assertEqual(reopened.snapshot(), (0, dict.fromkeys(ACTIONS, True)))
        self.assertEqual(reopened.recover_interrupted(), [(plan.digest, "interrupted")])
        with self.assertRaises(PolicyError):
            reopened._apply(plan)

    def test_ambiguous_recovery_never_overwrites_state(self) -> None:
        plan = self.store._propose(STARTUP, False, 60)
        self.store._prepare(plan)
        with self.store._transaction() as db:
            db.execute("UPDATE preferences SET value=0 WHERE action=?", (BACKGROUND,))
            db.execute("UPDATE meta SET revision=revision+1")
        reopened = DurableSimulator(self.path)
        self.assertEqual(reopened.recover_interrupted(), [(plan.digest, "recovery_required")])
        self.assertEqual(reopened.snapshot(), (1, {STARTUP: True, BACKGROUND: False}))
        with self.assertRaisesRegex(PolicyError, "Unresolved"):
            reopened.review_and_apply(STARTUP, False, lambda _: True)

    def test_replay_rejected_after_commit(self) -> None:
        plan = self.store._propose(STARTUP, False, 60)
        self.store._prepare(plan)
        self.store._apply(plan)
        with self.assertRaises(PolicyError):
            DurableSimulator(self.path)._apply(plan)
        self.assertEqual(self.store.snapshot()[0], 1)

    def test_existing_missing_and_wrong_schema_fail_closed(self) -> None:
        with self.assertRaises(FileExistsError):
            DurableSimulator.initialize(self.path)
        missing = self.path.with_name("missing.sqlite3")
        with self.assertRaises(PolicyError):
            DurableSimulator(missing).snapshot()
        self.assertFalse(missing.exists())
        with sqlite3.connect(self.path) as db:
            db.execute("PRAGMA user_version=2")
        db.close()
        with self.assertRaisesRegex(PolicyError, "schema"):
            self.store.snapshot()

    def test_terminal_approval_rejects_noninteractive_input(self) -> None:
        plan = self.store._propose(STARTUP, False, 60)
        with patch("gnome_deck.durable.sys.stdin.isatty", return_value=False):
            with self.assertRaisesRegex(PolicyError, "terminal"):
                terminal_review(plan)
        self.assertEqual(self.store.snapshot()[0], 0)


    def test_terminal_confirmation_is_explicit(self) -> None:
        plan = self.store._propose(STARTUP, False, 60)
        with patch("gnome_deck.durable.sys.stdin.isatty", return_value=True), \
             patch("gnome_deck.durable.sys.stdout.isatty", return_value=True), \
             patch("builtins.print"):
            for answer, expected in (("APPLY", True), ("apply", False), ("", False)):
                with patch("builtins.input", return_value=answer):
                    self.assertIs(terminal_review(plan), expected)
        self.assertEqual(self.store.snapshot()[0], 0)

    def test_expired_after_prepare_cannot_be_replayed(self) -> None:
        with patch("gnome_deck.durable.time.monotonic_ns", return_value=0):
            plan = self.store._propose(STARTUP, False, 1)
            self.store._prepare(plan)
        with patch("gnome_deck.durable.time.monotonic_ns", return_value=1_000_000_000):
            with self.assertRaisesRegex(PolicyError, "expired"):
                self.store._apply(plan)
        self.assertEqual(self.store.recover_interrupted(), [(plan.digest, "interrupted")])
        self.assertEqual(self.store.snapshot()[0], 0)

    def test_noncanonical_journal_mode_rejected(self) -> None:
        db = sqlite3.connect(self.path)
        try:
            self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
        finally:
            db.close()
        with self.assertRaisesRegex(PolicyError, "journal mode"):
            self.store.snapshot()


if __name__ == "__main__":
    unittest.main()
