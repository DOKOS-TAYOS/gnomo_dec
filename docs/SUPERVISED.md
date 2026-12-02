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

## Development-only native pointer executor

The private module `gnome_deck._pointer_execution` stages the fixed Windows pointer-speed setter and a common lifecycle using the existing three-field proposal parser and recovery reference. The native API uses `SystemParametersInfoW` with `SPI_SETMOUSESPEED`, a pointer-sized integer value (not a pointer to an integer), and the user-profile update and change-notification flags. [S-MOUSE-SPI] Native writes are disabled in source; there is no CLI, route, installation step or assistant tool for this pilot. Do not enable it outside a separately reviewed disposable-device acceptance build.

The private `_operator_session` function stages the minimal trusted terminal host for a future acceptance build. It reuses the manual-recovery read-consent prompt, accepts only the existing typed proposal, and keeps all write approval and policy input with the independent local operator. The operator supplies a reviewed revision SHA, target alias, stable private recovery directory and (for autonomy) a typed local scope; none can be selected by the proposer. There is no released CLI or live assistant connector. The function refuses to start while native writes are disabled.

The host first requires the operator's independently established isolation and read consent. It then checks a native Windows process-session observation against the active console session, rejects session 0 or a detached/different console, and queries the calling process token for elevation. Unknown results and elevated tokens are rejected; the token handle is closed. [S-WIN-PROCESS-SESSION] [S-WIN-CONSOLE-SESSION] [S-WIN-OPEN-TOKEN] [S-WIN-TOKEN-INFO] [S-WIN-TOKEN-ELEVATION] The session-local binding combines the operator-reviewed revision assertion with a fresh nonce and is checked alongside the same console and non-elevated token throughout execution. Identifiers and token data stay local.

These checks do not prove physical device identity, standard-user group membership, absence of impersonation, source integrity, an unlocked desktop, managed-policy compliance or independent control of the terminal. They cannot detect every transition between observations. The operator must independently establish these properties and ensure the proposer cannot control the device, terminal, code, directory or input. A confirmation, string or source-level gate is not an enforcement boundary. If the separation cannot be demonstrated, do not release or use the writer.

| Mode | Authorization |
|---|---|
| Supervised | Independently review the exact intent (before/desired, nonce and target alias) together with the trusted binding and type APPLY for that attempt; expires within 120 seconds. |
| Bounded autonomy | Independently approve the scope, initial observed value and trusted binding once by typing AUTHORIZE: inclusive allowed speed range within 1–20, 1–8 write attempts, and 1–300 seconds from presentation of the policy. No persisted or renewable approval. |

Both modes check the context, require the expected previous observation, save and read back an exclusive private recovery reference, recheck state and expiry immediately before the fixed native write, and verify the observed value afterward. After a successful readback, the host exclusively creates a separate observation receipt beside the intent, flushes it, requests fsync and verifies its bytes. Receipt creation failure stops the session without reporting success. Each subsequent change must match the preceding verified observation. A decline, drift, expiry, failure, mismatch or stop ends the session; a malformed proposal is rejected before collection. No automatic replay, rollback, forced retry or unrelated change. A native return and matching readback do not prove persistence, causation or application-visible benefit.

The directory must initially be empty. Preserve all references; after interruption or termination, the independent operator must resolve and archive prior records before any new session, never select another directory to evade recovery. The original intent remains unchanged. Its corresponding `.observed.json` receipt records the intent digest and observed desired value, not an authenticated transaction outcome. A crash or write failure can leave a missing, partial or invalid receipt. The private `_inspect_pilot_record` read-only helper extends the existing manual-recovery inspection: it reports the current original/desired/different observation separately from a missing, matching or invalid/unavailable receipt. A matching historical receipt is not evidence that the current value is unchanged, nor is a missing receipt proof that the write never occurred. The helper requires fresh independent target verification and read consent; no automatic recovery or clearance to archive follows. File fsync/readback does not establish durable directory metadata or atomic external side effects. Restore manually only after reviewing the actual state and context, or use a fresh separately approved action after acceptance. External processes can race the read/write sequence, and stop cannot interrupt an in-flight native call; the host must enforce isolation, exclusivity, an independent execution bound and recovery. No cross-process lock, OS-wide transaction or security boundary is implemented here.

### Connected proposal channel (development only)

The trusted launcher may supply an already connected stream socket to the private operator host. This separates proposer bytes from the terminal used to approve the scope or individual actions. The alternative manual paste workflow remains available. No server, listener, remote address, credentials or automatic client discovery is included. The launcher owns and closes the socket on every exit and must independently establish and enforce the permitted peer and client isolation; a connected socket does not prove either.

Each request is a two-byte unsigned big-endian length (1–1024), followed by exactly that many bytes of the existing JSON proposal. Send one request and wait for one byte of response: O means the desired value was observed and its private receipt persisted/read back; D means the operator declined. Neither response grants further authority. No identifiers, original values, private paths or recovery contents are returned. The proposer cannot select the mode, scope, target, approval callbacks, DLL, file paths or commands. Truncated, oversized or malformed frames terminate the session without a write for that frame. A missing response or disconnected transport is an unknown outcome, not proof of failure or permission to replay. The host does not attempt another operation after an exception.

The receive deadline is at most 30 seconds for an entire frame and does not extend autonomous expiry. An operator must retain independent interruption control (e.g. Ctrl+C); a timeout or transport failure ends authorization. Native calls, review prompts and storage operations are not covered by the receive deadline. The launcher must still enforce its overall execution bound. A disconnect during an independently authorized in-flight write may only become visible when the response is sent; it cannot cancel an OS call already in progress. At the autonomous attempt budget, the session ends. No renewal or retry is implicit.

Regression tests mock the native setter, console/token APIs and local terminal input, exercise real socket pairs for proposal exchange and the real proposal and recovery-file code with temporary synthetic data, and inject storage/response failures. No device writes are executed. STOP or end of input ends the manual terminal session; interruption is not an asynchronous hardware interrupt. The release gate above remains unchanged; a concrete independently restricted client/launcher, actual Windows acceptance, crash/failure acceptance and the decision to enable the setter remain pending.

## Phase 6B: persistent recovery reference for a real manual change

The optional `gnome_deck.manual_recovery` module connects the native pointer-speed getter to a persistent, operator-reviewed recovery reference. The operator makes and, if necessary, reverses the actual change through Windows Settings. This is not a writer, an OS transaction journal or independent approval enforcement. The automated writer release gate above remains unchanged.

Use only the intended interactive Windows desktop, under the intended ordinary user account, after confirming ownership/managed policy and the relevant version-specific control. A pointer-speed change can affect comfort and accessibility; do not propose it without a user goal. See the [capability preflight](CAPABILITIES.md) and [Windows helper guide](../tools/windows/README.md).

From the repository root, with Python 3.10+ already available, choose a private, trusted local directory outside the checkout. The operator selects a new record filename and a generic target alias, e.g. desktop. The alias is a mnemonic only, not verified machine/account/session identity. Never reuse the same alias for a different target context. Do not expose the directory, interpreter, code or terminal to an untrusted agent. Example (12 is illustrative, not a recommendation):

```text
python -m gnome_deck.manual_recovery prepare PRIVATE_DIR/pointer.json desktop 12
python -m gnome_deck.manual_recovery inspect PRIVATE_DIR/pointer.json desktop
```

The operator launches prepare independently, confirms the correct device/account/session and consents to local reads by typing READ, reviews the exact original/desired values and explicitly chooses to save the private recovery record by typing RECORD. Review expires after 120 seconds; the getter checks the original value again before creating a record. The original and desired values must differ. A declining or expired decision, unavailable getter or observed state drift prevents record creation. Successful prepare means only that the reference was saved and read back; it does not authorize or perform an OS change.

Check the record and actual original value again immediately before the user makes the manual change. If the context, value, policy or user intention changed, stop and review afresh. Do not make a change using an old record or without an independently reviewed recovery reference. Save work and ensure accessibility before the user adjusts the pointer. To inspect after the change, after an interruption or before a proposed undo, the operator again confirms the target context and consents to a fresh read. The record must match the supplied alias. The result is one observation:

| Result | Interpretation |
|---|---|
| original_observed | Current value equals the recorded original. No evidence that it never changed or was restored by a particular actor. |
| desired_observed | Current value equals the proposed value. Not proof of application, causation, persistence or benefit. |
| different_observed | Neither recorded value matches. Stop and investigate; do not overwrite a potentially unrelated change. |

If a read fails, state is unknown. A restoration is a fresh, user-reviewed manual change through the supported UI, not a replay of approval or an automatic rollback. Recheck the state and target immediately before it and verify again after it. Keep the record until the user resolves the operation; do not create a replacement to evade an unresolved record. No cross-file operation locking or automatic retention is implemented.

The version-1 JSON record contains exactly the schema version, fixed setting identifier, target alias, original and desired integers, random nonce and SHA-256 digest of the canonical payload. UTF-8 input is capped at 4096 bytes; duplicate keys, additional fields, wrong types, malformed values and checksum mismatches are rejected. The digest helps bind review to a record and detect accidental changes; it is not a signature, secret or tamper-resistant log. An attacker with access to the file can replace it and recompute the digest. A matching alias or TTY cannot establish identity or independent human authorization. API callers must separately enforce operator authority and consent before using the getter. CLI confirmation is a convenience for the local operator, not a permission boundary.

Exclusive file creation avoids overwriting existing records. The implementation flushes and fsyncs the file, closes it and reads it back before reporting success. This is a conservative single-record protocol, not an atomic filesystem transaction or a power-loss durability guarantee: an interrupted creation can leave a partial or unavailable record, and parent-directory durability depends on storage. If preparation fails, do not proceed with the change or automatically delete/reset the record. Use a private local filesystem with operator-controlled permissions; path checks are not a defense against hostile concurrent directory replacement. The helper does not create ACLs or authenticate the stored values. It does not record identities, OS commands or credentials, and does not upload data. No separate package or database server is required.

Exit 2 means invalid/unavailable/interrupted input or read; a declined operation returns zero with a clear decline message. A successful inspect may report different_observed. The record is never modified by inspection. Examples are illustrative; tests use synthetic observations and CI exercises the native getter on a hosted Windows session without changing settings. Physical desktop, independently enforced isolation and power-loss tests remain pending.

## Phase 6C: separate proposal data and isolation laboratory

The operator can import a strictly typed external pointer-speed proposal into the existing manual recovery workflow. See [the isolation laboratory](ISOLATION.md) for the proposal schema, disconnected Windows Sandbox profile and manual host/guest boundary checks. No external proposal is an approval, target selection or executable instruction. The release gate for a real writer remains unchanged; static profile validation and parser tests do not establish effective isolation.

## Phase 6D: operator-reviewed chat proposals and manual reversal

The same three-field proposal schema in [the isolation guide](ISOLATION.md) can be pasted as a single JSON line into an independently launched local recovery helper. This avoids creating a separate proposal file. The assistant proposes only the desired value; the user independently selects the private record path and target alias. An illustrative invocation is:

```text
python -m gnome_deck.manual_recovery prepare-pasted PRIVATE_DIR/pointer.json desktop
```

Paste the JSON only at the helper's data prompt. It uses the existing bounded parser, rejects invalid input before consent, and displays the proposed value. It then requires READ for the native reads and RECORD for saving the exact before/desired pair. Terminal checks are not independent authorization enforcement. As before, the operator checks the original value immediately before making any change through Windows Settings, then uses inspect to verify the result.

For a later user-requested manual reversal, preserve the original reference and choose a new filename:

```text
python -m gnome_deck.manual_recovery prepare-undo PRIVATE_DIR/undo.json desktop PRIVATE_DIR/pointer.json
python -m gnome_deck.manual_recovery inspect PRIVATE_DIR/undo.json desktop
```

The reversal reads the trusted original record, checks its target alias and requires a fresh local observation equal to the original proposal's desired value. If the original value is already observed or a different value is observed, it stops without preparing a reversal. A matching value does not establish who changed it; the user must independently establish that a reversal is appropriate and safe. A fresh review, expiry check, reread and exclusive new record creation reuse the existing prepare mechanism. The new reference records the current value and intended original value in the same schema; it is not an approval or a linked transaction journal. Neither reference is overwritten. No automatic application or rollback occurs. Do not retry on ambiguous state or replace an unresolved record.

The two proposal input paths and the reversal path share validation and persistence. Tests cover malformed pasted input, consent, original-record preservation, wrong target, drift, decline and expiration. Actual physical desktop and independent execution-boundary acceptance remain pending.
