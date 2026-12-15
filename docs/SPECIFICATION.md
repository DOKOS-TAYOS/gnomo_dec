# Product specification — initial scope

## Purpose

Reduce time and repeated research involved in configuring new devices, diagnosing problems, maintaining systems and tailoring application/game settings to user preferences. The primary product is portable indexed AI knowledge, not a hosted service or replacement operating system. A shared architecture supports two lines: system management and application optimization, including transfer of intent between different devices.

## Requirements

- Public MIT repository; accessible to nontechnical users without an account or installation in chat-only mode. Optional local clone or download; no personal fork, mandatory database, vector service, AI API, MCP server or resident service.
- Windows first (verify exact edition/build/support status). Linux, SteamOS and macOS have operator-run diagnostic pilots; further platform and server/HPC support use platform-specific routes; never translate Windows changes blindly to another platform. Managed or production systems need their own maintenance policies.
- Independent axes: public/local access, user-approved capabilities and consultative/supervised/full-task-autonomy intent (distinct from the future independently enforced bounded-autonomy executor). Consultative advice works without device access; automation must be explicitly supported, not inferred. Default to least privilege and consultative mode until selected. A separate opt-in native client computer-use policy permits eligible reversible Windows UI settings under explicit task scope; it is not a released repository mutation executor or an independently enforced autonomy boundary.
- Curated durable guides and tool catalog; use native tools and existing installations before optional external utilities. Review current official compatibility, security advisories, provenance and version before recommending new installs. Never silently weaken security or evade anti-cheat.
- Goals and preferences include performance, responsiveness, image/audio quality, frame-time stability, accessibility, privacy, security, thermals, energy, noise, battery and reliability. Optimize only against measurable targets and hard safety/compatibility constraints. Transfer preferences, not blindly copied settings.
- Use empirical device measurements and comparable benchmarks for performance; official version-specific sources for setting semantics and compatibility. Record evidence date, limitations and measurement conditions; distinguish unknowns from observations.
- Group independent questions, adapt language and units to expertise, use native forms/selectors/visuals only when useful and available, provide text alternatives. No preference selection equals permission.
- Keep private profiles and diagnostics outside public checkout; minimize, redact and review any uploaded data.
- Separate plans from execution; require scoped approvals, preconditions, backup/rollback strategy, postcondition checks, timeouts, audit trail and stop conditions for any change workflow. Ask about autonomy during onboarding, recommend opening a local checkout as a project/workspace, and review relevant drivers before actual optimization. Security-critical and irreversible changes require special handling; this snapshot has no enabled mutation executor. A disabled Windows pointer-speed pilot implements the development lifecycle and connected proposal contract; it does not extend the supported route effects or establish independent enforcement. See [SUPERVISED.md](SUPERVISED.md).

## Architecture and stages

1. Indexed instruction library, reusable guides, catalog and deterministic structural validation (initial snapshot).
2. Read-only Windows diagnostics with real-machine regression tests, data minimization and clear missing-data states (initial inventory helper is experimental).
3. Small typed, allowlisted reversible actions, policy enforcement independent of the model, supervised execution and tested rollback. No arbitrary elevated shell.
4. Application/game adapters, repeated controlled benchmarks and multiobjective selection; no injecting into or modifying protected game processes. Use permission-verified official configuration interfaces and documented user preference files; prefer menu-equivalent graphics/audio settings, require exact affirmative support and separate approval for beyond-menu exceptions, and retain a user-operated menu fallback. No generic file-write executor is enabled.
5. Bounded autonomy only after an enforced permission boundary, fault recovery and Windows end-to-end testing. Platform expansion based on demand and evidence.

## Acceptance criteria

A fresh chat can resolve an indexed route from a verified public source without local installation. A local agent never assumes privileges or target machine. Malicious input cannot authorize a mutation or disclosure. Unknown routes, stale lookup rows and invalid paths fail closed. Read-only collectors emit minimal versioned data, no credentials or unique identifiers, and explicit partial failure. Future mutations must be verified, auditable and reversible where claimed. Compare time, model-context consumption, user effort, factual accuracy, measured outcome, risk and rollback reliability against unassisted chat and manual workflows; do not claim improvements without experiments.

## Non-goals of the initial snapshot

No commercial service, GUI, automatic downloads, background monitor, general-purpose autonomous administrator, complete application database, driver updater, firmware tool, production HPC changes or provider-specific guarantee. No runtime enforcement of model behavior is implied by documentation.

## Remote access and lifecycle increment

Separate controller and destination. The fixed operator-run Linux SSH diagnostic pilot uses existing authenticated transport and native destination commands without a resident agent or repository deployment. Other SSH, RDP and hypervisor consoles are documented operator-controlled workflows; only existing eligible client-native Windows UI settings may be applied in a verified personal/lab guest session. No general SSH executor, production mutation, hypervisor management or automatic system/service/guest reboot. Remote access does not enlarge permissions. The fixed SSH helper requires explicit access-policy selection for real reads and ordered operator confirmations for VPN, port knocking and SPA individually or in combination. The helper performs one SSH attempt and does not send authorization packets, manage secrets or configure/enforce network gates; server-side AND semantics and expiry are separate acceptance requirements. Application cleanup preserves pre-existing/user-retained games and sessions, and closes task-owned games gracefully after verification when safe. System restart planning records explicit authorization, recovery, effective versions and pre/post-boot comparability.
