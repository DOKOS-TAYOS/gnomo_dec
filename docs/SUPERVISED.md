# Supervised action policy prototype

## Scope

`gnome_deck.supervised` is a standard-library, in-memory simulator. It operates on two synthetic Boolean preferences, `demo.startup_enabled` and `demo.background_enabled`. They do not refer to actual applications, registry keys or Windows settings. The simulator has no shell, filesystem, network, OS adapter, privilege escalation, installer or autonomous execution interface.

The trusted host must independently obtain explicit approval from the device owner. Calling `approve` is not proof of human consent: the digest is a binding identifier, not a secret, signature or capability. An agent in the same Python process can call the API and bypass its conventions. Do not expose this prototype as an execution tool or change the current instruction registry's effect ceilings.

## Workflow

1. Read the simulated state and propose exactly one allowlisted action and Boolean value. A proposal captures the old value, new value, session identifier, random nonce, state revision and expiry. Reject unsupported actions, no-ops, non-Boolean values and lifetimes outside 1–300 seconds.
2. Present the exact action and before/after values, consequences and recovery plan to the human. The trusted host binds the decision to the SHA-256 digest of the immutable proposal. No decision or no matching digest means no execution.
3. Approve only that digest. The user can cancel; a new valid proposal replaces any previous proposal and approval. The monotonic deadline applies to both approval and execution.
4. Execute once, under a session lock. Consume approval before attempting a write, check the captured revision and old value, apply the typed action and verify the resulting revision and value.
5. On a failure, recover only if the observed state can be attributed to this attempt. If state is ambiguous or recovery fails, block further proposals/approvals/execution for the session. Never overwrite unrelated changes or retry blindly.
6. Reversing a successful action later is a new proposal with a fresh approval, not reuse of the first approval.

| Result | Meaning |
|---|---|
| `applied` | Simulated new value and revision verified. |
| `failed_no_change` | Failed attempt left the original simulated state unchanged. |
| `rolled_back` | Failed attempt was followed by a verified restoration. |
| `recovery_required` | State or restoration is uncertain; session is blocked. |
| `PolicyError` | Policy rejected the request, e.g. stale, expired or unapproved. No write attempted for these rejections. |

The audit is a bounded in-memory sequence of events and digests, not a persistent or tamper-resistant security log. It records successful lifecycle transitions and execution outcomes; it does not claim exhaustive rejected-request auditing. Session termination loses all state. The global revision conservatively invalidates a plan even if a different preference changed and was restored.

## Developer example (simulation only)

```python
from gnome_deck.supervised import Simulator

sim = Simulator()
plan = sim.propose("demo.startup_enabled", False)
print(plan.action, plan.before, plan.after)
# Only a trusted human-facing host should call approve after explicit review.
# This example intentionally stops before approval or execution.
print(plan.digest)
```

Run `python -m unittest discover -s tests -p test_supervised.py -v` to exercise approvals, stale state, replay, concurrency, rollback and recovery failure without any real system changes. The example is illustrative; the tests are the executable validation.

## Gate before real settings

A real adapter requires a separately reviewed action-specific contract with supported OS/build semantics, user/target identity, independent trusted approval surface and non-bypassable privilege boundary, durable private recovery records, bounded operations, verified before/after state, and handling of external concurrent changes, interruption and process crashes. In-memory locking does not provide OS-wide atomicity. A real adapter must not blindly infer that a changed value was caused by our write. Validate on a disposable Windows VM and then supported ordinary-user environments. Keep actual device writes disabled until those gates are met. Security protections and irreversible operations are outside the ordinary action allowlist.
