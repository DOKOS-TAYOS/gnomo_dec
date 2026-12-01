"""In-memory prototype for supervised reversible actions; never touches Windows."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass

ACTIONS = ("demo.startup_enabled", "demo.background_enabled")
MAX_TTL_SECONDS = 300


class PolicyError(ValueError):
    """A proposal or authorization failed policy; no change is permitted."""


@dataclass(frozen=True)
class Plan:
    session: str
    nonce: str
    action: str
    before: bool
    after: bool
    revision: int
    expires_ns: int

    @property
    def digest(self) -> str:
        payload = [
            1, self.session, self.nonce, self.action, self.before,
            self.after, self.revision, self.expires_ns,
        ]
        return hashlib.sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class Result:
    status: str
    plan_digest: str


class Simulator:
    """One pending plan and one approval, scoped to this in-memory session.

    The caller of approve must be a trusted human-facing host. This prototype
    cannot distinguish a human from an agent with access to the Python process.
    No OS, filesystem, network or subprocess adapter exists.
    """

    def __init__(self) -> None:
        self._session = secrets.token_hex(16)
        self._state = dict.fromkeys(ACTIONS, True)
        self._revision = 0
        self._pending: Plan | None = None
        self._approved = False
        self._blocked = False
        self._lock = threading.RLock()
        self._audit: deque[tuple[str, str]] = deque(maxlen=256)

    def snapshot(self) -> tuple[int, dict[str, bool]]:
        with self._lock:
            return self._revision, self._state.copy()

    def audit(self) -> tuple[tuple[str, str], ...]:
        with self._lock:
            return tuple(self._audit)

    def propose(self, action: str, desired: bool, ttl_seconds: int = 60) -> Plan:
        """Create a new proposal, invalidating any earlier pending approval."""
        with self._lock:
            if self._blocked:
                raise PolicyError("Recovery required; session blocked")
            if type(action) is not str or action not in ACTIONS or type(desired) is not bool:
                raise PolicyError("Unsupported action or value")
            if type(ttl_seconds) is not int or not 1 <= ttl_seconds <= MAX_TTL_SECONDS:
                raise PolicyError("Invalid approval lifetime")
            revision, state = self.snapshot()
            if state[action] is desired:
                raise PolicyError("No change required")
            plan = Plan(
                self._session, secrets.token_hex(16), action, state[action],
                desired, revision, time.monotonic_ns() + ttl_seconds * 1_000_000_000,
            )
            self._pending = plan
            self._approved = False
            self._audit.append(("proposed", plan.digest))
            return plan

    def _matching(self, digest: str) -> Plan:
        plan = self._pending
        if (
            plan is None or type(digest) is not str or len(digest) != 64
            or not digest.isascii() or not hmac.compare_digest(plan.digest, digest)
        ):
            raise PolicyError("No matching pending proposal")
        if time.monotonic_ns() >= plan.expires_ns:
            self._pending = None
            self._approved = False
            self._audit.append(("expired", plan.digest))
            raise PolicyError("Proposal expired")
        return plan

    def approve(self, digest: str) -> None:
        """Trusted host only: record explicit approval of the reviewed digest."""
        with self._lock:
            if self._blocked:
                raise PolicyError("Recovery required; session blocked")
            plan = self._matching(digest)
            if self._approved:
                raise PolicyError("Proposal already approved")
            self._approved = True
            self._audit.append(("approved", plan.digest))

    def cancel(self, digest: str) -> None:
        with self._lock:
            plan = self._matching(digest)
            self._pending = None
            self._approved = False
            self._audit.append(("cancelled", plan.digest))

    def _write(self, action: str, value: bool, revision: int) -> None:
        # Internal simulator only; callers hold the session lock.
        if self._revision != revision:
            raise PolicyError("State revision changed")
        self._state[action] = value
        self._revision += 1

    def _recover(self, plan: Plan) -> str:
        """Restore only the exact state that can be attributed to this attempt."""
        try:
            revision, state = self.snapshot()
            if revision == plan.revision and state[plan.action] is plan.before:
                return "failed_no_change"
            if revision != plan.revision + 1 or state[plan.action] is not plan.after:
                return "recovery_required"
            self._write(plan.action, plan.before, revision)
            restored_revision, restored = self.snapshot()
            if restored_revision == revision + 1 and restored[plan.action] is plan.before:
                return "rolled_back"
        except Exception:
            # Unknown or failed recovery: do not retry or overwrite other changes.
            pass
        return "recovery_required"

    def execute(self, digest: str) -> Result:
        """Consume the exact approval, check preconditions, apply and verify."""
        with self._lock:
            if self._blocked:
                raise PolicyError("Recovery required; session blocked")
            plan = self._matching(digest)
            if not self._approved:
                raise PolicyError("Explicit approval required")
            # Consume before attempting any write, even on stale state or failure.
            self._pending = None
            self._approved = False
            revision, state = self.snapshot()
            if revision != plan.revision or state[plan.action] is not plan.before:
                self._audit.append(("stale", plan.digest))
                raise PolicyError("State changed; prepare a new proposal")
            try:
                self._write(plan.action, plan.after, revision)
                observed_revision, observed = self.snapshot()
                if observed_revision != revision + 1 or observed[plan.action] is not plan.after:
                    raise PolicyError("Postcondition not met")
                status = "applied"
            except Exception:
                status = self._recover(plan)
            if status == "recovery_required":
                self._blocked = True
            self._audit.append((status, plan.digest))
            return Result(status, plan.digest)
