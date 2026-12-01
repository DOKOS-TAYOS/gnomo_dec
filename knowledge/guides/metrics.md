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
