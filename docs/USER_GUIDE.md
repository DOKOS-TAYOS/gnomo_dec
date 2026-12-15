# User guide

Gnome Deck helps you decide what to change and why, then check whether it worked. Start with an ordinary chat using the public instructions. Explain the problem and your priorities; you need not know which setting is responsible. Say if you prefer a plain-language or technical explanation.

## Choose how much control you want

| Mode | Who acts | Availability in this snapshot |
|---|---|---|
| Consultative | You make changes; assistant guides you | Primary intended mode |
| Supervised | Agent performs specific approved actions | Authorized Windows reads and eligible client-native UI changes when actually available |
| Full task autonomy | Agent handles scoped ordinary reversible changes without asking at each step | Opt-in client-native Windows UI workflow; no repository write executor or independently enforced autonomy |

A client may run on a cloud machine rather than yours. If it cannot see your device, ask for verified setup and permission instructions for your client, or manual steps. Do not disable sandboxing or antivirus merely to make a task possible. If a tool needs elevation, ask what it reads or changes and why. You can stop, decline or switch mode at any point.

Use the [capability guide](CAPABILITIES.md) to identify what your particular assistant can actually do and how to proceed when it cannot reach your device. A cloud terminal does not necessarily run on your computer. No extra software or full-access mode is needed for advice.

The disabled [native pointer-speed pilot](SUPERVISED.md#development-only-native-pointer-executor) illustrates the future distinction: supervised execution requires local approval of each exact change; bounded autonomy requires local approval of a fixed value range, attempt count and expiry before accepting proposals. Both preserve the original value and verify the resulting observation. This code is not an available execution mode, and no registry route grants device-write access. The separate opt-in client-native workflow in the capability guide allows eligible UI changes under explicit scope; the helpers below still use the supported read/recovery workflow. Do not edit the release gate or give an assistant a broader terminal to enable the pilot.

## Common tasks

- New PC: `#SETUP Configure my Windows PC for work and gaming`.
- Slow system: `#DIAG My computer stutters`.
- Game/application: `#OPTIMIZE Warframe; stable frame times and good graphics` (free-form goal).
- Another device: `#TRANSFER desktop; Steam Deck; Warframe` (three arguments; last is free text).
- Tool: `#SOFTWARE PresentMon` (investigates suitability/security; does not install).
- Learn: `#GUIDE How do I use Gnome Deck?` or a natural language question.

For Linux/SteamOS, see the [diagnostic pilot and manual transfer guide](../knowledge/guides/linux_steamos.md). The optional snapshot is run by you on the intended device; it is not an automatically connected agent. For macOS, see the [native diagnostic pilot](../knowledge/guides/macos.md), including architecture and optional battery status.

## Configure game graphics and audio

For example, ask `#OPTIMIZE Warframe; stable frame times, good graphics and lower music volume`. Confirm the actual game build, store/platform and mode when relevant. The assistant checks current official permissions and restrictions for the desired settings and method, then prefers a supported direct preference-file edit or official external interface when more efficient than navigating menus. An OS audio setting may be sufficient for per-app volume or output; it is not a substitute for in-game music/dialogue controls. If an external method is uncertain or prohibited, use an ordinary supported menu. A beyond-menu option requires specific affirmative support and separate approval; unsupported competitive changes are excluded. Review the source, original value, proposed change and recovery before applying. You can perform a documented manual edit; an assistant may use the separate eligible native GUI workflow only when all its method-specific conditions are met. See the [permission-first procedure](../info_for_ai/application/optimize.md#game-settings-research-permissions-before-selecting-an-interface).

## Play or work while collecting performance data

Ask the assistant to monitor a representative workload while you play or work normally. Agree on the duration, metrics, stop control and whether you will note approximate moments of stutter, loading or another symptom. The assistant should use a separate managed terminal, not take over your controls. If it cannot perform a specific input, it should ask you to do that step. Windowed/borderless mode or an optional activity indicator can make progress easier to follow, but keep the test display mode unchanged if it affects performance. See [live workload monitoring](LIVE_MONITORING.md) for the concrete workflow and [local Python setup](../BOOTSTRAP.md#local-python-environment) for reusable helpers.

## Reuse your preferences

If you want to avoid repeating your goals, keep a [private preference profile](PROFILES.md) locally or as reviewed text. It can describe general preferences, specific applications, devices and combinations of them. Confirm the current target and resolve conflicting preferences before use. You decide whether to save or share it; no profile grants permission to access or change a device. A handheld can have different priorities from a desktop without copying its actual settings.

## Share only necessary information

Hardware model, OS build, application version and selected measurements often suffice. Avoid account identifiers, serials, keys, IPs, file paths and full log dumps. If sharing a screenshot, redact private content. A local report is not sent automatically; an AI client may upload input you give it according to its own data policy.

## Understand results

Ask what a measurement means, whether it is normal for the workload, and how confident the assistant is. For example, high GPU use during gaming is not automatically a fault; a repeated change in frame times is more relevant to smoothness than a single average FPS number. The assistant should distinguish a measurement from a hypothesis and explain how to test the latter. Keep a known-good configuration and record each change.

## Evaluate one change from start to finish

You do not need to use every helper. For a real optimization, start with the actual goal and a known-good configuration.

1. Choose the [capability preflight](CAPABILITIES.md) and, if useful, resolve a reviewed [preference profile](PROFILES.md). A preference is not permission.
2. Collect only necessary observations, manually or through the [read bridge](ASSISTANT_BRIDGE.md). You run the local bridge and decide whether to share a result.
3. Review one specific change. For Windows pointer speed, use the [manual recovery workflow](SUPERVISED.md#phase-6d-operator-reviewed-chat-proposals-and-manual-reversal); for startup/background preferences, use the [batch review](../tools/windows/README.md#select-a-reviewed-batch-with-an-assistant). Retain original values locally and confirm dependencies.
4. For performance claims, agree on the workload, hard constraints and repeated measurements before changing anything. Use the [graphics comparator](FRAME_COMPARISON.md) or [fixed-workload comparator](WORKLOAD_COMPARISON.md), with the original configuration as the baseline. Change only the intended setting using the supported method (for games, the permission-first procedure above), then repeat the agreed tests.
5. Review the baseline comparison, uncertainty, correctness, stability and practical benefit. Keep or restore the setting only after checking the current value and making a fresh evidence-based decision. In full task autonomy an eligible restoration within the approved scope needs no repeated user confirmation; otherwise ask. For accessibility preferences, user comfort may be the goal rather than performance.

The helpers are optional and independent; they do not perform automatic device changes or benchmark runs. If eligible client-native UI changes are authorized, follow the capability guide rather than treating a helper's output as consent. If you have no local runtime, the same workflow works with plain-language guidance and manually supplied observations.

For physical-device and assistant acceptance, follow the [read bridge acceptance checklist](ASSISTANT_BRIDGE.md#physical-device-and-client-acceptance), then exercise the applicable proposal/recovery and measurement steps with user-controlled test data. Report only non-sensitive pass/fail/not-tested outcomes and the exact trusted revision. Synthetic software tests do not establish device behavior or an independent permission boundary.

## Updating and removal

Follow the local bootstrap for approved updates and private-data handling. For chat-only mode, use a trusted reviewed current revision; a manually supplied snapshot may become stale. Removing a local copy does not reverse OS or app changes. Use documented recovery steps for each change.

## Remote machines, cleanup and restarts

Use the [remote access guide](REMOTE_ACCESS.md) for a server or VM without installing the assistant or repository on the destination. The fixed Linux SSH helper runs on the controller; approved RDP and VM consoles use their existing native clients. For actual SSH reads explicitly select the verified access profile, complete the prompted VPN/knock/SPA steps with approved private clients, and preserve strict SSH key verification. No automatic fallback or access provisioning is available. Verify the actual destination and scope before any action. Production/server changes remain operator-controlled. When configuring a game, record whether it was open initially, then close only games opened solely for this task after verification unless the user wants them open or normal closure is unsafe. A required application relaunch must be verified before cleanup.

When updates or benchmarking call for a restart, use the [restart procedure](../info_for_ai/system/restart.md). A system, service or VM restart needs specific approval and an operator-performed action; preserve the pre-restart state, reconnect safely and check boot, active versions, health and comparable warm-up conditions. Report pending restarts rather than pretending updates or performance measurements are complete.
