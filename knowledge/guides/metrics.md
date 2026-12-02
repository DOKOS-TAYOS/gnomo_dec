# Performance measurements and interpretation

Start with a question and baseline, not a dashboard of every sensor. Record device/app/driver versions, workload/scene, power state, resolution, duration, measurement tool and sampling conditions. Repeat comparable trials and report spread; do not claim a gain within measurement variability. Distinguish measurements, inferred bottlenecks and unknowns.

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

Use native Task Manager and existing vendor monitoring first; optional sensors may require elevated drivers and security review. [S-CIM] [S-LHM] Stress tests need explicit consent, bounded time, monitoring and hardware-specific stop criteria. Never claim hardware safety from a successful short test alone.

## Short local performance captures

The optional Windows monitor samples formatted WMI counters instead of starting synthetic workloads. The provider calculates the counters; readings may have different measurement windows and are not simultaneous. The aggregate processor counter is not per-core saturation. Available memory includes memory that can be made available to applications; a low value alone does not establish paging or a bottleneck. The aggregate physical-disk byte rate is observed transfer throughput, not maximum capability, latency or disk utilization. [S-PERF-WMI] [S-PERF-CPU] [S-PERF-MEM] [S-PERF-DISK]

If explicitly requested, the experimental GPU field reports the largest value among returned GPU Engine counter instances, not total utilization of an adapter, a sum across processes or a trustworthy estimate of overall GPU load. A zero from an unsupported or unreliable provider can be misleading; corroborate with the relevant Task Manager view or an already available vendor tool. [S-PERF-GPU] [S-PERF-GPU-WMI]

The summary reports min, arithmetic mean and max across available samples, not time-weighted averages, continuous peaks, or confidence intervals. Compare the number of observed samples and measured collection span between runs. Keep unavailable values unknown. See `tools/windows/README.md` for the precise schema and usage. Record workload and context separately; do not automatically share raw observations.

## Non-graphics application workloads

Compare the same useful work and independently verify completion and correctness for every repeat. Record elapsed wall-clock time, completed units, measurement scope and conditions. Throughput is completed units divided by elapsed time, not an abstract productivity score. Energy is integrated consumption over the same measurement boundary (1 Wh = 3600 J), not instantaneous power. Peak working set, peak committed memory and sampled system memory availability are distinct metrics. Define quality separately using a consistent task-specific rubric. Do not impute unknown measurements or compare different scopes. The optional [fixed-workload comparison contract](../../docs/WORKLOAD_COMPARISON.md) defines supported units, hard constraints and the observed Pareto frontier. Report variability and evidence limits before claiming a benefit.

On Linux/SteamOS, the indexed [Linux/SteamOS guide](linux_steamos.md) describes the optional temporal monitor. Its aggregate CPU tick ratio excludes idle, I/O wait and steal from active time. Memory PSI some avg10 measures recent stall time, not RAM utilization. [S-LINUX-CPU] [S-LINUX-PSI] Optional thermal zones and battery readings require verified sensor identity; no automatic health or energy-consumption claim follows from them. [S-LINUX-THERMAL] [S-LINUX-POWER]

On macOS, the indexed [macOS guide](macos.md) describes the native short monitor. Its CPU ratio uses aggregate Mach user/system/nice tick deltas, and vm_stat reports memory categories in pages converted with the reported page size. Free pages are not the Linux available-memory estimate; compressor occupancy is not a pressure percentage. [S-MAC-HOST-INFO] [S-MAC-VM-COUNTERS] [S-MAC-VM-STAT] The optional battery summary measures reported charge and source observations only; no physical energy or temperature is inferred.

## Presenting a measured optimization

For the optional offline comparators, use the [baseline comparison contract](../../docs/WORKLOAD_COMPARISON.md#interpreting-changes-against-the-baseline) as the reference for result semantics. The same presentation can be used with reviewed manual observations when the user has no local analysis tools. Do not treat an input report or its provenance claims as independently verified evidence.

Start with the user's goal, workload and the known-good baseline. State whether the baseline and proposed configurations are eligible. Explain exclusion reasons in terms the user understands: missing measurements, unconfirmed comparability, failed or unknown screening, incomplete or incorrect work, missing quality or a hard limit not met. An excluded candidate is not necessarily slow or unsafe; it is not eligible for the observed ranking. An excluded baseline prevents a before/after improvement claim even if other candidates form a frontier. If no candidate is eligible, report the missing or failing conditions instead of choosing a winner.

For eligible candidates, present only relevant metrics, with units, direction, median and observed min–max range. Show the number of usable trials and distinguish a single subjective quality rating from repeated measurements. Use the comparator's exact-order relation fields rather than recomputing eligibility, dominance or direction from rounded values. For example, a negative elapsed-time delta is favorable, whereas a negative throughput delta is unfavorable. A rounded zero delta need not mean equality. A hard threshold is not a soft preference; do not silently relax it to obtain a recommendation.

Explain the observed frontier as the set of measured, eligible alternatives for which no other eligible measured option improves at least one objective without worsening another. Ties remain possible. Describe compromises in the user's priorities; do not assign arbitrary weights, merge metrics with unlike units, equate frontier membership with a proven benefit, or select a global optimum. Overlapping or touching observed ranges make a benefit uncertain; separated ranges remain descriptive, not a significance or causality test.

### Illustrative fixed-workload result

The numbers below are constructed examples, not observations of a real application or device. Suppose the same work has three correct repetitions per eligible configuration, comparable conditions, passed screening and no hard metric thresholds. Both elapsed time and energy are minimized. The fourth configuration lacks a required trial.

| Configuration | Time median (min–max), s | Energy median (min–max), J | Interpretation |
|---|---:|---:|---|
| 1: baseline | 2.1 (2.0–2.2) | 3.1 (3.0–3.2) | Reference |
| 2 | 1.9 (1.8–2.0) | 2.9 (2.8–3.0) | Better medians; ranges touch the baseline |
| 3 | 1.7 (1.6–1.8) | 3.9 (3.8–4.0) | Faster but higher energy; observed ranges separated from baseline |
| 4 | Not ranked | Not ranked | Missing trial |

The observed median frontier consists of configurations 2 and 3. Configuration 2 is a candidate for both goals, but its apparent improvement is not established beyond the observed variation. Configuration 3 trades energy for speed. The user can favor speed or energy efficiency, retain the baseline, or choose another controlled measurement if that would resolve an important uncertainty. No automatic keep/revert decision follows. In an actual experiment, preserve the original values and private mapping to settings; independently review constraints, confirm the current configuration and use the supported manual recovery procedure when restoring it.

For graphics, apply the same interpretation to FPS (higher is better), p95 frame interval (lower is better) and optionally user-rated quality (higher is better). Do not label p95 as 1% low FPS. A shorter report is sufficient for a simple decision; a table or plot of observed ranges is useful when there are several comparable alternatives. Never plot missing values as zeros or label observed ranges as confidence intervals.
