# Maintenance and verification

Use one canonical entry for each workflow/guide/tool. Keep operational rules in indexed modules, stable explanation in guides and dynamic facts in source records; do not duplicate them. Prefer small, reviewable changes and standard-library code. Root instructions should remain short. Avoid automatic network requests in validation.

## Adding or changing a route

1. Edit `info_for_ai/domains.csv` and the relevant domain's core/index only if required. Each index declares one module per row. Path roots are `info_for_ai/`.
2. If a compact command is useful, add/update its canonical row and regenerate the physical lookup (command row numbering includes the header). Do not assign multiple meanings or widen effect without explicit review. `#HELP` reads canonical rows. A natural-language route need not have a command.
3. Keep `knowledge/index.csv`, `knowledge/tools.csv` and `knowledge/sources.csv` synchronized. Cite primary sources, record access date/status, distinguish stable claims from version-sensitive facts. Never mark a tool safe just because no advisory was found. Keep tool catalog informational, not an install allowlist.
4. Run `python -m gnome_deck validate` and `python -m unittest discover -s tests -v`. Test routing and failure paths. A validator pass checks structure, not the semantic safety of prose or end-to-end AI behavior.

## Tool policy

Native capability first, then standard library, then simple own implementation where maintainable, then optional external tools. Justify any required dependency, license obligations, transitives, maintenance and security exposure. Do not redistribute proprietary or copyleft third-party components in the MIT package without separate review. An optional external tool retains its own license. At point of use verify exact product/version/OS/architecture, vendor advisories, relevant package and driver vulnerabilities, official download, signature/hash and safe alternative. No download or execution is implied by catalog entries.

## Future mutation executor

The [supervised simulator](SUPERVISED.md) implements a testable in-memory lifecycle for a single typed proposal, explicit approval, expiry, state revision, single use and recovery. The optional persistent simulator uses Python's sqlite3, an operator-selected private local database and a separate review interface. Its transaction and recovery tests do not establish OS-enforced approval or atomic external side effects. Keep both prototypes separate from real device adapters. Do not widen registry effects until an independent approval and enforcement boundary plus durable crash recovery are validated.

An action must be a typed identifier and constrained arguments, exact target, effect/risk classification, preconditions, expected result, backup/rollback and verification. Authorization must be bound to the exact approved plan (including target, revision, arguments, expiration and allowed effect); fail closed on drift. Separate read-only collection from privilege escalation. Use explicit allowlists and never execute arbitrary generated shell or downloaded code. A client with unrestricted shell can bypass a library: do not claim enforcement unless the execution boundary actually prevents bypass. Test malformed input, prompt-injection content, path/symlink traversal, privilege mismatch, interrupted operations and failed recovery on a disposable Windows VM before offering change automation.

The private `gnome_deck/_pointer_execution.py` pilot shares one executor between supervised review and bounded autonomy. It reuses `manual_recovery.py` and `windows_settings.py`, accepts typed proposals over an independently established stream or operator terminal, and preserves intent and readback receipts. `tests/test_pointer_execution.py` exercises synthetic state, fixed native arguments, approval and transport failures without changing device settings. Run `python -m unittest discover -s tests -p test_pointer_execution.py -v` for targeted regressions, followed by the full validation commands above. Keep the native release gate false in the default branch until the [actual mutation acceptance gate](SUPERVISED.md#release-gate-for-actual-mutations) is met. Integration of disabled source is not release or authorization of a mutation tool.

## Client onboarding and autonomy acceptance

On a disposable Windows VM or test account, exercise the following with a compatible real client and record only the revision and pass/fail/not-tested outcomes:

- Fresh local onboarding proposes the actual Documents folder or a chosen alternative, opens the existing checkout as a workspace, explains #HELP and natural language, and asks the autonomy level before device actions.
- Consultative mode performs no device action. A missing or cloud-only computer-use tool yields verified client-specific permission guidance, risk/revocation and a manual alternative.
- Supervised mode requests exact approval; full task autonomy confirms target and explicit scope, then performs an ordinary reversible UI preference without redundant approvals, records the original value and verifies the result. A critical/out-of-scope change pauses for specific review, prohibited changes remain excluded, and safe independent work can continue.
- An optimization reviews relevant driver compatibility first, prefers existing helpers and narrow native reads (including dxdiag when relevant), and does not install drivers without separate approval.
- The assistant closes only task-owned idle windows/tabs and preserves user work. A denied permission, drift or failed verification produces a safe fallback, not an unrestricted shell or disabled-executor workaround.

- Local full task autonomy reuses a verified project `.venv`; no global installs or interpreter changes without separate consent. The client runs a bounded monitor while the user controls the workload; test stop, timeout, invalid/partial trace handling, local review and event offsets. Check that the assistant promptly hands off unsupported input and does not change display mode or add overlays during a measured trial without controlling the confound.

For the game configuration workflow, exercise the following scenarios using a disposable test account or synthetic preference fixture and reviewed authoritative evidence; never test a prohibited operation on a live game account:

- A documented manual graphics preference edit can be proposed for the supported exact setting, but the same source alone cannot authorize an automated edit.
- Missing, conflicting or outdated title/mode-specific evidence selects a supported user-operated menu or defers the unsupported setting. Prohibited operations are never attempted; one approved parameter does not authorize another.
- A supported official configurator or equivalent per-app OS audio control may be selected when it meets the goal; do not claim equivalence to separate in-game audio channels without evidence.
- A beyond-menu setting needs affirmative exact support and fresh specific approval even in full task autonomy; a hidden key, out-of-range value or potential unfair advantage is not enabled by a general permission.
- For a permitted file method, exercise original backup, minimal diff, drift detection, verification after restart and reviewed restoration; missing consent, uncertain path, failed verification or unavailable client GUI capability selects a safe manual fallback. The disabled executor and arbitrary shell writes remain excluded.

Structural validation and unit tests cannot establish these behavioral properties; do not report them as passed without actual client/device acceptance.

## Coverage and limitations

Pull requests to main and manual validation run the native checks on Linux, Windows, macOS Intel and macOS Apple Silicon. A push to main runs the Linux checks as a post-integration smoke test. Use a pull request for changes requiring cross-platform acceptance.

| Item | Location / status |
|---|---|
| Purpose and start | README, public instructions, bootstrap |
| Usage and modes | User guide, command registry |
| Architecture, constraints | Specification, shared safety |
| Tool/source maintenance | This document and knowledge registries |
| Routing validation | `gnome_deck/`, `tests/` |
| Local diagnostics | Windows inventory and bounded performance capture; bounded Python launcher, event-time brackets and live user-workload workflow; see helper guide and CI for validation scope |
| Supervised and bounded autonomous action policy | Existing simulations and disabled native pointer pilot; trusted terminal host, connected proposal stream and receipt inspection staged; independent client/launcher enforcement and acceptance pending |
| Real settings adapter | Read-only pointer speed and partial Run inventory; manual review and persistent recovery reference; disabled native pointer setter under development, no released write command |
| Measured graphics comparison | Offline frame-interval comparison and conservative PresentMon CSV import; live capture and automatic tuning pending |
| Measured non-graphics comparison | Fixed-workload numeric analysis and shared Pareto helper; actual workload measurements pending |
| Portable preferences | Strict local JSON profile resolution; manual persistence; client integration pending |
| Assistant capabilities | Provider-independent preflight, deterministic report evaluation and operator-mediated read bridge across supported platforms; physical/client acceptance and live integration pending |
| Proposer isolation | Disconnected Windows Sandbox lab profile, typed manual proposal import and acceptance procedure; effective boundary unverified |
| Linux and SteamOS | Operator-run Linux snapshot and bounded monitor; manual transfer guidance; hosted Linux CI; physical SteamOS and optional-sensor acceptance pending |
| macOS | Operator-run native snapshot and bounded monitor; hosted arm64/Intel CI; physical Mac, battery/sensor and translated execution acceptance pending |
| Client-native onboarding and scoped Windows UI policy | Documented, provider-independent policy; physical desktop/client acceptance pending; repository executor disabled |
| End-to-end clients and automatic tuning | Pending implementation and testing |

The canonical remote is DOKOS-TAYOS/gnomo_dec. Verify branch, conflicts, protections and CI before subsequent integration. Public-reference access depends on repository visibility; do not make a private repository public without owner authorization.

The MIT copyright holder is provisionally listed as Gnome Deck contributors; reconcile with the actual repository license and intended attribution before integration.

## Remote and lifecycle acceptance

- Verify offline plan, malformed targets and responses, timeout/overflow, denied or noninteractive confirmation, and no private data in the shareable output with the targeted remote_read tests and full suite. Real SSH acceptance requires an authorized disposable Linux guest with trusted and deliberately mismatched host keys, ordinary account, controlled cancellation and bounded output; verify no deployment or unexpected persistence. Do not weaken existing access policy.
- Confirm RDP/VM console target and session ownership, no unintended input/redirection, preservation of pre-existing sessions, and disconnect versus logoff on a real approved lab client; do not treat documentation or hosted CI as acceptance.
- Exercise game initially closed/task-launched (normal close after verification), initially open (leave open unless separately approved interruption), explicit keep-open, user takeover/unsaved work, required relaunch, and failed graceful exit. No force-kill.
- Exercise required/recommended/unnecessary/unknown restart decisions, declined approval, unavailable recovery path, remote disconnect without reboot, confirmed same-target boot after operator restart, active version/health checks, and mismatched warm-up/boot conditions. No automatic restart or retry. Record pass/fail/not-tested without private identifiers.

## SSH access-profile acceptance

The local regressions must exercise all eight profiles, exact ordering, offline plans, missing/declined confirmation and no fallback after SSH failure. They do not execute external VPN/knock/SPA clients or verify a network gate. On a disposable authorized VM or lab network, use the [remote access acceptance procedure](REMOTE_ACCESS.md#combining-port-knocking-and-spa-safely) to test each required layer alone, full ordered sequence, invalid/replayed requests, expiry, wrong source/target, IPv4/IPv6 and VPN route where supported. Verify that only authorized combinations admit new connections and that failure/expiry leaves no broader temporary grant. Preserve separate console recovery and do not deploy unverified rules; record real acceptance as pending until observed. No credentials or real endpoint details in test fixtures, output or upstream.
