# Diagnose and benchmark

Start with the symptom and the decision the user needs to make. Reuse known facts; ask only for missing information that can change the next step (symptom, onset, trigger, relevant versions, workload, expected behavior, recent changes or prior attempts). Do not require a complete inventory or questionnaire before giving useful, appropriately qualified advice.

## Choose the next observation

Select the smallest observation that distinguishes plausible causes. Examples of starting points, not a mandatory checklist:

| Situation | First useful evidence |
|---|---|
| One application is slow or stutters | Reproducible scene or workload, observed symptom and relevant application settings; route to application optimization when tuning becomes the goal |
| The whole system is slow | Whether the symptom persists outside one application; CPU, memory or storage observations during the symptom |
| A crash, freeze or restart | Exact symptom, recent changes and a minimal redacted error message; establish recovery and safety before attempting reproduction |
| Battery, heat or fan concerns | Workload, power conditions and available relevant observations; stop and escalate on safety-critical symptoms |

Begin with user-supplied observations or a version-appropriate native UI. Use the indexed metrics or platform guide only as needed. Prefer an inventory when configuration facts matter and short monitoring when variation over time matters; neither is mandatory. Use the bridge only when its fixed request matches the task, or the documented local collector when its additional parameters are needed. Do not collect the same evidence through several helpers by default. If a necessary observation is unavailable, state what remains uncertain and offer a safe alternative.

If local shell is authorized, verify it is on the target device; prefer native read-only collection. The inventory helper is experimental; never equate inventory to monitoring or hardware health. Distinguish unavailable sensors from zero. When performance comparison is needed, establish a repeatable baseline and correlate relevant utilization, latency, temperatures, clocks, errors and workload; do not diagnose from one metric. Stress testing is separate: identify vendor limits, cooling and monitoring, stop criteria, duration, workload, power conditions, and obtain explicit consent. No automatic stress test in this snapshot. Rank hypotheses, recommend safe discriminating tests, report evidence and uncertainty. Escalate hardware/managed-device or safety-critical issues rather than improvising.

## Optional platform-specific collection

On Linux/SteamOS, use the indexed Linux/SteamOS guide for the operator-run snapshot and interpretation; do not use Windows helpers. The current capability evaluator does not select supervised Linux reads. For Windows, an explicitly authorized local inventory is documented in `tools/windows/README.md`.

For an explicitly authorized Windows inventory, read `tools/windows/README.md`. If Python 3.10+ is already available, prefer `python -m gnome_deck.inventory <explicit-local-snapshot-path>` to transmitting raw inventory; it validates schema 1 and emits numeric counts/capacities plus availability states without input-supplied text. Do not install Python solely for this purpose without the software-security route. Verify target, freshness and collection consent; a valid schema is not proof of authenticity, and missing values are not zero. No automatic transfer or upload. Use this summary for triage only; request additional minimal evidence when necessary.

For an explicitly authorized short Windows performance capture, consult the indexed metrics guide and `tools/windows/README.md`. Agree on workload, sample count, requested delay and whether to query the optional experimental GPU counter. Run `tools/windows/monitor.ps1` on the verified Windows target without elevation or synthetic load. Prefer the compact local summary from `python -m gnome_deck.monitor <explicit-local-trace-path>` when Python is already installed. No background service or upload. Stop or use the manual monitoring alternative when the client cannot enforce the agreed execution bound, collection is unavailable, or the user requests interruption. Distinguish partial samples, not-requested metrics and measured zeros. Report the actual collection span, uncertainty and counter semantics; never equate the maximum GPU counter instance to total GPU usage or conclude hardware health from these readings.

For the operator-mediated assistant bridge, see `docs/ASSISTANT_BRIDGE.md`. Use the documented fixed inventory and baseline monitor requests for Windows, Linux/SteamOS or macOS. These reuse the existing platform collectors and summaries, with a separate local consent per read. The monitor presets use three samples and a one-second delay, with optional sensors disabled. Agree on the workload and use manual collection for other parameters. No direct assistant execution or automatic transfer is enabled.

For short operator-run Linux/SteamOS performance sampling, use the indexed Linux/SteamOS guide. Agree on sample count, delay, workload and optional verified thermal/battery indices before reading. Compare aggregate CPU activity, memory availability and PSI with their documented scope. Keep unrequested and unavailable sensors distinct; battery power is not total power or integrated consumption. Do not run automatic stress, install tools, elevate or enable supervised Linux execution.

For macOS, use the indexed macOS guide for the operator-run snapshot of CPU counts, memory capacity, reported architecture and optional battery status. Verify the actual target and process translation separately. Do not equate reported guest resources with physical hardware, battery charge with energy consumption or total memory with availability. The capability evaluator remains Windows-only for supervised reads; never use Windows/Linux helpers or privileged power tools on macOS.

For short operator-run macOS performance sampling, use the indexed macOS guide. Agree on sample count, delay, workload and optional battery readings. Interpret aggregate Mach CPU activity and vm_stat page categories according to their platform-specific semantics; free pages are not available memory, compressor occupancy is not memory pressure, and charge percentage is not workload energy. Do not use privileged power tools, install software, change settings or enable supervised macOS execution.
