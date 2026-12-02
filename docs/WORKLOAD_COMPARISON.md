# Comparing non-graphics application workloads

The optional `gnome_deck.workload_comparison` module compares repeated observations of a fixed workload using the Python standard library. It does not execute programs, collect telemetry, change settings, or establish that a workload is safe or its output correct.

## Experimental protocol

Define a representative fixed amount of work and a correctness criterion before collecting data. For example, render the same set of images, encode the same video with a specified output-quality requirement, build the same source revision, or process the same dataset to an agreed numerical tolerance. A work unit may be a document, item, frame, or complete task; retain the exact definition privately and use it consistently. Interactive workflows can use completion time for the same task and a user-defined quality rating; do not treat subjective productivity as a universal benchmark.

Record the application/version, target hardware, input, configuration, cache/warm-up conditions, power mode, background load, measurement boundary, stopping conditions, and method/version for each metric. Use a prespecified repeat schedule and counterbalance order where practical. Define hard constraints separately from objectives. Preserve original settings and verify supported manual changes. Avoid automatic stress, changes or tool installation.

Measure elapsed wall-clock time, not summed CPU time. Use a consistent scope for energy (e.g. whole device or a specified component) and memory (e.g. peak working set of the specified process, or peak committed memory for a workload); these scopes cannot be mixed. Energy in millijoules is integrated consumption over the agreed interval, not instantaneous power in watts. A monitor's sparse maximum is not necessarily a true peak, and system available RAM is not application peak memory. Do not fabricate unavailable metrics or derive energy without appropriate measurements. For the quality score, agree on a single rubric and direction (higher is better), distinct from mandatory output correctness. Verify correctness and completion for every run, not just the fastest. Candidate screening independently covers stability, thermal, accessibility, compatibility and other agreed constraints. Leave uncertain evidence unknown. The caller asserts comparability; the module cannot verify provenance, measurement methods or correctness independently.

## Input and analysis

Use the following exact schema (version 1):

| Field | Contract |
|---|---|
| schema_version | Integer 1 |
| comparable | Boolean, operator's explicit assessment |
| work_units | Integer 1–1,000,000,000; fixed work per run |
| repeats | Integer 3–8 |
| baseline_id | Included candidate ID |
| objectives | Nonempty list of distinct metric IDs from the table below |
| constraints | Object mapping selected metric IDs to integer hard thresholds; empty object means none |
| candidates | 2–8 objects with unique integer id (1–8), screening and runs |

Screening is passed, failed or unknown. Each candidate has exactly the declared number of repeat slots, either null (missing trial) or an object with exactly elapsed_us, completed_units, energy_mj, peak_memory_bytes, quality_score and correctness. Correctness is passed, failed or unknown, based on a separately verified output. Numeric fields are integers or null; completed_units ranges from 0 to 1,000,000,000. A valid completed trial requires correctness passed, completed_units equal to work_units and a positive elapsed_us. A partially completed, incorrectly completed, or unverified run excludes its candidate from ranking. No missing trial is silently skipped for eligibility.

| Metric ID | Objective / threshold direction | Integer bounds |
|---|---|---|
| elapsed_us | Minimize / maximum | 1–10^15 microseconds |
| units_per_second | Maximize / minimum | Derived from completed fixed work / elapsed time; integer threshold 1–10^15 |
| energy_mj | Minimize / maximum | 0–10^15 millijoules |
| peak_memory_bytes | Minimize / maximum | 0–10^15 bytes |
| quality_score | Maximize / minimum | 0–100 rubric points |

These are schema bounds, not suggested performance targets. Numeric zero is not null, although a zero energy or memory reading may be implausible and must be checked against the actual measurement method. The throughput metric is exactly work_units × 1,000,000 / elapsed_us; a fixed workload makes elapsed time and throughput closely related. Avoid redundant objectives unless the interpretation justifies them. Use integer thresholds in the documented units; convert units consistently before submitting. All requested metrics (objectives or constraints) must be observed in all valid trials and every trial must pass all hard thresholds. Unrequested optional metrics can be null without affecting eligibility. Missing/failed/unknown runs prevent eligibility, even if the remaining observations look favorable.

For each requested metric, the output reports observed trial count, count without usable evidence and min/median/max across valid completed trials with that measurement. No values are imputed. Eligibility and median Pareto dominance use exact rational arithmetic; displayed statistics round to three decimals. The frontier includes all nondominated eligible candidates, preserving ties. It is not a global optimum, confidence interval, hypothesis test or guarantee of improvement. Median elapsed time and median throughput can differ in their aggregation for even numbers of runs. A rejected or incomplete baseline cannot substantiate a before/after benefit. When observed spreads overlap, report uncertainty rather than automatically claiming a win. The shared Pareto calculation has O(C² M) dominance cost for C candidates and M objectives; median calculations cost O(C R log R M) for R trials per candidate.

## Interpreting changes against the baseline

Both comparators include an additive baseline_comparison object. baseline_eligible indicates whether the baseline passed the same screening, evidence and constraints as other candidates. comparisons lists every other candidate ID in sorted order. An excluded baseline or candidate yields baseline_ineligible or candidate_ineligible and an empty objectives object, never an improvement claim.

For eligible pairs, each objective has median_delta (candidate median minus baseline median, in the displayed metric unit), median_relation (better, worse or equal after accounting for the objective direction), and range_relation. The latter is better or worse only when every observed value in one group is strictly better or worse than every value in the other, identical when both groups are constant at the same value, and overlap otherwise (including touching endpoints). The overall relation is better_medians, worse_medians, equal_medians or tradeoff. Only exact arithmetic determines these relations; rounded deltas may display zero for a nonzero difference. Constraint-only metrics remain in the descriptive summary but do not determine the objective relation.

These are descriptive comparisons, not confidence intervals, equivalence tests, causal evidence or automatic recommendations. Even disjoint observed ranges can reflect confounding conditions or sampling noise. Never claim a reliable benefit from overlapping ranges or a single subjective rating. A faster but incorrect workload or excluded baseline cannot support an improvement claim. No automatic keep/revert decision is generated.

To evaluate a user-performed optimization, keep a private mapping of candidate IDs to the exact reviewed settings and original values (including the existing pointer-speed recovery reference or startup review where relevant). Prespecify the baseline, workload, constraints and repeat schedule; record comparable measurements before and after the intended change. Do not equate aggregate system monitor samples with completed workload trials. If outcomes are ambiguous, report that and ask the user whether further controlled measurements or manual restoration are appropriate. Verify the current setting before a reversal; no comparator can change it.

## Local usage

With Python 3.10+ already available, print a starting template from the repository root using the explicitly agreed work-unit count and objectives. For example, for a workload of ten items and elapsed time as the objective:

```text
python -m gnome_deck.workload_comparison --template 10 --objective elapsed_us
```

Repeat `--objective` for additional distinct metrics, such as `energy_mj` when consistently measured. The count and metrics in the command are illustrative, not default goals. The template is printed to stdout without writing files or collecting evidence. It contains two candidate IDs, baseline 1, three null repeat slots per candidate, unknown screening, unconfirmed comparability and no hard constraints. Review and edit these structural starting choices and the applicable confirmed constraints before measuring. Do not copy preferences into evidence fields. Maintain the private candidate mapping and the measurement protocol separately. Save the reviewed JSON only to a user-selected private location. A missing run stays null until an actual trial is available. For chat-only use, construct the same schema manually.

Analyze a reviewed local experiment:

```text
python -m gnome_deck.workload_comparison PRIVATE_EXPERIMENT.json
```

The path is illustrative. The helper accepts an explicitly selected UTF-8 JSON file (BOM allowed), with the existing 8 MiB comparison input cap and duplicate-key rejection. Exit 2 means invalid/unreadable input. A successful result can have an empty frontier. Output includes only fixed metric identifiers, numeric summaries, candidate IDs and validation states, not raw runs, application names, input/output paths or instructions. Review derived data before sharing; do not automatically save or transmit it. No permission is granted by the output.

Synthetic example (not a measured performance result):

```python
from gnome_deck.workload_comparison import compare_workloads

def run(elapsed_us: int, energy_mj: int) -> dict:
    return {"elapsed_us": elapsed_us, "completed_units": 10,
            "energy_mj": energy_mj, "peak_memory_bytes": None,
            "quality_score": 90, "correctness": "passed"}

data = {
    "schema_version": 1, "comparable": True, "work_units": 10,
    "repeats": 3, "baseline_id": 1,
    "objectives": ["elapsed_us", "energy_mj"],
    "constraints": {"quality_score": 80},
    "candidates": [
        {"id": 1, "screening": "passed", "runs": [run(2000000, 3000) for _ in range(3)]},
        {"id": 2, "screening": "passed", "runs": [run(1000000, 4000) for _ in range(3)]},
    ],
}
print(compare_workloads(data)["frontier_ids"])  # Expected: [1, 2]
```

Equivalent synthetic cases are covered by regression tests. Real workloads and measurement tools remain unverified. In chat-only mode use the same protocol and explain the tradeoffs without requiring the helper. No automatic application tuning is implemented.
