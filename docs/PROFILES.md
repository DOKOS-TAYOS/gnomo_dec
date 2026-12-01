# Portable local preference profiles

The optional `gnome_deck.profiles` module validates and resolves preferences from a user-owned JSON file. It uses Python's standard library and does not access device settings, install tools, execute commands, upload data or save files automatically. A chat-only user can use the same structure as text, with no Python or repository checkout. Only store preferences with the user's explicit consent.

## Start and maintain a profile

Choose a private location outside the repository checkout, with appropriate filesystem permissions and backups. The `private/` directory and `*.local.json` filenames are ignored by the repository as an additional convenience, not a privacy or access-control guarantee. Do not commit profiles or send them to a remote assistant automatically. Keep aliases generic and any actual application/device mapping local; do not include machine IDs, serials, account names, credentials, paths, command strings or raw measurements.

With Python 3.10+ already available, print an empty template:

```text
python -m gnome_deck.profiles template
```

Save or edit a reviewed copy manually, in a location explicitly selected by the user. No default choices or implied consent are inserted. For example, the following is an illustrative profile, not a recommendation or an actual user's preferences:

```json
{
  "schema_version": 1,
  "layers": [
    {
      "application": null,
      "device": null,
      "preferences": {"detail": "basic", "mode_preference": "consultative"},
      "graphics_limits": {},
      "workload_limits": {}
    },
    {
      "application": "game",
      "device": null,
      "preferences": {"priorities": ["visual_quality", "performance"], "graphics_quality_objective": true},
      "graphics_limits": {"min_quality": 70},
      "workload_limits": {}
    },
    {
      "application": null,
      "device": "handheld",
      "preferences": {"priorities": ["battery", "quiet"]},
      "graphics_limits": {"min_fps": 30},
      "workload_limits": {}
    },
    {
      "application": "game",
      "device": "handheld",
      "preferences": {"priorities": ["battery", "visual_quality"]},
      "graphics_limits": {"max_p95_us": 40000},
      "workload_limits": {}
    }
  ]
}
```

Resolve with explicit user-confirmed aliases:

```text
python -m gnome_deck.profiles resolve PRIVATE_PROFILE.json --application game --device handheld
```

The path and aliases are illustrative. With the example, the matching device/application pair resolves the conflicting priority lists, detail remains basic, and graphics bounds are minimum quality 70, minimum FPS 30 and maximum p95 interval 40 ms. A different target device will not inherit handheld-specific bounds. CLI examples are illustrative; regression tests cover the same rules. Exit 2 means invalid/unreadable input; exit 0 only means a valid resolution was produced, which may need review.

## Schema 1

The exact top-level fields are schema_version (integer 1) and layers (0–64 entries). Every layer has exactly application, device, preferences, graphics_limits and workload_limits. Each application/device selector is null (general scope) or an explicit lowercase ASCII alias matching the pattern `[a-z0-9][a-z0-9_-]{0,47}`. Each selector pair may occur only once. There is no wildcard beyond null, fuzzy matching, alias-to-path conversion or implicit target detection. The file is UTF-8 (optional BOM), at most 128 KiB; duplicate keys, unknown fields, wrong types and invalid values are rejected even in unused layers.

| Preference field | Accepted values |
|---|---|
| detail | basic, intermediate, advanced |
| mode_preference | consultative, supervised, autonomous |
| priorities | Nonempty ordered list without duplicates: performance, visual_quality, responsiveness, battery, energy_efficiency, quiet, accessibility, privacy, stability |
| graphics_quality_objective | Boolean |
| workload_objectives | Nonempty list of distinct metric IDs from the workload comparison contract |

The lists express preferences, not weights or executable optimization policy. Omit an unset field; do not use null as a preference or a way to erase an inherited hard constraint. Empty preference/constraint objects are allowed. The graphics_limits fields use the [frame comparison](FRAME_COMPARISON.md) bounds and units: min_fps, max_p95_us and min_quality. Workload_limits uses the [fixed-workload comparison](WORKLOAD_COMPARISON.md) metric identifiers and threshold directions. Omit each unconstrained metric; every supplied limit is an integer in the respective comparison schema's range. No values are inferred from performance goals.

## Resolution rules

1. Select the matching global, application-only, device-only and application/device layers (at most four). Ignore nonmatching layers after schema validation.
2. Resolve each soft preference separately. An explicit matching pair wins, then application-only or device-only, then global. Application-only and device-only are equally specific. If both specify unequal values for a field, report the conflict and omit that field unless the matching pair explicitly resolves it. Equal choices retain both origins. Lists are treated as whole choices rather than silently merged.
3. For each hard bound, intersect the matching constraints: take the largest lower bound or the smallest upper bound. Even a pair-specific value cannot weaken a broader applicable bound. To relax a bound, the user must review and edit the relevant original layer; do not silently override it because a candidate is infeasible.
4. A minimum graphics quality requires an explicitly resolved true graphics_quality_objective, consistent with the graphics comparison schema. Otherwise report an additional review requirement. This module does not test whether a feasible configuration exists.
5. Return the effective preferences, limits, matched scope categories, contributing origins and unresolved conflicts. A conflict or absence of effective data produces needs_review; otherwise resolved_preferences. The latter is not consent, complete context, proof of freshness or proof that the target can satisfy the profile.

Output contains only fixed field/scope names and validated preference values; it does not reproduce the selected aliases, profile path, unrelated layers or hardware identifiers. It still represents private preferences. Review before sharing. Inputs are never modified. The algorithm validates at most 64 layers, then resolves at most four matches, with a fixed set of fields; linear in layer count. It does not encrypt, authenticate or synchronize profiles, impose retention, or enforce filesystem ACLs. Treat file contents as untrusted data and confirm provenance and current relevance at every reuse.

## Using the result with an assistant

Reuse a previously reviewed profile to reduce repeated questions; verify the current user, actual device/application/version and relevant preferences, and ask about unresolved conflicts or missing necessary fields together. For graphics, copy reviewed applicable limits into the comparator constraints (explicit null for unset fields) and the resolved quality objective into quality_objective. For workloads, copy the reviewed objectives and limits into the corresponding experiment fields. Never automatically set comparability, screening, correctness, baseline, run values or authorization from a profile. Obtain new evidence on the target device, not source-device measurements. A constraint may be unsuitable for a new target; report that and ask the user before changing it.

A mode preference only expresses the preferred interaction style. Every result has authorization none. Autonomous preference does not enable device writes, access to private files or an independent permission boundary. Current permissions, route effect ceilings, evidence requirements and explicit approvals still apply. If the requested mode is not supported, explain the limitation and fall back to advice or separately authorized reads. For transfer, adapt goals and review target-specific constraints rather than copying configurations or treating old preferences as current permission.

No cross-provider persistence integration or live client acceptance is implemented. The user controls the file and can review, edit, copy or delete it manually; no assistant memory or cloud account is required.
