# Performance measurements and interpretation

Start with the user's question and the smallest observation that addresses it, not a dashboard of every sensor. For a measured comparison, establish a baseline and record relevant device/app/driver versions, workload, power state, resolution, duration, measurement tool and sampling conditions. Repeat comparable trials and report spread; do not claim a reliable gain within measurement variability. Distinguish measurements, inferred bottlenecks and unknowns.

| Metric | Meaning / common caveat |
|---|---|
| CPU utilization (%) | Fraction of available processor time; aggregate can hide saturated cores. High use alone is not a fault. |
| GPU utilization (%) | Busy time as reported by a specific engine/tool; high graphics load can be expected. Compare with clocks, limits and frame times. |
| Memory (bytes, GiB) | Used capacity; caching is not automatically a problem. Look for paging, pressure and workload. |
| Frame time (ms) | Duration between a defined class of frames; lower and steadier usually means smoother rendering. State metric definition. |
| FPS | Frames per second; average FPS is not the same as smoothness. Use repeated frame-time measurements and percentiles. |
| Power (W) / energy (Wh) | Power is rate; energy accumulates over time. Do not mix units. |
| Temperature (°C) | Compare exact sensor and hardware-specific limits under the same workload; missing/incorrect sensor values are unknown, not zero. |
| Storage | Capacity, throughput and latency are different; use workload-specific tests, avoid destructive write benchmarks. |

For valid frame intervals from one consistent stream, throughput is 1000 divided by mean interval in ms; do not average instantaneous FPS values to estimate throughput. Compare median and upper percentiles of frame time, with definitions and sample counts. Frame generation, dropped frames, capture method, caps and mixed processes can change interpretation. PresentMon is a candidate for per-frame capture, not a required dependency. [S-PRESENTMON]

Use existing relevant native monitoring first, such as Windows Task Manager or macOS Activity Monitor. Optional sensors may require elevated drivers and security review. [S-CIM] [S-LHM] Stress tests need explicit consent, bounded time, monitoring and hardware-specific stop criteria. Never claim hardware safety from a successful short test alone.

## Short local performance captures

The optional Windows monitor samples formatted WMI counters instead of starting synthetic workloads. The provider calculates the counters; readings may have different measurement windows and are not simultaneous. The aggregate processor counter is not per-core saturation. Available memory includes memory that can be made available to applications; a low value alone does not establish paging or a bottleneck. The aggregate physical-disk byte rate is observed transfer throughput, not maximum capability, latency or disk utilization. [S-PERF-WMI] [S-PERF-CPU] [S-PERF-MEM] [S-PERF-DISK]

If explicitly requested, the experimental GPU field reports the largest value among returned GPU Engine counter instances, not total utilization of an adapter, a sum across processes or a trustworthy estimate of overall GPU load. A zero from an unsupported or unreliable provider can be misleading; corroborate with the relevant Task Manager view or an already available vendor tool. [S-PERF-GPU] [S-PERF-GPU-WMI]

The summary reports min, arithmetic mean and max across available samples, not time-weighted averages, continuous peaks, or confidence intervals. Compare the number of observed samples and measured collection span between runs. Keep unavailable values unknown. See `tools/windows/README.md` for the precise schema and usage. Record workload and context separately; do not automatically share raw observations.

## Live workload context

Use the bounded workflow in `docs/LIVE_MONITORING.md` for real play or work. User-reported event offsets can be matched to the nearest sample before/at and after an event with the optional Windows summary flag. Sampling gaps and sequential provider windows limit temporal precision; a coincident metric is not a cause, and short stutters can occur entirely between samples. Record overlays, capture overhead, display mode, focus and other workload changes; keep those conditions matched in repeated comparisons. Do not infer frame times from CPU/GPU utilization.

## Non-graphics application workloads

Compare the same useful work and independently verify completion and correctness for every repeat. Record elapsed wall-clock time, completed units, measurement scope and conditions. Throughput is completed units divided by elapsed time, not an abstract productivity score. Energy is integrated consumption over the same measurement boundary (1 Wh = 3600 J), not instantaneous power. Peak working set, peak committed memory and sampled system memory availability are distinct metrics. Define quality separately using a consistent task-specific rubric. Do not impute unknown measurements or compare different scopes. The optional [fixed-workload comparison contract](../../docs/WORKLOAD_COMPARISON.md) defines supported units, hard constraints and the observed Pareto frontier. Report variability and evidence limits before claiming a benefit.

On Linux/SteamOS, the indexed [Linux/SteamOS guide](linux_steamos.md) describes the optional temporal monitor. Its aggregate CPU tick ratio excludes idle, I/O wait and steal from active time. Memory PSI some avg10 measures recent stall time, not RAM utilization. [S-LINUX-CPU] [S-LINUX-PSI] Optional thermal zones and battery readings require verified sensor identity; no automatic health or energy-consumption claim follows from them. [S-LINUX-THERMAL] [S-LINUX-POWER]

On macOS, the indexed [macOS guide](macos.md) describes the native short monitor. Its CPU ratio uses aggregate Mach user/system/nice tick deltas, and vm_stat reports memory categories in pages converted with the reported page size. Free pages are not the Linux available-memory estimate; compressor occupancy is not a pressure percentage. [S-MAC-HOST-INFO] [S-MAC-VM-COUNTERS] [S-MAC-VM-STAT] The optional battery summary measures reported charge and source observations only; no physical energy or temperature is inferred.

## Presenting a measured optimization

State the goal, comparable workload, baseline and candidate eligibility. Explain missing or failed evidence, screening and hard limits; never rank an excluded candidate or claim improvement against an excluded baseline. Present relevant objectives with units, direction, medians, observed ranges and usable trial counts. Treat single subjective quality ratings separately. Follow the [common baseline contract](../../docs/WORKLOAD_COMPARISON.md#interpreting-changes-against-the-baseline) and [graphics-specific semantics](../../docs/FRAME_COMPARISON.md#baseline-comparison) rather than recalculating exact relations from rounded output.

Describe nondominated measured alternatives according to the user's priorities; do not invent weights, combine unlike units, relax hard limits or force a winner. Overlapping or touching ranges warrant uncertainty, and separated ranges do not establish significance or causality. Report a brief conditional conclusion when evidence is limited. Never plot missing values as zeros or label observed ranges as confidence intervals. The same presentation can be used for reviewed manual observations without optional comparators. No automatic keep/revert decision follows.
