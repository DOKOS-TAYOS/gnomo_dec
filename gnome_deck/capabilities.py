"""Evaluate a session capability report; never probe or authorize a device."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

MAX_BYTES = 16 * 1024
STATES = ("available", "unavailable", "unknown")
CAPABILITIES = (
    "web_research", "target_read_tool", "bounded_collection",
    "local_review_before_transfer", "interactive_controls",
)
MODES = ("consultative", "supervised", "autonomous")
EFFECTS = ("read", "manual_advice", "authorized_read")
ACTIONS = ("explain", "manual_change", "device_read", "device_write")
FIELDS = {
    "schema_version", "instruction_source", "target", "platform",
    "operator_authority", "requested_mode", "effect", "action", "capabilities",
}


class CapabilityError(ValueError):
    """Invalid capability report; do not echo user-supplied values."""


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise CapabilityError("Duplicate report field")
        result[key] = value
    return result


def _choice(value: Any, allowed: tuple[str, ...]) -> bool:
    return type(value) is str and value in allowed


def template() -> dict[str, Any]:
    """Conservative starting report, with no inferred access or permissions."""
    return {
        "schema_version": 1,
        "instruction_source": "unknown",
        "target": "unknown",
        "platform": "unknown",
        "operator_authority": "unknown",
        "requested_mode": "consultative",
        "effect": "read",
        "action": "explain",
        "capabilities": dict.fromkeys(CAPABILITIES, "unknown"),
    }


def validate_report(report: Any) -> None:
    if (
        not isinstance(report, dict) or report.keys() != FIELDS
        or type(report["schema_version"]) is not int or report["schema_version"] != 1
    ):
        raise CapabilityError("Unexpected capability report schema")
    for field, choices in (
        ("instruction_source", ("trusted_revision", "unverified", "unavailable", "unknown")),
        ("target", ("confirmed_target", "different_environment", "unknown")),
        ("platform", ("windows", "other", "unknown")),
        ("operator_authority", ("confirmed", "denied", "unknown")),
        ("requested_mode", MODES),
        ("effect", EFFECTS),
        ("action", ACTIONS),
    ):
        if not _choice(report[field], choices):
            raise CapabilityError("Invalid report classification")
    caps = report["capabilities"]
    if (
        not isinstance(caps, dict) or caps.keys() != set(CAPABILITIES)
        or any(not _choice(value, STATES) for value in caps.values())
    ):
        raise CapabilityError("Invalid capability states")


def read_report(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise CapabilityError("Expected an explicitly selected local report")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise CapabilityError("Report exceeds size limit")
    try:
        report = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
    except (UnicodeError, RecursionError, ValueError):
        raise CapabilityError("Malformed or duplicate-key report JSON") from None
    validate_report(report)
    return report


def assess(report: Any) -> dict[str, Any]:
    """Return conditional workflow advice, never an executable permission token.

    Inputs are assertions from a trusted host/operator, not attestation.
    The host must independently verify the route, facts, scope and consent.
    """
    validate_report(report)
    caps = report["capabilities"]
    mode = report["requested_mode"]
    action = report["action"]
    effect = report["effect"]
    blockers: list[str] = []
    selected_mode = "consultative"
    next_step = "explain"
    if report["instruction_source"] != "trusted_revision":
        blockers.append("trusted_instructions_required")
        next_step = "obtain_exact_trusted_files"
    elif action == "device_write":
        blockers.append("device_writes_not_implemented")
        if effect == "read":
            next_step = "explain"
        elif report["operator_authority"] == "denied":
            next_step = "explain"
        else:
            next_step = "manual_guidance"
    elif action == "manual_change":
        if effect == "read":
            blockers.append("route_effect_insufficient")
        elif report["operator_authority"] == "denied":
            blockers.append("operator_authority_denied")
        else:
            next_step = "manual_guidance"
            if report["operator_authority"] != "confirmed":
                blockers.append("confirm_operator_authority_before_change")
    elif action == "device_read":
        if effect != "authorized_read":
            blockers.append("route_effect_insufficient")
        if mode == "consultative":
            blockers.append("consultative_mode_no_device_actions")
        elif mode == "autonomous":
            blockers.append("autonomous_execution_not_implemented")
        if report["target"] != "confirmed_target":
            blockers.append("target_not_confirmed")
        if report["platform"] != "windows":
            blockers.append("supported_windows_target_required")
        if report["operator_authority"] != "confirmed":
            blockers.append("operator_authority_not_confirmed")
        for capability in ("target_read_tool", "bounded_collection", "local_review_before_transfer"):
            if caps[capability] != "available":
                blockers.append(capability + "_not_confirmed")
        if not blockers:
            selected_mode = "supervised"
            next_step = "review_exact_read_and_request_consent"
        elif effect != "read" and report["operator_authority"] != "denied":
            next_step = "manual_guidance"

    if mode == "autonomous" and "autonomous_execution_not_implemented" not in blockers:
        blockers.append("autonomous_execution_not_implemented")
    return {
        "schema_version": 1,
        "selected_mode": selected_mode,
        "next_step": next_step,
        "blockers": blockers,
        "research": ("verify_current_sources" if caps["web_research"] == "available"
                     else "request_verified_sources_or_defer_version_sensitive_advice"),
        "interaction": ("native_controls_if_useful" if caps["interactive_controls"] == "available"
                        else "plain_text"),
        "authorization": "none",
        "execution_permitted": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("template")
    evaluate = commands.add_parser("assess")
    evaluate.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        result = template() if args.command == "template" else assess(read_report(args.report))
    except (CapabilityError, OSError):
        print("Capability report unavailable or rejected; inspect the local input.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
