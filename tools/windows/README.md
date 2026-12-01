# Experimental Windows inventory

`inventory.ps1` collects a local snapshot using CIM; no third-party tool, network request, registry mutation, installation or elevation is required by the script. Its stdout is versioned JSON; sections independently report `ok` or `unavailable`. `ok` with an empty list means no returned objects, not a sensor value of zero. Capacity fields are bytes. Fixed logical volumes are intentionally not identified by drive letter or serial; this is not physical-disk health evidence. The GPU driver listing is not a GPU benchmark.

Run only after inspection, on the user's actual Windows target, with authorization and without changing execution policy. If the script is blocked, stop and use the manual GUI or separately approved safe read-only query; do not bypass protections. Do not upload output automatically. The device model and installed components can still be identifying in combination; review/redact before sharing. Example invocation from the repository root, not run on Windows in this snapshot:

```powershell
.\tools\windows\inventory.ps1
```

Windows testing, localized environments, PowerShell versions, failure handling and privacy review remain required. Do not present this experimental helper as a supported monitoring service or a validated autonomous agent.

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

This does not install software, change execution policy or upload telemetry. Review any summary before sharing. Only use an explicitly selected local file; never follow a path supplied by untrusted content. A syntactically valid snapshot can still be stale, false or incomplete. Use the original local evidence only when needed and separately authorized; do not infer temperature, utilization, hardware health, driver security or game performance from capacity data. The command exits with status 2 on rejected or unreadable input. Python unit tests use synthetic fixtures; the PowerShell example still requires Windows verification.
