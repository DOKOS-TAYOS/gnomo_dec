# Live workload monitoring and user cooperation

This is a bounded diagnostic workflow, not an unattended monitoring service or a game automation tool. Use it when an issue occurs during actual gameplay, rendering, compiling, office work or another representative task. Idle metrics are useful as a baseline but cannot substitute for measurements during the symptom.

## Before the session

1. Confirm the goal, device/account, actual local access and relevant driver/app versions. Follow the capability preflight and the system diagnosis route for each approved collection. Agree on metrics, duration, sample count, interval, output location, stop control, privacy and expected user workload. No installation, stress test, screenshot observation or raw transfer is implied.
2. Ask the user to perform normal activity themselves: for example, play a familiar mission for two minutes and note roughly when stutters occur. For an exploratory run, use natural activity; for a measured comparison, choose a repeatable scene/workload, warm-up, fixed conditions and repeated baseline/candidate trials. Do not mix idle, loading and active play without labeling them.
3. Reuse an existing appropriate monitor. On Windows use `tools/windows/monitor.ps1` for aggregate CPU, available memory, disk transfer and optional experimental GPU-engine maximum. It does not measure FPS, frame times, temperature or total GPU load. For frame data use an already available, separately authorized compatible capture tool and the documented [frame comparison workflow](FRAME_COMPARISON.md); do not install or inject anything into a protected game. On Linux/SteamOS and macOS use the indexed operator-run monitors within their documented limits.

## Concurrent capture

Prefer a client-managed asynchronous terminal session or a separate visible terminal that leaves the user's controls free. Use only the approved collector, no synthetic workload, with a hard caller timeout, a known stop control and a private output file. Track the exact session/process handle; never terminate an unrelated process or start a persistent background service. If the client cannot keep a bounded session alive and stop it reliably, let the user run the collector in a terminal and interrupt with Ctrl+C, or use a shorter supported capture. Do not promise that a chat can continue running after it is closed.

Example from the verified Windows checkout, using a PowerShell terminal dedicated to this capture. The user can play in another window while it runs. The optional Python launcher uses the fixed repository collector with a required subprocess timeout and validates the complete numeric result before emitting it. It does not create a service, change PowerShell execution policy or acquire permission. The client must still manage the terminal, ensure the user can stop it, and verify termination; a forcibly killed parent or a provider stall is not proof of child/provider cleanup. Agree on a private temp file and keep its location local. The 30 samples and four-second delay are illustrative (116 seconds of requested sleeps plus provider time; the example uses a 180-second subprocess deadline). The following commands are an example, not a physical-device acceptance result.

```powershell
$trace = Join-Path $env:TEMP ('gnome-deck-' + [guid]::NewGuid().ToString() + '.json')
& .\.venv\Scripts\python.exe -m gnome_deck.live_monitor --samples 30 --interval-seconds 4 --gpu --timeout-seconds 180 --raw |
    Set-Content -LiteralPath $trace -Encoding UTF8
if ($LASTEXITCODE -ne 0) { throw 'Capture did not complete successfully.' }
```

Without `--raw`, the launcher emits only the existing compact summary. Use raw output only with explicit local storage consent; do not stream it to a remote assistant. If Python is unavailable, the original PowerShell collector remains usable with the separately enforced caller timeout. Announce readiness and capture start to the user; use a stopwatch or approximate elapsed offsets for user-reported events. Ask for the relevant events only (e.g. loading at 20 s, stutter at 45 s). Do not log keystrokes, chat, arbitrary screen content or personal information. A screenshot or client-native screen observation is optional and separately scoped; prefer sparse targeted observations and never take over focus during the workload. Do not treat a human-reported offset or sequential CIM provider samples as synchronized frame-level measurements.

After the collector completes successfully, analyze the private file locally with the verified project interpreter (see [bootstrap](../BOOTSTRAP.md#local-python-environment)):

```powershell
.\.venv\Scripts\python.exe -m gnome_deck.monitor $trace
.\.venv\Scripts\python.exe -m gnome_deck.monitor $trace --event-ms 20000 --event-ms 45000
```

The optional flag accepts up to eight distinct approximate nonnegative elapsed millisecond offsets within the captured range and returns the actual sample at/before and the first sample after each marker, or null where absent. This is a limited numerical bracket, not interpolation or proof of causation. An incomplete/invalid trace must not be treated as a successful run. On interruption, deadline, provider failure or user stop, end the owned collector, confirm it ended, and report missing evidence; do not silently repeat. The current collector writes a complete trace at the end, not a recoverable live stream. Preserve a trace only with consent in a private location outside the checkout; otherwise remove the exact task-owned temporary file after local analysis. Send only the reviewed compact summary and relevant event context, never automatically upload the file.

## Visibility and blocked interactions

Keep the user in control of gameplay. If an interaction requires a held button, drag, unusual input, a game menu, exclusive focus or a physical action that the client cannot perform reliably, inspect available supported input methods once and promptly request the exact user action. Explain what to do and how to confirm it worked. Re-observe the current state after the handoff; avoid retry loops, input injection, anti-cheat workarounds or interrupting the user's activity.

Offer windowed or borderless mode only when supported and acceptable to the user. For performance experiments, fullscreen mode, resolution, refresh rate, focus, overlays and screen observation can alter the rendering path or add overhead. Record those conditions and keep them matched across trials. If exclusive fullscreen is part of the target workload, preserve it and use another display, a supported activity indicator, or check in after the capture. Do not change settings mid-trial; restore a temporary display change after the session if it was authorized.

For a compatible current ChatGPT/Codex desktop client, an optional pet or Mini controls can make progress and requests for input visible while using another application. As verified on 2026-12-14 in the [official Pets guide](https://learn.chatgpt.com/docs/pets) [S-OPENAI-PETS], open Settings > Pets, select a pet or Mini, then use the command menu's Show pet or `/pet`. The activity tray can show thread status and open the conversation. Windows and macOS defaults differ; recheck the current documentation and actual client/workspace availability. In the interactive Codex CLI, `/pets` opens the picker on supported terminals. This is optional, not a guarantee of visibility over exclusive fullscreen or a view of hidden model reasoning. If unavailable, use the existing chat or another screen. Hide the indicator for a clean benchmark if it could affect measurements.

## Interpretation and efficiency

Use the smallest useful metric set and sampling rate; measure/consider monitoring overhead, especially with GPU counters or screen observation. Start with the existing compact summary; request selected event brackets or raw locally reviewed samples only when they can change the next decision. Keep baseline and candidate workloads comparable, mark missing data and avoid reading the entire trace into the model. Report measured observations, limitations and a focused next test. Stop all owned capture tasks and close only task-owned idle windows after finishing.
