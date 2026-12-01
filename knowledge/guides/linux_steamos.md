# Linux and SteamOS diagnostic baseline

This pilot supports a small, read-only snapshot of a Linux user environment and evidence-led manual tuning advice. Windows-specific helpers remain Windows-only. No Linux writer, automated package management, kernel tuning, service changes, firmware changes, stress test, game capture or production-server administration is supported.

## Establish the target

Confirm the distribution and exact release, kernel, device model, desktop/session or gaming mode, application version and workload. Ask whether the system is physical, a virtual machine, container, WSL or remote host. The helper does not determine that distinction or authenticate the device. It reports the calling environment, not necessarily the machine the user wants to diagnose.

For SteamOS, confirm the actual device rather than inferring Steam Deck from the distribution. A Deck LCD and OLED have different display, memory bandwidth and battery specifications; external displays and other SteamOS devices have their own limits. Verify the actual model and active display/power conditions. [S-DECK-LCD] [S-DECK-OLED]

## Optional minimal snapshot

With Python 3.10+ already available and the trusted repository revision accessible, the operator may run from the repository root:

```text
python3 -m gnome_deck.linux_diagnostics
```

This is an operator-performed read; separately confirm target, authority and consent before collecting or sharing the result. Do not install Python solely for this purpose or elevate permissions. The existing generic assistant capability evaluator remains restricted to supervised Windows reads. Use this Linux pilot manually until its client integration is validated.

The collector reads only fixed paths, `/proc/meminfo` and `/etc/os-release` (fallback to `/usr/lib/os-release` only if the first is absent), and uses standard Python CPU-count and affinity getters. Release data is parsed as text, never sourced or executed. Each file read is capped at 64 KiB; the caller must still enforce a suitable process timeout on the confirmed environment. It does not accept paths or arbitrary command arguments, traverse device trees, collect process lists, read machine IDs, launch commands, use the network or write files/settings. The output has these fixed fields:

| Field | Meaning |
|---|---|
| schema_version | Integer 1 |
| platform | linux |
| distribution | steamos, other_linux or unknown, from the reported distribution ID; not proof of device identity |
| scope | calling_environment |
| logical_cpus_reported | Logical CPU count reported by the runtime, or null |
| logical_cpus_in_affinity | Count in the calling process affinity mask, or null |
| memory_total_bytes | Usable RAM reported by the kernel |
| memory_available_bytes | Kernel estimate of memory available without swapping |
| swap_total_bytes | Reported swap capacity |
| swap_free_bytes | Reported unused swap capacity |
| authorization | none |

The memory fields are positive or nonnegative integer byte counts as appropriate, or null if unavailable. The kernel's kB values are converted by multiplying by 1024. Unknown, malformed, duplicate or inconsistent selected counters are never silently zeroed; zero swap can be a valid observation. The CPU count is not physical core count, CPU utilization or guaranteed CPU capacity. Affinity is not a CPU quota. Memory readings may describe a wider scope than the process's cgroup; do not treat them as container limits, application memory or physical installed RAM. A snapshot is not a measurement of pressure, paging rate or hardware health. [S-LINUX-PROC] [S-LINUX-OSRELEASE] [S-PYTHON-CPU]

The result contains no raw OS-release text, paths, usernames, hostnames, serials or other identifiers. It still represents private device information; review it before sharing and do not save or upload automatically. Exit 2 indicates unsupported platform or invalid CLI arguments. Exit 0 means a snapshot was produced, not that every field is observed. Use the actual UI or a separately approved minimal observation for missing version, graphics, battery or storage details. No automatic fallback installs tools. The parser is linear in the bounded input length; this is not a sandbox against malicious mounts or a hard timing guarantee.

## Transfer a desktop game to SteamOS

Start from the user's existing goals and constraints, not a copied configuration file. Resolve the target-specific profile and retain its applicable hard limits. Confirm game version, compatibility rating for the actual target, native Linux or Proton path, anti-cheat support, display mode, input and accessibility. A compatibility rating is not a guarantee of the user's target frame rate; verify exact game requirements and current compatibility evidence. [S-DECK-COMPAT]

Record a supported baseline. Choose candidate settings only after checking the actual game and SteamOS controls, changing one setting at a time manually with rollback. Compare a repeatable scene with the same power source, resolution, refresh rate, frame cap, warm-up and measurement method. Separate subjective quality, responsiveness, battery and thermal constraints from average FPS. Avoid universal TDP, clock, swap, scheduler or Proton overrides; do not unlock the system partition, alter protected game files or bypass anti-cheat. Do not assume a generic Linux distribution shares SteamOS's update policy.

Reuse the [graphics comparator](../../docs/FRAME_COMPARISON.md) for a verified single stream of normalized frame intervals, or [workload comparator](../../docs/WORKLOAD_COMPARISON.md) for non-graphics applications. The existing PresentMon importer is not a SteamOS capture adapter. Record exact measurement semantics and source release before normalizing anything; an overlay FPS reading is not a frame-interval trace. Prefer existing supported on-device diagnostics and user-performed measurements. If exact menu paths or overlay options cannot be verified for the installed release, request the user's screen or defer them.

## Validation scope

The repository includes synthetic tests and a hosted Linux CI smoke check for the snapshot. See the exact PR head's validation run for results. Hosted Linux is not SteamOS, a physical Steam Deck, a managed workstation or a production server. The first SteamOS acceptance must confirm the documented output on a real device with the ordinary user account, correct scope and no extra installation or permissions. Current SteamOS UI/version-specific steps and hardware-specific metrics remain to be verified at point of use.
