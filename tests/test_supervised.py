from __future__ import annotations

import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from unittest.mock import patch

from gnome_deck.supervised import ACTIONS, PolicyError, Simulator

STARTUP, BACKGROUND = ACTIONS


class SupervisedTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sim = Simulator()

    def test_explicit_approval_and_single_use(self) -> None:
        plan = self.sim.propose(STARTUP, False)
        with self.assertRaises(PolicyError):
            self.sim.execute(plan.digest)
        self.assertEqual(self.sim.snapshot(), (0, {STARTUP: True, BACKGROUND: True}))
        self.sim.approve(plan.digest)
        self.assertEqual(self.sim.execute(plan.digest).status, "applied")
        self.assertEqual(self.sim.snapshot(), (1, {STARTUP: False, BACKGROUND: True}))
        with self.assertRaises(PolicyError):
            self.sim.execute(plan.digest)
        self.assertEqual([event for event, _ in self.sim.audit()], ["proposed", "approved", "applied"])

    def test_allowlist_and_exact_types(self) -> None:
        for action, value, ttl in (
            ("registry.delete", False, 60), (STARTUP, 0, 60),
            (STARTUP, "false", 60), (STARTUP, False, True),
            (STARTUP, False, 0), (STARTUP, False, 301),
            (STARTUP, True, 60), (None, False, 60),
        ):
            with self.subTest(action=action, value=value, ttl=ttl), self.assertRaises(PolicyError):
                self.sim.propose(action, value, ttl)
        self.assertEqual(self.sim.snapshot()[0], 0)

    def test_digest_binds_exact_plan_and_session(self) -> None:
        plan = self.sim.propose(STARTUP, False)
        altered = replace(plan, action=BACKGROUND)
        other = Simulator()
        other_plan = other.propose(STARTUP, False)
        for digest in (altered.digest, other_plan.digest, "a" * 64, "\u00e9" * 64):
            with self.assertRaises(PolicyError):
                self.sim.approve(digest)
        self.sim.approve(plan.digest)
        with self.assertRaises(PolicyError):
            self.sim.execute(altered.digest)
        self.assertEqual(self.sim.execute(plan.digest).status, "applied")

    def test_new_proposal_revokes_earlier_approval(self) -> None:
        old = self.sim.propose(STARTUP, False)
        self.sim.approve(old.digest)
        new = self.sim.propose(BACKGROUND, False)
        for digest in (old.digest, new.digest):
            with self.assertRaises(PolicyError):
                self.sim.execute(digest)
        self.sim.approve(new.digest)
        self.assertEqual(self.sim.execute(new.digest).status, "applied")

    def test_expiration_before_approval_and_after_approval(self) -> None:
        for approve_first in (False, True):
            with self.subTest(approve_first=approve_first):
                sim = Simulator()
                with patch("gnome_deck.supervised.time.monotonic_ns", return_value=0):
                    plan = sim.propose(STARTUP, False, 1)
                    if approve_first:
                        sim.approve(plan.digest)
                with patch("gnome_deck.supervised.time.monotonic_ns", return_value=1_000_000_000):
                    with self.assertRaisesRegex(PolicyError, "expired"):
                        (sim.execute if approve_first else sim.approve)(plan.digest)
                self.assertEqual(sim.snapshot()[0], 0)
                with self.assertRaises(PolicyError):
                    sim.approve(plan.digest)

    def test_cancel_and_duplicate_approval(self) -> None:
        plan = self.sim.propose(STARTUP, False)
        self.sim.approve(plan.digest)
        with self.assertRaises(PolicyError):
            self.sim.approve(plan.digest)
        self.sim.cancel(plan.digest)
        with self.assertRaises(PolicyError):
            self.sim.execute(plan.digest)

    def test_stale_revision_even_if_value_restored(self) -> None:
        plan = self.sim.propose(STARTUP, False)
        self.sim.approve(plan.digest)
        self.sim._write(BACKGROUND, False, 0)
        self.sim._write(BACKGROUND, True, 1)
        with self.assertRaisesRegex(PolicyError, "State changed"):
            self.sim.execute(plan.digest)
        self.assertEqual(self.sim.snapshot(), (2, {STARTUP: True, BACKGROUND: True}))
        with self.assertRaises(PolicyError):
            self.sim.execute(plan.digest)

    def test_failure_before_write(self) -> None:
        plan = self.sim.propose(STARTUP, False)
        self.sim.approve(plan.digest)
        with patch.object(self.sim, "_write", side_effect=RuntimeError):
            result = self.sim.execute(plan.digest)
        self.assertEqual(result.status, "failed_no_change")
        self.assertEqual(self.sim.snapshot()[0], 0)

    def test_failure_after_write_recovers(self) -> None:
        plan = self.sim.propose(STARTUP, False)
        self.sim.approve(plan.digest)
        write = self.sim._write

        def fail_after_write(action: str, value: bool, revision: int) -> None:
            write(action, value, revision)
            if revision == 0:
                raise RuntimeError

        with patch.object(self.sim, "_write", side_effect=fail_after_write):
            result = self.sim.execute(plan.digest)
        self.assertEqual(result.status, "rolled_back")
        self.assertEqual(self.sim.snapshot(), (2, {STARTUP: True, BACKGROUND: True}))

    def test_failed_recovery_blocks_session(self) -> None:
        plan = self.sim.propose(STARTUP, False)
        self.sim.approve(plan.digest)
        write = self.sim._write

        def fail_both(action: str, value: bool, revision: int) -> None:
            if revision == 0:
                write(action, value, revision)
            raise RuntimeError

        with patch.object(self.sim, "_write", side_effect=fail_both):
            self.assertEqual(self.sim.execute(plan.digest).status, "recovery_required")
        self.assertFalse(self.sim.snapshot()[1][STARTUP])
        with self.assertRaisesRegex(PolicyError, "Recovery required"):
            self.sim.propose(BACKGROUND, False)

    def test_unrelated_drift_is_not_overwritten(self) -> None:
        plan = self.sim.propose(STARTUP, False)
        self.sim.approve(plan.digest)
        write = self.sim._write

        def conflicting_write(action: str, value: bool, revision: int) -> None:
            write(action, value, revision)
            write(BACKGROUND, False, revision + 1)
            raise RuntimeError

        with patch.object(self.sim, "_write", side_effect=conflicting_write):
            self.assertEqual(self.sim.execute(plan.digest).status, "recovery_required")
        self.assertEqual(self.sim.snapshot(), (2, {STARTUP: False, BACKGROUND: False}))

    def test_undo_requires_new_approval(self) -> None:
        first = self.sim.propose(STARTUP, False)
        self.sim.approve(first.digest)
        self.sim.execute(first.digest)
        undo = self.sim.propose(STARTUP, first.before)
        with self.assertRaises(PolicyError):
            self.sim.execute(undo.digest)
        self.sim.approve(undo.digest)
        self.assertEqual(self.sim.execute(undo.digest).status, "applied")
        self.assertTrue(self.sim.snapshot()[1][STARTUP])

    def test_concurrent_execution_consumes_once(self) -> None:
        plan = self.sim.propose(STARTUP, False)
        self.sim.approve(plan.digest)

        def attempt() -> str:
            try:
                return self.sim.execute(plan.digest).status
            except PolicyError:
                return "rejected"

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: attempt(), range(2)))
        self.assertCountEqual(outcomes, ["applied", "rejected"])
        self.assertEqual(self.sim.snapshot()[0], 1)

    def test_snapshot_is_a_copy_and_audit_is_bounded(self) -> None:
        state = self.sim.snapshot()[1]
        state[STARTUP] = False
        self.assertTrue(self.sim.snapshot()[1][STARTUP])
        for _ in range(130):
            plan = self.sim.propose(STARTUP, False)
            self.sim.cancel(plan.digest)
        self.assertEqual(len(self.sim.audit()), 256)
        self.assertEqual(self.sim.snapshot()[0], 0)


if __name__ == "__main__":
    unittest.main()
