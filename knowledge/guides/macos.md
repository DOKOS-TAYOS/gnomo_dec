# macOS diagnostic baseline

The operator-run pilot collects a minimal snapshot of the calling macOS environment on Intel and Apple silicon. It uses Python 3.10+ already available and native read-only interfaces. It does not install software, change settings, request elevation, identify a physical device, run a benchmark or establish a connection between an assistant and the user's Mac.

## Confirm the target and collect

For advice, request only the Mac model, macOS/app version or architecture facts relevant to the question; use `docs/CAPABILITIES.md` when architecture affects compatibility. Before optional collection, confirm the actual execution environment (physical Mac, VM or remote host), relevant user authority and consent. Use existing user observations or the native UI when sufficient. The helper does not establish identity or collect these facts automatically. In particular, a reported x86_64 environment may be a translated process on Apple silicon. Do not equate the architecture of the collector with that of the application being diagnosed.

From the trusted repository root, the operator can run:

```text
python3 -m gnome_deck.macos_diagnostics
```

With separate consent for battery information, add the optional flag:

```text
python3 -m gnome_deck.macos_diagnostics --battery
```

The commands are subject to acceptance on the exact CI revision and actual device. Do not install Python or Rosetta merely for this diagnostic. Use the existing system UI if the helper is unavailable. The generic assistant capability evaluator remains Windows-only for supervised reads; use this pilot manually. Review the numeric output before sharing; do not save or transmit automatically. A caller must enforce an independent process timeout. Exit 2 means invalid arguments, unsupported platform or interruption; exit 0 does not imply all fields are observed.

## Output and measurement semantics

Schema version 1 includes platform macos, scope calling_environment, authorization none, and the following fields:

| Field | Meaning |
|---|---|
| machine_reported | arm64, x86_64 or unknown, restricted classification of the uname machine field |
| architecture | apple_silicon, intel or unknown, classification of the execution environment |
| rosetta_translated | true, false or null (unknown), for the collector process only |
| logical_cpus_reported | Positive logical CPU count reported by hw.logicalcpu, or null |
| physical_cpus_reported | Positive physical CPU count reported by hw.physicalcpu, or null |
| memory_total_bytes | Physical memory capacity reported by hw.memsize, positive integer bytes or null |
| battery_requested | Whether battery collection was explicitly selected |
| power_source | ac, battery or null, from a recognized native power-source header |
| battery_percent | Integer 0–100 from a single recognized present internal battery, or null |

The collector uses the system libSystem sysctlbyname function via the standard library ctypes. It reads only four fixed typed keys with a null new-value pointer and zero new-value length. Apple's XNU interface defines CPU counts as 32-bit and memory bytes as 64-bit, and CPU counts refer to the current power-management mode. [S-MAC-XNU] Invalid returned lengths, unsupported reads and inconsistent counts are not treated as zeros. These are capacity counts, not utilization, performance/efficiency core counts or a scheduler guarantee. The memory reading is not available or free RAM, memory pressure, or GPU VRAM. A VM can report guest resources.

The translation flag is read in the collector's own process, not in a separate sysctl subprocess. Apple's documented detection treats ENOENT on sysctl.proc_translated as native; other errors remain unknown. [S-MAC-ROSETTA] A translated x86_64 environment is classified as Apple silicon; native x86_64 as Intel. A reported arm64 environment without contradictory evidence is classified as Apple silicon. Unknown or contradictory results require independent review. This does not attest physical hardware or establish another application's execution mode.

When explicitly requested, the only spawned native command is /usr/bin/pmset -g batt, with fixed arguments, no shell, a restricted locale/environment, a five-second subprocess timeout and discarded stderr. Apple's manual describes it as a snapshot of power-source state, including batteries and UPSs. [S-MAC-PMSET] The parser accepts at most 16 KiB of captured UTF-8 output (checked after the trusted subprocess returns, not a hard stdout allocation cap). It recognizes a narrow English text format with a standard AC/battery header and at most one InternalBattery row, a numeric percentage and explicit present: true suffix. Other formats, multiple internal batteries, UPS or accessory percentages, missing presence, or unavailable data are not interpreted as an internal battery. The source and percentage may be independently unknown. A measured zero is distinct from unknown. The command can return private labels/IDs in raw text; the helper emits only fixed categories and numeric fields, never raw output or identifiers. The parser is linear in accepted input size. No inference about battery health, charging state, runtime, power in watts or energy consumption is made. Verify the installed release and actual UI before interpreting a reading. The narrow parser may reject legitimate outputs from other releases.

## Evidence-led manual diagnosis and transfer

Use the native Activity Monitor CPU, Memory and Energy views for workload-specific observation. Interpret memory pressure separately from RAM capacity and do not infer wattage or joules from an energy-impact score. Check the actual version's Battery settings/status for charge and condition; use the official links in the source registry at point of use. Direct access to the Apple Support memory and battery guides was rate-limited during preparation; exact UI labels have not been independently verified here. [S-MAC-MEMORY-UI] [S-MAC-BATTERY-UI]

For application transfer, preserve goals and constraints, not incompatible configuration files. Confirm the application supports the installed macOS release and architecture, and verify whether it runs natively or under translation. Check actual display, power, GPU and memory requirements. Use the existing private preference profiles and offline workload/graphics comparators with separately verified measurements. Do not equate Apple unified memory with dedicated GPU VRAM, assume a Windows game runs on macOS, or treat synthetic/VM performance as physical Mac performance. Never disable Gatekeeper, SIP, FileVault, managed protections or other security controls to make a workflow work. All setting changes remain manual, reversible and separately reviewed.

## Validation scope

Synthetic tests cover fixed getter arguments and returned sizes, architecture/translation classification, malformed and ambiguous battery output, missing values and privacy. The macOS CI matrix uses standard hosted macOS 15 arm64 and Intel labels, whose availability and usage terms are documented by GitHub. [S-MAC-CI] Check the actual job conclusions and logs. Hosted machines are not physical MacBook acceptance; the battery may be unavailable, and a native ARM runner does not establish real Rosetta behavior. The optional battery command can be tested for safe handling of missing hardware, not battery accuracy. Physical acceptance, translated Python execution, hardware sensors, supervised execution and automatic writes remain outside the pilot.


## Short performance sampling

After verifying the actual target, agree on the workload, number of samples (1–30), sleep interval (1–10 seconds) and whether battery collection is needed. With Python already available, run the reviewed helper from the trusted repository root as the ordinary user:

```text
python3 -m gnome_deck.macos_monitor --samples 6 --interval 2
```

Add `--battery` only with separate consent for battery readings. The helper does not launch a workload, use privileged power/thermal tools, change settings, persist data or transmit output. Each iteration sleeps once and then reads sequentially; actual elapsed time includes read overhead and is not guaranteed to equal sample count times interval. The fixed native subprocesses each have a five-second timeout; the caller must enforce a separate overall process timeout, and the operator can interrupt. Do not retry with elevated privileges if a metric is missing.

| Metric | Interpretation |
|---|---|
| cpu_active_percent | Aggregate user, system and nice CPU ticks as a percentage of all four CPU-state tick deltas |
| memory_free_pages_bytes | vm_stat Pages free multiplied by the reported page size; not all reclaimable or available memory |
| memory_wired_bytes | vm_stat Pages wired down multiplied by page size; nonpageable memory |
| memory_compressor_bytes | vm_stat Pages occupied by compressor multiplied by page size; physical storage occupied by compressed data, not uncompressed logical size |
| battery_percent | Reported charge of a single recognized present internal battery; opt-in |

The CPU reader uses the native Mach host_statistics interface with HOST_CPU_LOAD_INFO and four unsigned 32-bit counters in user/system/idle/nice order. It releases the acquired host send right in the calling task after each read. A failed native call, unexpected result count or unsuccessful release yields unknown. Compute the ratio over consecutive observations, using the initial read before the first sleep. Nonpositive total delta, decreasing counters (possible wrap/reset) or missing observations invalidate the interval. No wrapping correction or interpolation is assumed. The counter ratio is aggregate time, not per-process utilization, frequency, performance-core load or energy. [S-MAC-HOST-INFO] [S-MAC-CPU-STATES]

The memory reader invokes only /usr/bin/vm_stat without arguments, using the same fixed locale/environment policy as the battery getter. It parses one snapshot with a 4096 or 16384 byte page size, as supported by this pilot, and three named nonnegative integer page counts. It rejects duplicate or malformed selected fields, unrecognized page sizes and repeated snapshot headers; other fields are ignored. The 16 KiB parser limit applies after capture from the trusted native command, not to subprocess allocation itself. Memory metrics describe distinct counters, not a complete disjoint partition of physical memory. Do not sum them to derive memory usage, available memory or memory pressure. Verify semantics for the installed OS and use Activity Monitor for the actual pressure trend. The compressor metric is optional because output labels may vary. [S-MAC-VM-STAT] [S-MAC-VM-COUNTERS] [S-MAC-VM-MANUAL]

The existing opt-in pmset battery getter is reused without collecting private labels, battery IDs, charging history or time remaining. The result also reports counts of AC, battery and unknown power-source observations, not time spent on each source. A source change may compromise experimental comparability. Do not turn battery percentage changes into watts, joules or workload energy, nor assume a battery is present in a desktop/VM. No reliable cross-architecture unprivileged physical power or temperature metric is implemented in this pilot.

The schema-1 result contains platform, scope, sample_count, requested_interval_seconds, elapsed_ms, battery_requested, power_source_counts (null unless requested), metrics and authorization none. Each metric has state (observed, partial, unavailable or not_requested), observed_samples, missing_samples, min, mean and max; empty statistics are null. The arithmetic mean is unweighted, samples are sequential and sampled maxima are not continuous peaks. Zero is distinct from unknown. The shared summary helper also serves Linux; platform-specific counter definitions must not be conflated. The algorithm is linear in sample count and bounded accepted input size. Output excludes raw counters, paths and labels. Exit 2 indicates invalid arguments, unsupported platform or interruption; exit 0 does not imply all measurements are available. Review results before sharing.

Hosted macOS CI on both architectures exercises native CPU and memory reads with battery collection disabled. Synthetic tests cover ABI arguments, host-port release, wrap/reset rejection, both supported page sizes, unavailable metrics and opt-in battery summary; actual physical battery behavior, power, temperatures, translated execution and supervised client integration remain unverified. No new required dependencies or device-write authority.
