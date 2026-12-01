"""Persistent synthetic configuration simulation, not an OS mutation broker."""
from __future__ import annotations

import argparse
import json
import secrets
import sqlite3
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .supervised import ACTIONS, MAX_TTL_SECONDS, Plan, PolicyError, Result

SCHEMA_VERSION = 1
MAX_REQUEST_BYTES = 4096


def parse_request(raw: bytes) -> tuple[str, bool]:
    """Accept only a proposal; reject authority claims and executable content."""
    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise PolicyError("Duplicate proposal field")
            result[key] = value
        return result

    if len(raw) > MAX_REQUEST_BYTES:
        raise PolicyError("Proposal too large")
    try:
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
    except (UnicodeError, RecursionError, ValueError):
        raise PolicyError("Invalid proposal JSON") from None
    if not isinstance(data, dict) or data.keys() != {"action", "desired"}:
        raise PolicyError("Expected action and desired only")
    action, desired = data["action"], data["desired"]
    if type(action) is not str or action not in ACTIONS or type(desired) is not bool:
        raise PolicyError("Unsupported action or value")
    return action, desired


class DurableSimulator:
    """Trusted-host-only SQLite store with atomic synthetic state and journal.

    The caller must select a private local directory inaccessible to untrusted
    agents. This module does not enforce OS access controls or human identity.
    """

    def __init__(self, path: Path) -> None:
        self.path = path.absolute()

    @classmethod
    def initialize(cls, path: Path) -> DurableSimulator:
        """Create a new database without overwriting an existing file."""
        store = cls(path)
        # Exclusive creation; a failed initialization must not be silently reset.
        with store.path.open("xb"):
            pass
        with store._transaction(check_schema=False) as db:
            db.execute("CREATE TABLE meta (id INTEGER PRIMARY KEY CHECK(id=1), session TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=0))")
            db.execute("INSERT INTO meta VALUES (1, ?, 0)", (secrets.token_hex(16),))
            db.execute("CREATE TABLE preferences (action TEXT PRIMARY KEY, value INTEGER NOT NULL CHECK(value IN (0,1)))")
            db.executemany("INSERT INTO preferences VALUES (?, 1)", [(action,) for action in ACTIONS])
            db.execute(
                "CREATE TABLE journal (digest TEXT PRIMARY KEY, action TEXT NOT NULL,"
                " before_value INTEGER NOT NULL CHECK(before_value IN (0,1)),"
                " after_value INTEGER NOT NULL CHECK(after_value IN (0,1)),"
                " revision INTEGER NOT NULL, status TEXT NOT NULL"
                " CHECK(status IN ('prepared','applied','interrupted','recovery_required')))"
            )
            db.execute("CREATE UNIQUE INDEX one_prepared ON journal(status) WHERE status='prepared'")
            db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        return store

    @contextmanager
    def _transaction(self, *, check_schema: bool = True) -> Iterator[sqlite3.Connection]:
        # mode=rw: a missing database is an error, never a fresh state.
        if self.path.is_symlink() or not self.path.is_file():
            raise PolicyError("Expected an existing local database")
        db = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=3, isolation_level=None)
        try:
            if db.execute("PRAGMA journal_mode").fetchone()[0] != "delete":
                raise PolicyError("Expected DELETE rollback journal mode")
            db.execute("PRAGMA synchronous=EXTRA")
            db.execute("BEGIN IMMEDIATE")
            if check_schema and db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
                raise PolicyError("Unsupported database schema")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _state(db: sqlite3.Connection) -> tuple[str, int, dict[str, bool]]:
        meta = db.execute("SELECT session,revision FROM meta WHERE id=1").fetchone()
        rows = dict(db.execute("SELECT action,value FROM preferences"))
        if (
            meta is None or type(meta[0]) is not str or not meta[0]
            or type(meta[1]) is not int or meta[1] < 0
            or rows.keys() != set(ACTIONS) or any(type(v) is not int or v not in (0, 1) for v in rows.values())
        ):
            raise PolicyError("Unexpected synthetic state")
        return meta[0], meta[1], {key: bool(value) for key, value in rows.items()}

    @staticmethod
    def _require_clear(db: sqlite3.Connection) -> None:
        if db.execute("SELECT 1 FROM journal WHERE status IN ('prepared','recovery_required') LIMIT 1").fetchone():
            raise PolicyError("Unresolved operation; recovery review required")

    def snapshot(self) -> tuple[int, dict[str, bool]]:
        with self._transaction() as db:
            _, revision, state = self._state(db)
            return revision, state

    def journal(self) -> list[tuple[str, str]]:
        with self._transaction() as db:
            return db.execute("SELECT digest,status FROM journal ORDER BY rowid").fetchall()

    def _propose(self, action: str, desired: bool, ttl_seconds: int) -> Plan:
        if type(action) is not str or action not in ACTIONS or type(desired) is not bool:
            raise PolicyError("Unsupported action or value")
        if type(ttl_seconds) is not int or not 1 <= ttl_seconds <= MAX_TTL_SECONDS:
            raise PolicyError("Invalid approval lifetime")
        with self._transaction() as db:
            self._require_clear(db)
            session, revision, state = self._state(db)
            if state[action] is desired:
                raise PolicyError("No change required")
            return Plan(session, secrets.token_hex(16), action, state[action], desired,
                        revision, time.monotonic_ns() + ttl_seconds * 1_000_000_000)

    @staticmethod
    def _check_plan(db: sqlite3.Connection, plan: Plan) -> None:
        if time.monotonic_ns() >= plan.expires_ns:
            raise PolicyError("Proposal expired")
        session, revision, state = DurableSimulator._state(db)
        if session != plan.session or revision != plan.revision or state[plan.action] is not plan.before:
            raise PolicyError("Synthetic state changed; request fresh approval")

    def _prepare(self, plan: Plan) -> None:
        """Commit intent before attempting a synthetic write."""
        with self._transaction() as db:
            self._require_clear(db)
            self._check_plan(db, plan)
            db.execute("INSERT INTO journal VALUES (?, ?, ?, ?, ?, 'prepared')",
                       (plan.digest, plan.action, int(plan.before), int(plan.after), plan.revision))

    def _apply(self, plan: Plan) -> Result:
        with self._transaction() as db:
            row = db.execute("SELECT action,before_value,after_value,revision,status FROM journal WHERE digest=?",
                             (plan.digest,)).fetchone()
            if row != (plan.action, int(plan.before), int(plan.after), plan.revision, "prepared"):
                raise PolicyError("No matching prepared operation")
            self._check_plan(db, plan)
            db.execute("UPDATE preferences SET value=? WHERE action=?", (int(plan.after), plan.action))
            db.execute("UPDATE meta SET revision=revision+1 WHERE id=1")
            _, revision, state = self._state(db)
            if revision != plan.revision + 1 or state[plan.action] is not plan.after:
                raise PolicyError("Synthetic postcondition failed")
            # State and final result commit together, or neither commits.
            db.execute("UPDATE journal SET status='applied' WHERE digest=?", (plan.digest,))
        return Result("applied", plan.digest)

    def review_and_apply(self, action: str, desired: bool, review: Callable[[Plan], bool],
                         ttl_seconds: int = 60) -> Result:
        """Obtain a fresh decision from the trusted host, not proposal data."""
        plan = self._propose(action, desired, ttl_seconds)
        if review(plan) is not True:
            return Result("declined", plan.digest)
        self._prepare(plan)
        # On exceptions the prepared record is retained for explicit recovery.
        return self._apply(plan)

    def recover_interrupted(self) -> list[tuple[str, str]]:
        """Never replay an intent or overwrite state; classify unfinished work."""
        with self._transaction() as db:
            _, revision, state = self._state(db)
            rows = db.execute("SELECT digest,action,before_value,revision FROM journal WHERE status='prepared'").fetchall()
            results: list[tuple[str, str]] = []
            for digest, action, before, expected_revision in rows:
                status = (
                    "interrupted" if action in state and before in (0, 1)
                    and revision == expected_revision and state[action] is bool(before)
                    else "recovery_required"
                )
                db.execute("UPDATE journal SET status=? WHERE digest=?", (status, digest))
                results.append((digest, status))
            return results


def terminal_review(plan: Plan) -> bool:
    """Local operator convenience; a TTY is not an identity or security boundary."""
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PolicyError("Interactive operator terminal required")
    print("SIMULATION ONLY. No Windows settings will be changed.")
    print(f"Action: {plan.action}\nBefore: {plan.before}\nAfter: {plan.after}")
    print(f"Revision: {plan.revision}\nDigest: {plan.digest}")
    print("Approval expires after the proposal deadline; interruptions require journal review.")
    return input("Type APPLY to approve this exact synthetic change: ") == "APPLY"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="Operator-selected private local database")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init")
    sub.add_parser("status")
    sub.add_parser("recover")
    review = sub.add_parser("review")
    review.add_argument("proposal", type=Path, help="Explicit local proposal JSON file")
    args = parser.parse_args()
    store = DurableSimulator(args.database)
    try:
        if args.command == "init":
            DurableSimulator.initialize(args.database)
            print("Synthetic database initialized.")
        elif args.command == "status":
            revision, state = store.snapshot()
            print(json.dumps({"revision": revision, "state": state, "journal": store.journal()}, indent=2))
        elif args.command == "recover":
            print(json.dumps(store.recover_interrupted()))
        else:
            if not args.proposal.is_file():
                raise PolicyError("Expected a regular proposal file")
            with args.proposal.open("rb") as stream:
                action, desired = parse_request(stream.read(MAX_REQUEST_BYTES + 1))
            result = store.review_and_apply(action, desired, terminal_review)
            print(json.dumps({"status": result.status, "plan_digest": result.plan_digest}))
    except (PolicyError, sqlite3.Error, OSError, EOFError):
        print("Operation rejected or interrupted; inspect the local journal before retrying.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
