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

## Persistent simulation and operator review (phase 4B)

The optional standard-library module `gnome_deck.durable` adds an explicit local operator interface and a transactional SQLite store for the same two synthetic preferences. It does not replace the in-memory simulator or change the device-write prohibition. Python must include its optional sqlite3 module; no package installation or database server is required.

The proposal is untrusted UTF-8 JSON, at most 4096 bytes, with exactly two fields: `action` (one of the two synthetic IDs) and `desired` (JSON Boolean). Duplicate keys, extra authorization fields, executable strings and invalid types are rejected. The database and proposal paths are chosen by the trusted local operator, not by a remote assistant.

From the repository root, create a private local directory outside the checkout with appropriate OS access controls. Use the actual path instead of the illustrative path below. The operator must independently launch the review in a trusted terminal; do not make that terminal, input, database, interpreter or code writable or controllable by the proposing agent.

```text
python -m gnome_deck.durable PRIVATE_DIR/simulation.sqlite3 init
python -m gnome_deck.durable PRIVATE_DIR/simulation.sqlite3 review PRIVATE_DIR/proposal.json
python -m gnome_deck.durable PRIVATE_DIR/simulation.sqlite3 status
python -m gnome_deck.durable PRIVATE_DIR/simulation.sqlite3 recover
```

Example proposal file (synthetic only):

```json
{"action":"demo.startup_enabled","desired":false}
```

The review displays the exact change, revision and digest, and requires typing APPLY in a terminal. No approval field is accepted from a proposal, no approval flag is available on the CLI, and non-interactive review is rejected. Approval is in-memory and expires; it is not replayable after process restart. An automated TTY or a process sharing the operator's privileges can still bypass this interface. This is separation of proposal and review in the interface, not proof of human identity or a security boundary enforced by the OS.

### Durable protocol

The database is explicitly initialized once; opening a missing, incompatible or unsupported journal-mode database fails. Use a private local filesystem with reliable SQLite locking, never a shared/network filesystem, sync folder or untrusted database. The operator must enforce directory permissions, including for temporary journal files; this prototype does not establish ACLs or authenticate database contents. Keep the database and journal together.

After a fresh review, the store checks the session, revision, original value and deadline in a write transaction and commits a `prepared` intent. A second transaction verifies that intent and the preconditions again, changes only the synthetic preference, and commits the new state, incremented revision and `applied` journal record atomically. It requires DELETE rollback journal mode with synchronous=EXTRA. This design deliberately keeps all simulated effects in one database. It cannot provide atomicity for Windows or external side effects. SQLite's guarantees depend on the underlying storage and OS.

If a process stops after preparation, the next operator must inspect status and run recover once the earlier process is no longer active. Recovery never replays or silently approves an interrupted plan. It records `interrupted` when the original state and revision remain consistent, or `recovery_required` and blocks future operations on ambiguity. A committed result remains applied; undo requires a new reviewed plan. Never delete or reset the database to bypass an unresolved record. Journal history persists and is not tamper-evident; no retention/compaction policy is implemented yet. Do not store actual device information in this prototype.

A separate process exit during a transaction, reopening, strict proposal validation, concurrent revision change, expired decisions and recovery ambiguity are covered by regression tests. Power-loss tests, hostile same-user access, actual independent approval enforcement, OS-adapter recovery and device testing remain outside this increment. CLI examples are illustrative; consult CI for test execution evidence.

References: [Python sqlite3 (3.10)](https://docs.python.org/3.10/library/sqlite3.html), [SQLite atomic commit](https://www.sqlite.org/atomiccommit.html), [SQLite PRAGMA synchronous and journal mode](https://www.sqlite.org/pragma.html). These references describe mechanisms, not a vulnerability assessment or certification of this prototype.

## Execution boundary and first real reader (phase 4C)

Keep the normal chat, remote model and any agent with untrusted input outside the trusted execution boundary. A proposal is data, never a command or approval. The first actual setting adapter, `gnome_deck.windows_settings`, only queries the system pointer-speed preference and compares values. Its fixed getter takes no caller-controlled API identifiers, paths, commands or registry keys. Its plans grant no permission, and verification never writes. This is a read-only implementation, not a sandbox or a privilege broker.

### Deployment profiles

| Profile | Permitted implementation | Enforcement |
|---|---|---|
| Chat only | Advice and user-performed changes | No device access |
| Local reader | Individually consented, bounded reads; user-performed changes | Client and OS must constrain permissions; no mutation adapter |
| Future supervised writer | Individually approved typed operations | Independent trusted review and restricted writer, not available |
| Future bounded autonomy | Preauthorized low-risk allowlist | Independently enforced scope, durable recovery and stop capability, not available |

Do not give an untrusted agent the operator's unrestricted terminal, the operator approval surface, writable executor code or access to the private recovery database. A separate process, local port, digest, CLI prompt or SQLite transaction alone does not enforce isolation between processes running with equivalent privileges. If a client cannot establish the restriction, fall back to manual advice or authorized reads. Do not require administrator privileges for a current-user preference.

### Contract for a future writer

1. The proposing side can submit a bounded typed request only; never free-form shell, registry paths, DLL names, URLs or approval claims. The trusted executor chooses the implementation from a fixed action registry.
2. The trusted side establishes the target device, user and interactive session, OS build, management restrictions, actual old value, desired value, risk and recovery method. Approval binds the exact operation, target, original/desired values, executor revision and expiration. No secret from the operator is passed back to the proposer.
3. Enforce access separation outside the model: the proposing process must lack the capability to invoke the write independently, modify the trusted program or journal, or synthesize the operator's input. Choose an OS/client-supported boundary and test it before enabling writes; a terminal confirmation in the same privilege domain is insufficient.
4. Save the minimal private recovery intent before a write; verify the original value immediately before execution. Native state changes and SQLite cannot be committed together. After interruption, distinguish known outcomes from ambiguous state and require manual recovery rather than silently replaying.
5. Verify the resulting value and relevant user-visible behavior. Stop on mismatch, managed policy, concurrent change, unknown target or recovery ambiguity. Do not claim a rollback is safe when an external process could have changed the same setting.

### Release gate for actual mutations

In a disposable Windows environment, prove that the proposing side cannot write directly, forge approval or change the trusted artifacts; demonstrate rejection of stale plans, wrong targets, expired/replayed approvals, malformed requests and unexpected privileges. Inject failures before intent, between intent and OS write, after write and before final recording, and during recovery. Confirm conservative handling of concurrent external changes, permission denial and session transitions. Test a genuine standard-user desktop and compare the documented GUI state before/after/undo. Record which restrictions are actually enforced by the host rather than assumed. Do not widen routing effects or ship a mutation command until those gates are met.

The pointer-speed pilot uses a documented, bounded numeric value with a reversible user-facing control. It does not imply that startup entries, services, drivers, power settings or application configuration share the same semantics. See the [Windows helper guide](../tools/windows/README.md) for read/plan/verify and the indexed Windows setup guide for manual changes. Startup/background configuration remains a priority for later adapters, with separate action-specific compatibility and recovery review.
