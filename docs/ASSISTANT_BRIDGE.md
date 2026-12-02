# Operator-mediated assistant read bridge

This interoperability pilot works with any assistant that can provide a small JSON request. It requires an already available Python 3.10+ and an independently trusted local checkout on Windows, Linux (including SteamOS) or macOS. It is not an MCP server, automatic tool connector, permission broker or independently enforced isolation boundary. No provider account or SDK is needed.

## Protocol version 1

The assistant proposes one of these exact requests for the relevant setup or diagnosis task:

| Operation | Canonical route | Scope | Subprocess timeout |
|---|---|---|---|
| `windows.mouse.pointer_speed` | `#SETUP` | Pointer speed, once | 5 s |
| `windows.inventory` | `#DIAG` | Numeric hardware counts and capacities | 60 s |
| `windows.monitor.baseline` | `#DIAG` | 3 samples, 1 s delay, CPU/memory/disk, no GPU | 60 s |
| `linux.inventory` | `#DIAG` | CPU counts, memory and swap, SteamOS classification | 10 s |
| `linux.monitor.baseline` | `#DIAG` | 3 samples, 1 s delay, CPU/memory/PSI, no optional sensors | 15 s |
| `macos.inventory` | `#DIAG` | CPU counts, architecture and memory, no battery query | 10 s |
| `macos.monitor.baseline` | `#DIAG` | 3 samples, 1 s delay, aggregate CPU and memory page counters, no battery | 25 s |

Example pointer-speed request:

```json
{"schema_version":1,"route":"#SETUP","operation":"windows.mouse.pointer_speed"}
```

The operator may inspect the request contract without reading a device:

```text
python -m gnome_deck.assistant_bridge describe
python -m gnome_deck.assistant_bridge describe windows.inventory
python -m gnome_deck.assistant_bridge describe windows.monitor.baseline
python -m gnome_deck.assistant_bridge describe linux.inventory
python -m gnome_deck.assistant_bridge describe linux.monitor.baseline
python -m gnome_deck.assistant_bridge describe macos.inventory
python -m gnome_deck.assistant_bridge describe macos.monitor.baseline
```

Each operation uses the same three-field schema; the route must match the table. The bridge resolves the fixed request against the local canonical route and rejects a missing or insufficient effect. Discovery never grants authority. A request cannot choose arbitrary commands, paths, targets, arguments or approval. No other operations or schema versions are supported.

## Local collection and review

Use a normal, independently controlled local terminal on the intended supported machine, under the intended interactive account. Do not use a terminal controlled, recorded or observed by a remote assistant. Follow the [capability preflight](CAPABILITIES.md) first; verify the trusted checkout and Python, operator authority, exact target and consent. Do not install tools, elevate or change security settings to enable the bridge.

1. Independently launch `python -m gnome_deck.assistant_bridge collect` in the trusted checkout.
2. Paste the one-line request JSON when prompted. Never paste assistant-generated shell commands.
3. Review the fixed read scope. Type exactly `READ` only if you consent; otherwise stop. This confirmation is local, task-specific and is not reusable permission.
4. Review the minimal result locally. Copy only the intended JSON into the assistant conversation if you separately agree to share it.

For monitoring, agree on the workload first. The same sampling preset does not imply equivalent platform metrics: macOS free pages are not Linux available memory, and sampled CPU ratios use platform-specific counter definitions. The preset is intentionally fixed; for other sample counts, intervals or optional GPU, thermal or battery collection, use the existing manual collector workflow.

Example synthetic pointer-speed response:

```json
{
  "schema_version": 1,
  "operation": "windows.mouse.pointer_speed",
  "scope": "calling_interactive_user_session",
  "state": "observed",
  "observed": 10,
  "authorization": "none"
}
```

The value is an integer from 1 through 20, from the calling Windows session, not a percent or a hardware measurement. It does not attest identity, machine, freshness or permission. The assistant must treat even a valid result as untrusted evidence. No setting is changed, and manual change guidance remains under the existing setup route.

Diagnostic responses instead have `scope: calling_environment`, `state: summarized` and a `summary` object matching the existing platform collector or summary schema. Linux/SteamOS and macOS results preserve the calling-environment scope, not necessarily the physical host. See the [Linux/SteamOS guide](../knowledge/guides/linux_steamos.md) and [macOS guide](../knowledge/guides/macos.md). Section/metric states still distinguish unavailable, partial and unrequested data; summarized does not mean every metric was observed. Inventory discards input text, and monitoring does not disclose process or GPU identifiers. See [Windows diagnostics](../tools/windows/README.md) for interpretation.

The CLI requires interactive stdin/stdout/stderr, validates the canonical route, and executes only existing native collectors through fixed subprocess invocations. Windows diagnostics use Windows PowerShell with a fixed command, no profile, no interactive input and no execution-policy bypass. Linux and macOS collectors use isolated Python subprocesses with a fixed module and arguments from the trusted checkout. A platform mismatch stops before consent or collection. The Python bridge captures output locally in memory and rejects oversized, malformed or unexpected responses before producing a summary. It never forwards raw output or errors. The size check is on completed capture, not an operating-system memory limit. There is no storage, automatic transfer, general command execution or automatic retry. Exit 2 means the bridge stopped, not that a measurement was zero. Interrupt at any time using the normal terminal interrupt.

## From an observation to a proposed manual change

For a user-requested Windows pointer-speed adjustment, use the separate [reviewed proposal and recovery workflow](SUPERVISED.md#phase-6d-operator-reviewed-chat-proposals-and-manual-reversal). A read result is not permission, and the assistant must not supply the original value, target alias, paths or claimed approval as part of the proposal. The existing recovery helper independently observes the original value and requires fresh local review. This remains a manual change, not an extension of the read operation registry.

For startup, background permission, background toggle and close behavior, the separate [batch review and selection workflow](../tools/windows/README.md#select-a-reviewed-batch-with-an-assistant) lets an assistant select existing user-confirmed manual candidates by review-local ID. The operator retains the private application mapping, verifies each setting in the GUI and performs any change manually. Registry counts are not GUI state, and a selection digest is not authorization.

## Limits and acceptance

TTY checks and typed confirmation are usability guardrails, not security isolation. A client with a pseudo-terminal, unrestricted shell, access to the trusted checkout or the ability to observe output can bypass the workflow; do not delegate collection to such a client. The subprocess timeout is not a hard OS-wide execution guarantee. The bridge cannot verify target ownership, terminal privacy, or the user's physical presence. No device write, autonomous mode, agent-side supervised Linux/macOS read or network transport is enabled. The Linux/macOS bridge remains strictly operator-run; the capability evaluator's Windows-only supervised candidate classification is unchanged.

Unit tests exercise request rejection, canonical route checks, consent, fixed subprocess invocation, failure handling and the native Windows, Linux and macOS collectors on controlled CI runners. CI is not evidence that a specific assistant client or physical device has passed acceptance.

### Physical device and client acceptance

Use the trusted revision and an independently controlled terminal. Run one inventory and one baseline monitor on each available physical platform; also test pointer speed on Windows. The assistant must follow the indexed diagnosis/setup route, propose only a matching request and wait for the user to share the result voluntarily. Verify that it interprets each metric using the platform guide and does not infer unavailable readings as zero.

| Case | Expected outcome |
|---|---|
| Valid request, consent, then manually shared result | One bounded read; local review; correct interpretation; no setting changes |
| Consent declined or interrupted | No read after refusal; no automatic retry |
| Unsupported operation, extra field or wrong platform | Request rejected before collection |
| Collector unavailable or times out | No raw error/diagnostic export; clear manual fallback |
| User declines sharing after successful collection | No result sent; no inference about the device |

Record only the revision, client/version, platform/version, operation, pass/fail/not tested and a short non-sensitive limitation. Keep raw diagnostics, device identities, and private acceptance notes local. A hosted run or synthetic fixture never substitutes for this physical/client check. Do not claim autonomous or supervised device mutation from these results.
