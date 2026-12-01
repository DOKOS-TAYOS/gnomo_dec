# Experimental Windows inventory

`inventory.ps1` collects a local snapshot using CIM; no third-party tool, network request, registry mutation, installation or elevation is required by the script. Its stdout is versioned JSON; sections independently report `ok` or `unavailable`. `ok` with an empty list means no returned objects, not a sensor value of zero. Capacity fields are bytes. Fixed logical volumes are intentionally not identified by drive letter or serial; this is not physical-disk health evidence. The GPU driver listing is not a GPU benchmark.

Run only after inspection, on the user's actual Windows target, with authorization and without changing execution policy. If the script is blocked, stop and use the manual GUI or separately approved safe read-only query; do not bypass protections. Do not upload output automatically. The device model and installed components can still be identifying in combination; review/redact before sharing. Example invocation from the repository root, not run on Windows in this snapshot:

```powershell
.\tools\windows\inventory.ps1
```

Windows testing, localized environments, PowerShell versions, failure handling and privacy review remain required. Do not present this experimental helper as a supported monitoring service or a validated autonomous agent.
