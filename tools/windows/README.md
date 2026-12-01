# Read-only Windows diagnostics

## Inventory

`inventory.ps1` collects a local snapshot using CIM; no third-party tool, network request, registry mutation, installation or elevation is required by the script. Its stdout is versioned JSON; sections independently report `ok` or `unavailable`. `ok` with an empty list means no returned objects, not a sensor value of zero. Capacity fields are bytes. Fixed logical volumes are intentionally not identified by drive letter or serial; this is not physical-disk health evidence. The GPU driver listing is not a GPU benchmark.

Run only after inspection, on the user's actual Windows target, with authorization and without changing execution policy. If the script is blocked, stop and use the manual GUI or separately approved safe read-only query; do not bypass protections. Do not upload output automatically. The device model and installed components can still be identifying in combination; review/redact before sharing. Example invocation from the repository root:

```powershell
.\tools\windows\inventory.ps1
```

The inventory collector passed a hosted Windows smoke test in PR #1; testing on physical devices, localized environments and standard user accounts remains required. Do not present this experimental helper as a supported monitoring service or a validated autonomous agent.

## Validate and minimize a snapshot locally

With Python 3.10+ already available, the optional standard-library validator accepts schema 1 only, with a 1 MiB input limit and UTF-8 (including BOM). It rejects duplicate keys, unexpected fields, wrong types and impossible free-space values. It reports section states (`observed`, `empty`, `unavailable`), CPU core/thread counts, physical memory and summed fixed logical-volume capacities in bytes. An unknown total is `null`, not zero. The summary deliberately omits input-supplied strings, timestamps, model names and error details; it is still device-derived data, not anonymous or proof of authenticity.

Example, from the repository root, after explicit consent to collect and save a local snapshot:

```powershell
$snapshot = Join-Path $env:TEMP ('gnome-deck-' + [guid]::NewGuid().ToString() + '.json')
try {
    .\tools\windows\inventory.ps1 | Set-Content -LiteralPath $snapshot -Encoding UTF8
    python -m gnome_deck.inventory $snapshot
} finally {
    Remove-Item -LiteralPath $snapshot -ErrorAction SilentlyContinue
}
```

This does not install software, change execution policy or upload telemetry. Review any summary before sharing. Only use an explicitly selected local file; never follow a path supplied by untrusted content. A syntactically valid snapshot can still be stale, false or incomplete. Use the original local evidence only when needed and separately authorized; do not infer temperature, utilization, hardware health, driver security or game performance from capacity data. The command exits with status 2 on rejected or unreadable input. Python unit tests use synthetic fixtures; the collector and summary command passed the PR #1 Windows smoke test.

## Short performance capture

`monitor.ps1` uses built-in formatted WMI/CIM counters without third-party packages, changes to settings, synthetic stress, automatic elevation, remote connections or persistent background tasks. Collect only after specific consent on the target Windows device; the output is still private device-derived data.

From the repository root, a default capture requests six samples with a two-second sleep between sample groups. Allowed values: `-SampleCount 1..30`, `-IntervalSeconds 1..10`; use `-IncludeGpu` only if relevant. Without Python, inspect the numeric JSON locally:

```powershell
.\tools\windows\monitor.ps1 -SampleCount 6 -IntervalSeconds 2
```

With Python 3.10+ already available and explicit permission to create a temporary file:

```powershell
$trace = Join-Path $env:TEMP ('gnome-deck-monitor-' + [guid]::NewGuid().ToString() + '.json')
try {
    .\tools\windows\monitor.ps1 -SampleCount 6 -IntervalSeconds 2 | Set-Content -LiteralPath $trace -Encoding UTF8
    python -m gnome_deck.monitor $trace
    if ($LASTEXITCODE -ne 0) { throw 'Trace validation failed.' }
} finally {
    Remove-Item -LiteralPath $trace -ErrorAction SilentlyContinue
}
```

Use the shortest useful capture and agree on a caller-enforced timeout before agent execution. Ctrl+C interrupts an interactive capture. The collector bounds the number of queries and requests five-second CIM operation timeouts; actual wall time can exceed the requested delays and CIM timeouts are not a hard process deadline. Do not retry indefinitely or run unattended if a provider stalls. The script does not change execution policy.

### Numeric trace schema 1

| Field in each sample | Interpretation |
|---|---|
| `elapsed_ms` | Monotonic milliseconds since capture start, at completion of this sample group |
| `cpu_percent` | Aggregate Processor _Total busy-time percentage |
| `memory_available_bytes` | Available memory in bytes |
| `disk_bytes_per_second` | PhysicalDisk _Total observed read plus write transfer rate |
| `gpu_max_instance_percent` | Optional experimental maximum reported GPU Engine counter instance; not total GPU utilization |

Top-level fields are `schema_version`, `requested_samples`, `interval_seconds`, `gpu_requested` and `samples`. Null denotes an unavailable, invalid or unrequested reading; the summary distinguishes `not_requested`, `unavailable`, `partial` and `observed`. A returned zero is a reading, not proof that a device is idle. No process names, PIDs, serials, counter instance names, raw error messages or absolute timestamps are exported.

CIM counters are provider-calculated and queried sequentially; do not infer synchronized measurements or exact provider sampling windows. The optional GPU value may be incomplete or unreliable even when numeric. Compare with native/vendor telemetry on the actual device. Temperatures, clocks, power, disk latency, per-core saturation and frame times are not measured by this script.

The Python summarizer rejects extra fields, duplicate keys, invalid ranges, inconsistent sample counts, non-increasing elapsed times and input over 64 KiB. It emits only sample count, configured delay, elapsed time, sample span and per-metric observation counts/minimum/arithmetic mean/maximum; unavailable statistics remain null. It does not claim statistical significance, estimate time-weighted means or diagnose a bottleneck. Exit status 2 indicates invalid or unreadable input. Review before sharing. Unit tests use synthetic data, and CI includes a hosted Windows smoke test; physical hardware and GPU accuracy require separate verification.

## Read and verify a real setting: mouse pointer speed

With Python 3.10+ already available, the optional module uses the documented Windows SystemParametersInfoW getter for the calling session. It loads the system DLL from the Windows system directory and exposes no setter, shell command or registry editing interface. Do not install Python solely for this purpose without the software-security review. Confirm the target and current interactive user session, then obtain explicit read-only consent. Do not run as administrator, a service or in a different user's session merely to obtain a reading.

From the repository root:

```text
python -m gnome_deck.windows_settings read
python -m gnome_deck.windows_settings plan 12
python -m gnome_deck.windows_settings verify 12
```

12 is illustrative, not a recommended speed. The plan preserves the observed original value as the rollback reference and grants no authorization. Review the consequences, retain the original value locally with consent, and reread before any manual change to detect stale advice. The user performs the change in Windows Settings using the indexed Windows setup guide; run verify afterwards with separate or explicitly scoped collection consent. To undo, the user restores the recorded original value and verifies it in the same session. If the setting is unavailable, the value does not match or the target/session is uncertain, stop rather than guessing or automatically writing. Exit 2 means invalid/unavailable input or reading; exit 3 means the observed value differs from the expected one. A match is not proof of causation, persistence or improved usability. No identifiers are collected and no telemetry is uploaded.

The adapter does not independently authenticate the user, check device ownership or prove that a shell runs in the intended desktop session. CI tests the native getter in its hosted Windows session, not a user's physical desktop. No real setting is changed during CI.
