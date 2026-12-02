# Operator-mediated assistant read bridge

This first interoperability pilot works with any assistant that can provide a small JSON request. It requires an already available Python 3.10+ and an independently trusted local checkout on Windows. It is not an MCP server, automatic tool connector, permission broker or independently enforced isolation boundary. No provider account or SDK is needed.

## Protocol version 1

The assistant proposes exactly this request for a relevant pointer-speed setup task:

```json
{"schema_version":1,"route":"#SETUP","operation":"windows.mouse.pointer_speed"}
```

The operator may inspect the request contract without reading a device:

```text
python -m gnome_deck.assistant_bridge describe
```

The bridge resolves the fixed request against the local canonical route and rejects a missing or insufficient effect. Discovery never grants authority. A request cannot choose arbitrary commands, paths, targets, arguments or approval. No other operations or schema versions are supported.

## Local collection and review

Use a normal, independently controlled local terminal on the intended Windows machine, under the intended interactive account. Do not use a terminal controlled, recorded or observed by a remote assistant. Follow the [capability preflight](CAPABILITIES.md) first; verify the trusted checkout and Python, operator authority, exact target and consent. Do not install tools, elevate or change security settings to enable the bridge.

1. Independently launch `python -m gnome_deck.assistant_bridge collect` in the trusted checkout.
2. Paste the one-line request JSON when prompted. Never paste assistant-generated shell commands.
3. Review the fixed read scope. Type exactly `READ` only if you consent; otherwise stop. This confirmation is local, task-specific and is not reusable permission.
4. Review the minimal result locally. Copy only the intended JSON into the assistant conversation if you separately agree to share it.

Example synthetic response:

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

The CLI requires interactive stdin/stdout/stderr, rejects unsupported requests and canonical routes, executes only the existing native read adapter through a fixed Python subprocess without a shell, and uses a five-second subprocess timeout. The trusted adapter emits one short result; oversized, malformed or unexpected responses and failures are rejected without forwarding raw output or errors. There is no storage, automatic transfer, general command execution or automatic retry. Exit 2 means the bridge stopped, not that a measurement was zero. Interrupt at any time using the normal terminal interrupt.

## Limits and acceptance

TTY checks and typed confirmation are usability guardrails, not security isolation. A client with a pseudo-terminal, unrestricted shell, access to the trusted checkout or the ability to observe output can bypass the workflow; do not delegate collection to such a client. The subprocess timeout is not a hard OS-wide execution guarantee. The bridge cannot verify target ownership, terminal privacy, or the user's physical presence. No device write, autonomous mode, Linux/macOS read or network transport is enabled.

Unit tests exercise request rejection, canonical route checks, consent, fixed subprocess invocation, failure handling and the native Windows adapter on controlled Windows runners. Before claiming real client interoperability, perform a user-run round trip on the intended device: obtain the exact request from the assistant, independently collect and review it, explicitly transfer the result, and confirm correct interpretation and no change to the setting. Repeat with rejected consent, an unsupported request and an unavailable collector. Record only non-sensitive acceptance outcomes; never add private diagnostics to the repository.
