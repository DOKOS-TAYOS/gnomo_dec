# User guide

Gnome Deck helps you decide what to change and why, then check whether it worked. Start with an ordinary chat using the public instructions. Explain the problem and your priorities; you need not know which setting is responsible. Say if you prefer a plain-language or technical explanation.

## Choose how much control you want

| Mode | Who acts | Availability in this snapshot |
|---|---|---|
| Consultative | You make changes; assistant guides you | Primary intended mode |
| Supervised | Agent performs specific approved actions | Native authorized read-only diagnostics only; automated writes not implemented |
| Bounded autonomous | Agent acts inside an explicit enforceable policy | Not implemented for changes |

A client may run on a cloud machine rather than yours. If it cannot see your device, ask for manual steps. Do not disable sandboxing or antivirus merely to make a task possible. If a tool needs elevation, ask what it reads or changes and why. You can stop, decline or switch mode at any point.

Use the [capability guide](CAPABILITIES.md) to identify what your particular assistant can actually do and how to proceed when it cannot reach your device. A cloud terminal does not necessarily run on your computer. No extra software or full-access mode is needed for advice.

## Common tasks

- New PC: `#SETUP Configure my Windows PC for work and gaming`.
- Slow system: `#DIAG My computer stutters`.
- Game/application: `#OPTIMIZE Warframe; stable frame times and good graphics` (free-form goal).
- Another device: `#TRANSFER desktop; Steam Deck; Warframe` (three arguments; last is free text).
- Tool: `#SOFTWARE PresentMon` (investigates suitability/security; does not install).
- Learn: `#GUIDE How do I use Gnome Deck?` or a natural language question.

For Linux/SteamOS, see the [diagnostic pilot and manual transfer guide](../knowledge/guides/linux_steamos.md). The optional snapshot is run by you on the intended device; it is not an automatically connected agent. For macOS, see the [native diagnostic pilot](../knowledge/guides/macos.md), including architecture and optional battery status.

## Reuse your preferences

If you want to avoid repeating your goals, keep a [private preference profile](PROFILES.md) locally or as reviewed text. It can describe general preferences, specific applications, devices and combinations of them. Confirm the current target and resolve conflicting preferences before use. You decide whether to save or share it; no profile grants permission to access or change a device. A handheld can have different priorities from a desktop without copying its actual settings.

## Share only necessary information

Hardware model, OS build, application version and selected measurements often suffice. Avoid account identifiers, serials, keys, IPs, file paths and full log dumps. If sharing a screenshot, redact private content. A local report is not sent automatically; an AI client may upload input you give it according to its own data policy.

## Understand results

Ask what a measurement means, whether it is normal for the workload, and how confident the assistant is. For example, high GPU use during gaming is not automatically a fault; a repeated change in frame times is more relevant to smoothness than a single average FPS number. The assistant should distinguish a measurement from a hypothesis and explain how to test the latter. Keep a known-good configuration and record each change.

## Updating and removal

Follow the local bootstrap for approved updates and private-data handling. For chat-only mode, use a trusted reviewed current revision; a manually supplied snapshot may become stale. Removing a local copy does not reverse OS or app changes. Use documented recovery steps for each change.
