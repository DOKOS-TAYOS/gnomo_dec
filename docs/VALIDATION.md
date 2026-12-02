# Initial snapshot verification

Date: 2026-12-01. The initial snapshot was prepared independently, then the owner confirmed the canonical repository DOKOS-TAYOS/gnomo_dec. It was private and had no branches when inspected before integration.

## Executed locally

- Python 3.13.5, standard library only.
- `python -m gnome_deck validate`: 4 domains, 6 specialized workflow modules, 7 commands, 5 guides, 7 tool records, 19 source records.
- `python -m gnome_deck route "#TRANSFER desktop; Steam Deck; Warframe"`: canonical route and argument resolution, no authorization.
- `python -m unittest discover -s tests -v`: 19 tests passed, including fail-closed lookup, path traversal, symlink, missing source and invalid effect cases.

## Not verified

- Windows PowerShell inventory execution, real device measurements, provider-specific assistant routing, prompt-injection resistance of a live model, and automated change enforcement. The inventory helper is experimental. No supported mutation runtime is enabled.
- Public accessibility, branch rules and CI; the copyright attribution remains provisional. Do not overwrite existing work or bypass protections.
- Current vulnerability status of any catalog product. No third-party product has been installed or individually cleared for installation. CISA KEV direct access returned 403; use an authorized source at point of use.

## Next validation gates

1. Confirm the public-reference deployment when the owner authorizes public visibility; reconcile license attribution if needed.
2. Test the public chat path on a fresh chat with only the bootstrap instructions; test unknown commands, missing files, untrusted web instructions, no GitHub account, and no local shell.
3. Test the inventory on Windows using the supported built-in PowerShell version, standard user rights and real hardware, including unavailable CIM sections, empty devices and privacy of JSON output. Do not bypass execution policy or request elevation solely for testing.
4. Design and test a separate supervised action policy before enabling any automated settings changes. A structural pass is not runtime security evidence.

## Phase 2: validated local inventory

The initial snapshot was subsequently integrated into the private `DOKOS-TAYOS/gnomo_dec` repository. The baseline main commit inspected for this increment is `8a4f8f5ab099918c03a09c59795d859c215533d2`.

The new standard-library module `gnome_deck.inventory` validates schema 1 inventory JSON, limits file size, rejects malformed/extra/duplicate fields, and emits a summary without input-supplied strings. The ten added synthetic regression tests cover missing values, numeric/type bounds, invalid timestamps, failed sections, extra private fields, UTF-8 BOM, oversized or malformed JSON, and preservation of the input. All 29 tests passed in the local Linux Python 3.13.5 environment. Structural validation also passed. These tests do not establish that Windows CIM returns accurate values or that a live AI client respects instructions.

The Windows CI smoke test, if available, is intended to collect an actual snapshot on a hosted Windows runner, validate the output, and require observed OS, system and CPU sections without uploading or retaining the raw file. Its outcome must be checked on the current commit; CI in a hosted VM does not substitute for validation on physical devices with ordinary user permissions. No mutation runtime is introduced.

## Phase 3: bounded performance monitoring

Baseline: `b63a4ce56d730777139f1732af910714f6344c83`. PR #1's hosted Windows validation run 46746383103 completed successfully, including the inventory collection step. This is not a physical-device or standard-user test.

Added `tools/windows/monitor.ps1`, `gnome_deck.monitor` and ten synthetic regression tests. The collector queries only fixed local formatted performance classes; the schema and summarizer distinguish unknown data, disabled optional GPU collection, and actual numeric observations. The tests cover valid partial captures, unavailable values, invalid metadata and ranges, duplicate JSON keys, malformed and oversized files, unexpected private fields, timing consistency, and non-mutation. Windows CI now collects three samples and checks schema, elapsed span and at least one CPU and memory reading. Disk and experimental GPU availability are reported separately and may be absent on hosted runners.

See the exact PR commit's CI evidence before declaring a pass. Neither valid JSON nor CI proves sensor accuracy, reliable GPU utilization, operation under every locale or user account, prompt-injection resistance of a live model, or any device optimization benefit. No mutation runtime or automatic stress test was added.

## Phase 4a: supervised action simulation

Baseline: `0a30a2f2c27a86db07e84463a05a41830c0db78e`. PR #2 hosted Windows CI run 46748108100 passed structural validation, 39 unit tests and inventory/monitor smoke tests. Physical sensor accuracy and standard-user execution remain unverified.

The new in-memory policy prototype and synthetic regression tests exercise exact typed proposals, explicit approval, expiry, replay, cancellation, stale state, concurrent execution and recovery outcomes. See `docs/SUPERVISED.md` for the trust boundary and limitations. Run the full suite on the exact PR head before integration. No actual settings are changed, no durable recovery or real privilege boundary is implemented, and no new runtime dependency is introduced.

## Phase 4B: persistent synthetic state and operator review

Baseline: `13f04d56950f4358dcb6fc370d7aeef7e10c6c9c`. PR #3 Windows CI run 46749075217 passed structural validation, 53 unit tests and the inventory/monitor smoke tests.

The new SQLite simulator accepts strict proposal data, obtains a separate trusted-host review, persists an intent before simulated execution and commits the synthetic change and final status together. Fifteen additional tests cover strict parsing, explicit review, expiry before/after preparation, stale state, replay, restart, abrupt subprocess exit, ambiguity, schema and journal mode. The full suite must pass on the current PR head. No real device changes or independent OS-enforced authorization are implemented. The crash test is a process exit, not a power-loss or filesystem fault test.

## Phase 4C: native read-only setting adapter and execution boundary

Baseline: `157f235368d488669c956a2ce2eafa89d0bc2298`. PR #4 Windows CI run 46750284381 passed structural validation, 68 unit tests, inventory and monitoring smoke tests.

The first real setting adapter uses the documented SystemParametersInfoW getter for mouse pointer speed. It exposes read, manual plan and read-only verification only. Twelve additional regression tests cover numeric types/ranges, no-op plans, preservation of the original value, fixed native query arguments, unsupported platforms, provider failure, invalid measurements, CLI statuses and rejection of a write subcommand. Hosted Windows CI additionally checks the real native getter, a no-change plan and verification in the same runner session. See the exact PR head's CI result before reporting success.

The boundary design and release gates are documented in SUPERVISED.md. No OS write, independent enforcement or actual user-session identity verification has been implemented. A matching value is not proof of a change, persistence, rollback or benefit. Physical interactive desktop, standard-user and adversarial isolation tests remain pending. No new external runtime dependencies.

## Phase 4D: startup and background application review

Baseline: `bc519c0aec0faf6d277c1481e832210c75ee5c3c`. PR #5 Windows CI run 46751304153 passed structural validation, 80 unit tests and the native inventory/monitor/pointer getter smoke tests.

Added a read-only partial Run inventory, strict counts-only summary and typed batch manual review from separately confirmed GUI observations. Twelve synthetic tests cover privacy, absent/unknown state, limits, malformed metadata, invalid labels, preference validation, rollback values and duplicate fields/IDs. Hosted Windows CI checks native collection in counts-only and names modes without printing or uploading raw labels. It does not create, change or remove any Run values. The actual enabled/disabled state, app identity, dependencies, desktop UI behavior, ARM coverage and standard-user execution remain unverified. No OS mutation, process termination, independent enforcement or new runtime dependency is introduced. Check exact-head CI before claiming a pass.

## Phase 5A: measured graphics comparison

Baseline: `418794f995febebc221c10704d478dcdcd45f81c`. PR #6 Windows CI run 46752774644 passed structural validation, 92 unit tests and the read-only Windows smoke tests.

Added the offline `gnome_deck.frame_comparison` module, measurement protocol, numeric input schema and seventeen synthetic regression tests. Tests cover interval-throughput arithmetic, nearest-rank p95, repeat spread, exact constraint comparisons, Pareto dominance and ties, incomplete trials, unconfirmed comparability, failed screening, quality, malformed and oversized data, and non-mutation. Existing CI runs the full unit suite; check the exact PR head's result. No live frame capture, game performance benefit, statistical significance, actual safety/identity verification, automatic tuning, or real device writes are established by these tests. No external runtime dependency added.

## Phase 5B: existing PresentMon capture import

Baseline: `05bf8dded84b801f3a3ae85293519ee53e9e043a`. PR #7 Windows CI run 46754031683 passed structural validation, 109 unit tests and the read-only Windows smoke tests.

Added the optional `gnome_deck.presentmon_import` module, a conservative console CSV contract and thirteen synthetic regression tests covering normalization, boundary treatment, milliseconds/seconds, rounding, identity, discontinuities, missing or ambiguous columns, frame-type restrictions, resource bounds, explicit repeat mapping, and end-to-end comparison. Check CI on the exact PR head before reporting results. No real capture or installation was performed; release-specific compatibility, actual capture provenance, independent repetitions, physical game benchmarks and live capture are unverified. No new external runtime dependencies or device-write authority.

## Phase 5C: measured non-graphics workload comparison

Baseline: `1073b863043aa3f0119d3357e68370ff8b903c35`. PR #8 Windows CI run 46755062399 passed structural validation, 122 unit tests and the read-only Windows smoke tests.

Added the fixed-workload comparator, common Pareto/spread helpers shared with the existing graphics comparator, protocol documentation and sixteen synthetic tests covering exact thresholds and throughput, tradeoffs, ties, correctness and completion, missing measurements, unconfirmed comparability, failed screening, schema validation and privacy. The existing graphics and import tests must continue passing without changes. Check the exact PR head's CI result before reporting a pass. No actual application execution, measurement acquisition, statistically validated benefit, OS mutation or new external runtime dependency is introduced. Measurement provenance and correctness are assertions requiring separate review.

## Phase 5D: portable preference profiles

Baseline: `73a46a77b8b29f428d096984d88bc92608db3e0d`. PR #9 Windows CI run 46756240479 passed structural validation, 138 unit tests and the read-only Windows smoke tests.

Added the optional `gnome_deck.profiles` module and sixteen synthetic regression tests covering scoped inheritance, independent preference conflicts, strictest applicable limits, transfer, provenance categories, absent preferences, explicit quality requirements, strict schema/aliases, duplicate keys, bounds, non-mutation and CLI behavior. The user guide and indexed application/interaction instructions link to the profile contract. Check exact-head CI before claiming a pass. Manual file persistence, not automatic profile storage, is provided. No OS mutation, new dependency, independent authorization, actual cross-provider integration or user-session acceptance is established.

## Phase 6A: assistant capabilities and execution modes

Baseline: `f6124dde8cc73db87784b09a1e36d5379fd93e04`. PR #10 Windows CI run 46757350887 passed structural validation, 154 unit tests and the read-only Windows smoke tests.

Added the provider-independent capability preflight, optional `gnome_deck.capabilities` report evaluator, six official provider references and thirteen synthetic regression tests covering default unknown states, target mismatch, route ceilings, mode selection, missing read capabilities, denial of authority, unsupported writes, strict inputs and invariant no authorization. Full suite and native Windows checks must pass on the exact PR head. No automatic environment probing, live assistant interoperability, device-write adapter or independent OS isolation is established. No new external dependency or widened route effect.

## Phase 6B: real manual-change recovery reference

Baseline: `00859978813fa88efb75afecc7559206662c7fb4`. PR #11 Windows CI run 46758550272 passed structural validation, 167 unit tests and the read-only Windows smoke tests.

Added the optional `gnome_deck.manual_recovery` module for a reviewed pointer-speed baseline with exclusive file creation, fsync/readback, strict record validation, stale review rejection and conservative observation classification. Fifteen synthetic regression tests cover declined/expired review, changed state, invalid data, competing creation, flush failure, persisted observations, target alias mismatch, unavailable reads and CLI restrictions. Hosted Windows CI additionally checks preparation and inspection using the real getter with a temporary local record and a test callback, not a real human approval. No OS settings are changed. Check exact-head CI before claiming a pass. No authenticated target binding, independent approval enforcement, guaranteed power-loss durability or actual device write adapter is established. No new external runtime dependencies or route effect changes.

## Phase 6C: isolated proposer laboratory

Baseline: `6b91da5cf9304d15a770fe3da074c259fb035065`. PR #12 Windows CI run 46759702008 passed structural validation, 182 unit tests and the read-only Windows smoke tests.

Added the optional disconnected Windows Sandbox profile, manual host/guest acceptance protocol, strict pointer-speed proposal import and six additional regression tests covering the fixed profile, proposal schema, rejection of authority/paths/commands, invalid data before consent, separate review and noninteractive rejection. Three official Microsoft references document the underlying native feature. Check exact-head CI before reporting a pass. The tests do not start a virtual machine or establish effective isolation; no actual guest, real-agent deployment, writer, or new mandatory dependency is implemented. No installation or policy change is authorized by the laboratory.

## Phase 7A: Linux/SteamOS diagnostic pilot

Baseline: `1a2712f53a8cac420a6160f182484741d3ef1c86`. PR #13 Windows CI run 46761121438 passed structural validation, 188 unit tests and the read-only Windows smoke tests.

Added the optional Linux diagnostic snapshot, twelve synthetic regression tests, an indexed SteamOS transfer guide and six primary source references. The new hosted Linux job runs structural validation, all unit tests and a native snapshot smoke check; the Windows job is unchanged. Check both jobs on the exact PR head before claiming results. No physical SteamOS test, supervised Linux integration, capture adapter, device write, package installation or extra runtime dependency is established. The snapshot reports the calling environment, not authenticated hardware identity.

## Phase 7B: Linux/SteamOS temporal monitoring

Baseline: `88536a33044a99856da3a70b86a6d9a07c9a81bd`. PR #14 Windows and Linux CI run 46762511351 passed structural validation, 200 unit tests on each platform and native read-only smoke tests.

Added the optional Linux monitor, thirteen synthetic tests and a hosted Linux native sampling check. CPU interval arithmetic, PSI, sensor selection, missing data, bounds and interruption are covered. Check exact-head CI on both platforms before reporting a pass. Physical thermal/battery sensor readings, SteamOS acceptance, integrated workload energy and live supervised Linux execution are not established. No new runtime dependency, device mutation or route-effect change.

## Phase 7C: macOS diagnostic pilot

Baseline: `d3a41b0026b2fc8b3ae5dd6925f409081fff6616`. PR #15 Windows and Linux CI run 46763662809 passed structural validation, 213 tests on each platform and native read-only smoke tests.

Added the optional macOS snapshot, fourteen synthetic regression tests, an indexed platform guide and six source records (two Apple Support pages rate-limited). The macOS 15 matrix adds standard hosted Intel and arm64 validation and a native snapshot smoke test; check every job on the exact PR head. Private repository macOS runs consume included compute or incur charges under the applicable GitHub plan; no billing change is made. Actual physical Mac battery/thermal measurements, translated Python execution, macOS time-series monitoring and supervised integration remain unverified. No new required runtime dependency, device mutation or route-effect change.

## Phase 7D: macOS temporal monitoring

Baseline: `63757a03b3d15fd97cbdb29306841c06b18b7b51`. PR #16 CI run 46764989887 passed structural validation, 227 tests on each of Windows, Linux, macOS arm64 and macOS Intel, and native read-only smoke tests.

Added the optional macOS monitor, a shared descriptive summary helper (existing Linux output unchanged), thirteen synthetic regression tests and native macOS sampling checks for both hosted architectures. Check exact-head results for all four jobs before claiming a pass. No physical battery/temperature/power readings, workload energy, translated-process acceptance, supervised macOS integration or device writes are established. No new required dependency or permission widening. Private macOS CI usage remains subject to GitHub plan limits and billing.

## Phase 8: operator-mediated interoperability and measured manual changes

The read bridge now supports seven fixed operations across Windows, Linux/SteamOS and macOS. Manual pointer-speed proposals and reversals, review-bound app candidate selection and baseline-relative comparison reuse the existing modules without adding a device writer or live provider connector. PR #23 CI run 46840713017 and PR #24 CI run 46841172307 passed all four hosted platform jobs before integration. See the [user workflow](USER_GUIDE.md#evaluate-one-change-from-start-to-finish) for the combined manual process.

The integrated workflow regression tests use a synthetic pointer-speed observation and operator-supplied state transitions, plus actual offline CLI invocations for profile resolution, app review selection and workload comparison. They exercise component interfaces, not an actual AI client, OS setting write or real benchmark. Check exact-head CI before claiming these tests passed. Physical-device, real-client and independent execution-boundary acceptance remain outstanding; the existing writer release gate is unchanged.

## Phase 7: disabled native pointer execution pilot

PR #30 introduces a private Windows pointer-speed setter, common supervised/autonomous policy, operator-controlled approval, console/token checks, a bounded connected proposal stream and persistent intent/readback evidence. Thirty targeted unit tests exercise the fixed native ABI with mocks, strict proposal transport, local approval, expiry, context drift, attempt limits, interrupted persistence and conservative recovery inspection. The tests never call a real setter. The exact code revision `62e10438fe5053093dddfe2fabff92f35d5d2045` passed [Validate run 46961669205](https://github.com/DOKOS-TAYOS/gnomo_dec/actions/runs/46961669205) on Windows, Linux, macOS Intel and macOS ARM64. Recheck the final integration revision's CI. This validates software regressions and existing read-only native checks, not native writes, Windows ARM64/x86 acceptance, a live client connector, effective isolation or durable power-loss recovery. Native writes remain disabled and no mutation command or route is released. Follow the [actual mutation release gate](SUPERVISED.md#release-gate-for-actual-mutations) before any enablement.
