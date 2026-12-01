"""Resolve user-owned local preferences without granting execution authority."""
from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path
from typing import Any

from .frame_comparison import MAX_INTERVAL_US
from .workload_comparison import METRICS, RUN_FIELDS, MAX_VALUE

MAX_BYTES = 128 * 1024
MAX_LAYERS = 64
ALIAS = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}", re.ASCII)
CHOICES = {
    "detail": ("basic", "intermediate", "advanced"),
    "mode_preference": ("consultative", "supervised", "autonomous"),
}
PRIORITIES = ("performance", "visual_quality", "responsiveness", "battery",
              "energy_efficiency", "quiet", "accessibility", "privacy", "stability")
GRAPHICS_LIMITS = {
    "min_fps": (1, 1_000_000, 1),
    "max_p95_us": (1, MAX_INTERVAL_US, -1),
    "min_quality": (0, 100, 1),
}
WORKLOAD_LIMITS = {
    metric: (*RUN_FIELDS.get(metric, (1, MAX_VALUE)), direction)
    for metric, direction in METRICS.items()
}
PREFERENCE_FIELDS = (*CHOICES, "priorities", "graphics_quality_objective", "workload_objectives")
SCOPES = ("global", "application", "device", "application_device")


class ProfileError(ValueError):
    """Invalid preferences; messages never reproduce input-supplied aliases."""


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ProfileError("Duplicate profile field")
        result[key] = value
    return result


def _alias(value: Any) -> bool:
    return type(value) is str and ALIAS.fullmatch(value) is not None


def _list_of_choices(value: Any, choices: tuple[str, ...]) -> bool:
    return (
        isinstance(value, list) and 1 <= len(value) <= len(choices)
        and all(type(item) is str and item in choices for item in value)
        and len(set(value)) == len(value)
    )


def _limits(value: Any, definitions: dict[str, tuple[int, int, int]]) -> None:
    if not isinstance(value, dict) or not value.keys() <= definitions.keys():
        raise ProfileError("Unknown or invalid constraint field")
    for key, number in value.items():
        minimum, maximum, _ = definitions[key]
        if type(number) is not int or not minimum <= number <= maximum:
            raise ProfileError("Invalid constraint value")


def validate_profile(profile: Any) -> None:
    """Check all layers, including those not selected for this resolution."""
    if (
        not isinstance(profile, dict) or profile.keys() != {"schema_version", "layers"}
        or type(profile["schema_version"]) is not int or profile["schema_version"] != 1
        or not isinstance(profile["layers"], list) or len(profile["layers"]) > MAX_LAYERS
    ):
        raise ProfileError("Unexpected or unsupported profile schema")
    seen: set[tuple[str | None, str | None]] = set()
    for layer in profile["layers"]:
        if not isinstance(layer, dict) or layer.keys() != {
            "application", "device", "preferences", "graphics_limits", "workload_limits",
        }:
            raise ProfileError("Unexpected profile layer")
        app, device = layer["application"], layer["device"]
        if any(value is not None and not _alias(value) for value in (app, device)):
            raise ProfileError("Invalid scope alias")
        scope = (app, device)
        if scope in seen:
            raise ProfileError("Duplicate scope")
        seen.add(scope)
        prefs = layer["preferences"]
        if not isinstance(prefs, dict) or not prefs.keys() <= set(PREFERENCE_FIELDS):
            raise ProfileError("Unknown preference field")
        for key, value in prefs.items():
            if key in CHOICES:
                valid = type(value) is str and value in CHOICES[key]
            elif key == "graphics_quality_objective":
                valid = type(value) is bool
            elif key == "priorities":
                valid = _list_of_choices(value, PRIORITIES)
            else:
                valid = _list_of_choices(value, tuple(METRICS))
            if not valid:
                raise ProfileError("Invalid preference value")
        _limits(layer["graphics_limits"], GRAPHICS_LIMITS)
        _limits(layer["workload_limits"], WORKLOAD_LIMITS)


def read_profile(path: Path) -> dict[str, Any]:
    """Read an explicitly selected local file; never follow embedded paths."""
    if not path.is_file():
        raise ProfileError("Expected a regular local profile file")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ProfileError("Profile exceeds size limit")
    try:
        profile = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
    except (UnicodeError, RecursionError, ValueError):
        raise ProfileError("Malformed or duplicate-key profile JSON") from None
    validate_profile(profile)
    return profile


def _merge_limits(
    layers: dict[str, dict[str, Any]], field: str,
    definitions: dict[str, tuple[int, int, int]],
) -> tuple[dict[str, int], dict[str, list[str]]]:
    effective: dict[str, int] = {}
    sources: dict[str, list[str]] = {}
    for metric, (_, _, direction) in definitions.items():
        values = {scope: layer[field][metric] for scope, layer in layers.items()
                  if metric in layer[field]}
        if values:
            bound = (max if direction == 1 else min)(values.values())
            effective[metric] = bound
            sources[metric] = [scope for scope, value in values.items() if value == bound]
    return effective, sources


def resolve(profile: Any, application: str, device: str) -> dict[str, Any]:
    """Resolve explicit aliases; ties between independent scopes require review."""
    validate_profile(profile)
    if not _alias(application) or not _alias(device):
        raise ProfileError("Invalid selected alias")
    selectors = dict(zip(SCOPES, [(None, None), (application, None),
                                  (None, device), (application, device)]))
    by_selector = {(layer["application"], layer["device"]): layer for layer in profile["layers"]}
    matched = {scope: by_selector[selector] for scope, selector in selectors.items()
               if selector in by_selector}
    preferences: dict[str, Any] = {}
    preference_sources: dict[str, list[str]] = {}
    conflicts: dict[str, Any] = {}
    for field in PREFERENCE_FIELDS:
        values = {scope: layer["preferences"][field] for scope, layer in matched.items()
                  if field in layer["preferences"]}
        if not values:
            continue
        if "application_device" in values:
            selected = ["application_device"]
        elif "application" in values and "device" in values:
            if values["application"] != values["device"]:
                conflicts[field] = {
                    "reason": "independent_scope_conflict",
                    "choices": {scope: copy.deepcopy(values[scope])
                                for scope in ("application", "device")},
                }
                continue
            selected = ["application", "device"]
        else:
            selected = [next(scope for scope in ("application", "device", "global")
                             if scope in values)]
        preferences[field] = copy.deepcopy(values[selected[0]])
        preference_sources[field] = selected

    graphics, graphics_sources = _merge_limits(matched, "graphics_limits", GRAPHICS_LIMITS)
    workload, workload_sources = _merge_limits(matched, "workload_limits", WORKLOAD_LIMITS)
    if "min_quality" in graphics and preferences.get("graphics_quality_objective") is not True:
        conflicts["graphics_quality_requirement"] = {
            "reason": "minimum_quality_requires_explicit_quality_objective",
        }
    return {
        "schema_version": 1,
        "matched_scopes": list(matched),
        "preferences": preferences,
        "preference_sources": preference_sources,
        "graphics_limits": graphics,
        "graphics_limit_sources": graphics_sources,
        "workload_limits": workload,
        "workload_limit_sources": workload_sources,
        "conflicts": conflicts,
        "status": ("needs_review" if conflicts or not (preferences or graphics or workload)
                   else "resolved_preferences"),
        "authorization": "none",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("template", help="Print an empty profile; never save it automatically")
    review = commands.add_parser("resolve", help="Resolve preferences for an explicit scope")
    review.add_argument("profile", type=Path)
    review.add_argument("--application", required=True)
    review.add_argument("--device", required=True)
    args = parser.parse_args()
    try:
        if args.command == "template":
            result: dict[str, Any] = {"schema_version": 1, "layers": []}
        else:
            result = resolve(read_profile(args.profile), args.application, args.device)
    except (ProfileError, OSError):
        print("Profile unavailable or rejected; inspect the local input.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
