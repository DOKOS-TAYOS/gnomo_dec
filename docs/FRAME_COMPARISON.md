# Comparing measured game configurations

The optional `gnome_deck.frame_comparison` module compares normalized local frame-interval trials using Python's standard library. It is an offline analysis tool, not a capture utility, game tuner, installer, hardware safety monitor or authorization service. It never writes application settings or starts a game.

## Protocol before measuring

Use an already available, authorized tool and one consistent presented-frame or displayed-frame interval stream. Verify the capture tool's exact version, metric definition, application/process and swap chain selection, frame generation behavior, dropped/repeated frames and anti-cheat compatibility. For example, PresentMon distinguishes intervals between presentation calls from display changes; its columns and availability depend on version and capture mode. Do not mix these streams or substitute system CPU/GPU utilization for a frame interval. See the [official PresentMon console documentation](https://github.com/GameTechDev/PresentMon/blob/main/README-ConsoleApplication.md) and the indexed metrics guide. No dependency or capture installation is implied.

Agree with the user on a stable baseline, representative scene, resolution, versions, driver, power/thermal conditions, frame cap, warm-up, capture duration, stopping conditions, hard constraints and a repeat schedule. Change only the intended setting or controlled group. Counterbalance order where practical to reduce warm-up and thermal bias; do not select the best run after measuring. Preserve original values and manual rollback. Save raw measurements privately only with consent. Record capture provenance, exact configuration and run conditions in the user's local records; the numeric input does not establish these facts independently.

Stop unsafe, unstable or interrupted tests. Screen each candidate against user-specific stability, thermal, power, accessibility and other requirements before marking it passed. A failed or unknown screen cannot become eligible merely through high FPS. If comparability cannot be established, leave it false and use descriptive results only. Missing trials are explicit null slots; never impute data, discard slow frames or retry until a desired outcome appears. If a valid recording exceeds the input bound, choose a shorter prespecified representative capture before the experiment, not a favorable segment afterwards.

## Input schema 1

The JSON contains these exact fields:

| Field | Contract |
|---|---|
| schema_version | Integer 1 |
| stream | presented or displayed, common to all candidates |
| comparable | Boolean, operator's explicit assessment of measurement comparability |
| repeats | Integer 3–8, identical number of slots per candidate |
| baseline_id | ID of an included baseline |
| quality_objective | Boolean; whether subjective user-rated quality is an objective |
| constraints | Object with min_fps, max_p95_us and min_quality, each integer or null (no such constraint) |
| candidates | Array of 2–8 objects, each with id, screening, quality and runs |

Candidate IDs are unique integers 1–8 and refer only to this experiment. Keep the mapping to real settings privately. Screening is passed, failed or unknown, based on the separately reviewed evidence, not an authorization claim. Quality is a user-provided integer 0–100 on one agreed scale, or null if missing/not requested. When quality is not an objective, all quality ratings and min_quality must be null; do not fabricate scores. The numeric limits are min_fps 1–1,000,000, max_p95_us 1–60,000,000 and min_quality 0–100. These are schema bounds, not recommended targets.

Each run is either null or an array of 120–10,000 positive integer intervals in microseconds (1–60,000,000). Normalize one contiguous valid interval stream using the tool's documented units and a consistent conversion policy (milliseconds times 1000, with documented rounding when needed). Do not reinterpret per-frame GPU processing duration as an inter-frame interval. Missing/invalid intervals require reviewing the whole trial, not silently replacing them with zeros or concatenating discontinuous segments. The comparator itself accepts only normalized JSON. The optional PresentMon importer below automates a conservative subset of console CSV normalization; other formats and provenance verification remain manual. The sample and repeat limits are technical bounds, not proof of sufficient statistical power. The input file is UTF-8 (BOM accepted), at most 8 MiB, with duplicate and unexpected fields rejected.

## Calculations

For a trial with n contiguous frame intervals t_i in microseconds, throughput is 1,000,000 × n / sum(t_i). It is not the arithmetic mean of instantaneous FPS. The empirical p95 is the sorted interval at one-based rank ceil(0.95 × n). This statistic is not a 1% low FPS or a guarantee against stutter.

Report the minimum, median and maximum of the trial-level throughput and p95 (p95 displayed in milliseconds). These are descriptive statistics across repeats, not a pooled frame percentile, confidence interval or significance test. All observed trials must satisfy the hard FPS/p95 constraints, and all required trials, screening and quality must be present. The quality constraint is applied to the user's rating.

For eligible candidates, maximize median throughput, minimize median trial p95 and, when requested, maximize quality. A dominates B if A is no worse on every objective and strictly better on at least one. Return all nondominated candidates, including exact ties. No weighted score, forced winner, confidence claim or automatic change is produced. Eligibility and dominance use exact rational arithmetic; displayed metrics round to three decimals. The frontier is only over the eligible measured candidates, not an optimum over all possible settings. A single remaining candidate does not prove a robust benefit. Baseline ID is a reference; an incomplete or rejected baseline cannot support a before/after claim.

With C candidates, R trials and N intervals per trial, the sort-based p95 calculation costs O(C R N log N); pairwise dominance costs O(C²) for the fixed two or three objectives. The bounded input is held locally in memory. Power, latency, temperatures, noise and battery are not computed; treat these as independent screening requirements when relevant. Further metrics for other application workloads require their own contracts.

## Baseline comparison

The additive `baseline_comparison` output compares each eligible candidate against the eligible baseline, using the same exact objectives as the frontier. See the [common interpretation](WORKLOAD_COMPARISON.md#interpreting-changes-against-the-baseline). Deltas use FPS, milliseconds for p95 and quality points. Quality is a single rating per configuration, not repeated measurements; its range relation compares those ratings only. No baseline benefit can be inferred when the baseline is excluded.

## Usage

From the repository root, with Python 3.10+ already available, print a starting template for the explicitly selected interval stream:

```text
python -m gnome_deck.frame_comparison --template presented
```

Choose `displayed` instead only when the verified capture stream represents display changes. Add `--quality-objective` if the user explicitly wants to include a quality rating. The template is printed to stdout; it does not save a file, collect data or establish measurement comparability. It starts with two candidate IDs, baseline 1, three missing repeat slots per candidate, unknown screening, null quality and no hard constraints. These are structural starting choices, not a recommended experiment or evidence. Review and edit the candidate count, baseline, repeats and applicable constraints (including any confirmed profile limits) before measuring; keep the private ID-to-setting mapping separately. Save a reviewed copy only to a user-selected private location. The same template can be prepared manually in a chat-only session.

Analyze an explicitly selected local normalized file:

```text
python -m gnome_deck.frame_comparison PRIVATE_EXPERIMENT.json
```

The path is illustrative. Exit 2 means invalid/unreadable input. A successful analysis can legitimately return no eligible candidates. The output includes observed/missing trial counts, rounded metric spreads, quality, exclusion reasons and frontier IDs, without raw intervals, application names or paths. It grants no authorization.

The following synthetic developer example illustrates a quality/performance tradeoff without opening a file or performing a real measurement:

```python
from gnome_deck.frame_comparison import compare

data = {
    "schema_version": 1,
    "stream": "presented",
    "comparable": True,
    "repeats": 3,
    "baseline_id": 1,
    "quality_objective": True,
    "constraints": {"min_fps": 50, "max_p95_us": 20000, "min_quality": 50},
    "candidates": [
        {"id": 1, "screening": "passed", "quality": 95,
         "runs": [[20000] * 120 for _ in range(3)]},
        {"id": 2, "screening": "passed", "quality": 80,
         "runs": [[10000] * 120 for _ in range(3)]},
        {"id": 3, "screening": "passed", "quality": 70,
         "runs": [[15000] * 120 for _ in range(3)]},
    ],
}
print(compare(data)["frontier_ids"])  # Expected: [1, 2]
```

The example is synthetic; an equivalent fixture is checked by unit tests. Do not use it as performance evidence. Present the real frontier with the user's priorities, measurement spread, uncertain or excluded candidates and qualitative effects. If differences are within observed variation, call the outcome inconclusive and consider controlled further measurements only if authorized. The user decides which supported setting to keep and verifies the result manually. No writes or automatic benchmark execution are permitted.


## Import existing PresentMon console captures

The optional standard-library module `gnome_deck.presentmon_import` reads existing local CSVs. It does not launch PresentMon, install software, collect live telemetry, access a game or change settings. Check the exact release and recording options against the [console documentation](https://github.com/GameTechDev/PresentMon/blob/main/README-ConsoleApplication.md) and [CSV writer source](https://github.com/GameTechDev/PresentMon/blob/main/PresentMon/CsvOutput.cpp). The parser recognizes a conservative column contract, not every release or export format.

Use a completed, contiguous capture from one verified process and one nonzero swap-chain address. Do not exclude dropped presents, concatenate captures, use frame generation or mix capture modes. The operator must independently establish these conditions and the provenance of each run; the parser cannot detect every missing ETW event, reused process identifier, truncated capture or misleading CSV. It does not identify a game or authenticate the source.

Supported input is comma-separated UTF-8 (optional BOM), at most 16 MiB per file, with 1–128 distinct header names (case-insensitive). Required fields are Application, ProcessID, SwapChainAddress, MsBetweenPresents and exactly one of TimeInSeconds or TimeInMs. The selected timestamp must describe present start time in the actual capture version/mode. Unsupported timestamp formats, missing columns, ambiguous headers, multiple identities, zero/ambiguous swap-chain addresses and malformed rows are rejected rather than guessed. When FrameType is present, only Application is accepted; absence of this column does not establish that frame generation was disabled. Other columns are ignored, never executed or exported. Displayed intervals and alternate FrameTime/CPU/GPU-duration metrics are deliberately unsupported.

The parser discards the first row's interval consistently because its preceding present may be outside the recorded interval stream. It validates the first row's identity and timestamp as well. Subsequent intervals must be positive, finite, fixed-point decimal milliseconds and agree with strictly increasing consecutive timestamps within a fixed 10 microsecond tolerance before rounding. This engineering tolerance allows small representation differences; it is not a hardware accuracy guarantee or evidence of complete capture. Convert to integer microseconds with decimal round-half-up. Reject the entire trial on any invalid interval; no filtering, clipping, sorting or silent repair. The resulting 120–10,000 intervals fit the comparison schema. For other encodings, columns or timing semantics, use a separately verified manual normalization procedure rather than relabeling data.

To inspect the normalized numeric intervals locally:

```text
python -m gnome_deck.presentmon_import normalize PRIVATE_CAPTURE.csv
```

For a batch, create a private comparison template with the existing schema, stream set to presented and all repeat slots set to null. For example:

```json
{
  "schema_version": 1,
  "stream": "presented",
  "comparable": false,
  "repeats": 3,
  "baseline_id": 1,
  "quality_objective": false,
  "constraints": {"min_fps": 60, "max_p95_us": null, "min_quality": null},
  "candidates": [
    {"id": 1, "screening": "unknown", "quality": null, "runs": [null, null, null]},
    {"id": 2, "screening": "unknown", "quality": null, "runs": [null, null, null]}
  ]
}
```

Set comparability and candidate screening only after independent review of actual run conditions. The example intentionally defaults to unconfirmed evidence. Supply each capture explicitly with its candidate ID and one-based repeat slot:

```text
python -m gnome_deck.presentmon_import compare PRIVATE_TEMPLATE.json --capture 1 1 A1.csv --capture 1 2 A2.csv --capture 1 3 A3.csv --capture 2 1 B1.csv --capture 2 2 B2.csv --capture 2 3 B3.csv
```

The paths are illustrative and must be individually selected by the authorized local operator. The template cannot contain paths, filled runs or executable instructions. Missing mappings remain missing; duplicate slot mappings and repeated resolved paths are rejected. This does not detect copied recordings or hard links, so review independent repetitions separately. An invalid mapped capture rejects the batch rather than silently dropping a run. Output is the existing comparison summary, without application names, process IDs, swap-chain addresses, paths or raw intervals. Exit 2 indicates invalid or unavailable input. Normalization alone outputs raw numeric intervals, which are still private telemetry. Never automatically save or transmit either output. Synthetic tests cover import and comparison together; actual exported captures, release-specific behavior and physical game benchmarks still require validation. These CLI examples are illustrative, not claims of a live capture.
