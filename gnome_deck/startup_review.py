"""Validate startup observations and prepare batch manual app-setting reviews."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import unicodedata
from pathlib import Path
from typing import Any

MAX_BYTES = 256 * 1024
MAX_ROWS = 128
COVERAGE = "run_registry_values_only"
SCOPES = (
    ("current_user", "machine_default"),
    ("current_user", "machine_64", "machine_32"),
)
CONTROLS = {
    "startup": ("enabled", "disabled"),
    "background_permission": ("always", "power_optimized", "never"),
    "background_toggle": ("enabled", "disabled"),
    "close_behavior": ("exit", "keep_running"),
}


class ReviewError(ValueError):
    """Invalid or unsupported data; never echo input-supplied values."""


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ReviewError("Duplicate JSON field")
        result[key] = value
    return result


def _object(value: Any, keys: set[str]) -> bool:
    return isinstance(value, dict) and value.keys() == keys


def _integer(value: Any, minimum: int, maximum: int) -> bool:
    return type(value) is int and minimum <= value <= maximum


def read_json(path: Path) -> Any:
    if not path.is_file():
        raise ReviewError("Expected an explicitly selected local file")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ReviewError("Input exceeds size limit")
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
    except (UnicodeError, RecursionError, ValueError):
        raise ReviewError("Malformed or duplicate-key JSON") from None


def _name_ok(value: Any) -> bool:
    return (
        isinstance(value, str) and 1 <= len(value) <= 128
        and all(unicodedata.category(c)[0] != "C"
                and unicodedata.category(c) not in {"Zl", "Zp"} for c in value)
    )


def summarize_startup(snapshot: Any) -> dict[str, Any]:
    """Return counts only; no input-supplied labels, commands or identity."""
    if not _object(snapshot, {"schema_version", "coverage", "names_requested", "sections"}):
        raise ReviewError("Unexpected startup fields")
    if not _integer(snapshot["schema_version"], 1, 1) or snapshot["coverage"] != COVERAGE:
        raise ReviewError("Unsupported startup schema")
    requested = snapshot["names_requested"]
    sections = snapshot["sections"]
    if type(requested) is not bool or not isinstance(sections, list) or not 2 <= len(sections) <= 3:
        raise ReviewError("Invalid startup metadata")
    summary = []
    for section in sections:
        if not _object(section, {"scope", "state", "count", "names", "omitted_names"}):
            raise ReviewError("Unexpected startup section")
        scope, state = section["scope"], section["state"]
        count, names, omitted = section["count"], section["names"], section["omitted_names"]
        if not isinstance(scope, str) or not isinstance(state, str) or not isinstance(names, list):
            raise ReviewError("Invalid startup section type")
        if len(names) > MAX_ROWS or not all(_name_ok(name) for name in names):
            raise ReviewError("Invalid startup label")
        if not requested and (names or omitted is not None):
            raise ReviewError("Labels were not requested")
        if state in ("unavailable", "changed_during_read"):
            if count is not None or names or omitted is not None:
                raise ReviewError("Unavailable section contains observations")
            if state == "changed_during_read" and not requested:
                raise ReviewError("Unexpected enumeration state")
        elif state == "absent":
            if not _integer(count, 0, 0) or names or omitted is not None:
                raise ReviewError("Invalid absent section")
        elif state in ("observed", "names_limited"):
            if not _integer(count, 0, 2**31 - 1):
                raise ReviewError("Invalid startup count")
            if requested:
                if not _integer(omitted, 0, count) or len(names) + omitted != count:
                    raise ReviewError("Inconsistent label counts")
                if state == "names_limited" and (count <= MAX_ROWS or names):
                    raise ReviewError("Invalid enumeration limit state")
                if state == "observed" and count > MAX_ROWS:
                    raise ReviewError("Unexpected enumeration size")
            elif state != "observed":
                raise ReviewError("Unexpected enumeration state")
        else:
            raise ReviewError("Unknown startup state")
        summary.append({"scope": scope, "state": state, "count": count})
    if tuple(item["scope"] for item in summary) not in SCOPES:
        raise ReviewError("Unexpected startup scopes")
    return {"schema_version": 1, "coverage": COVERAGE, "sections": summary}


def manual_review(data: Any) -> dict[str, Any]:
    """Prepare manual candidates from user-confirmed GUI observations.

    IDs are review-local row numbers, not machine or application identities.
    Preference data is never proof of consent or authorization.
    """
    if not _object(data, {"schema_version", "items"}) or not _integer(data["schema_version"], 1, 1):
        raise ReviewError("Unexpected review schema")
    items = data["items"]
    if not isinstance(items, list) or len(items) > MAX_ROWS:
        raise ReviewError("Invalid review size")
    seen: set[int] = set()
    rows = []
    for item in items:
        if not _object(item, {"id", "control", "current", "preference"}):
            raise ReviewError("Unexpected review fields")
        row_id, control, current, preference = (item[k] for k in ("id", "control", "current", "preference"))
        if not _integer(row_id, 1, MAX_ROWS) or row_id in seen:
            raise ReviewError("Invalid or duplicate review row ID")
        seen.add(row_id)
        if type(control) is not str or control not in CONTROLS:
            raise ReviewError("Unsupported control")
        choices = CONTROLS[control]
        if type(current) is not str or current not in (*choices, "unknown", "unsupported"):
            raise ReviewError("Invalid observed setting")
        if type(preference) is not str or preference not in (*choices, "keep", "review"):
            raise ReviewError("Invalid preference")
        if preference == "keep":
            status = "keep"
        elif current == "unsupported":
            status = "unsupported"
        elif current == "unknown" or preference == "review":
            status = "needs_review"
        elif current == preference:
            status = "no_change_needed"
        else:
            status = "manual_candidate"
        rows.append({
            "id": row_id, "control": control, "current": current,
            "preference": preference, "status": status,
            "rollback_value": current if status == "manual_candidate" else None,
        })
    return {
        "schema_version": 1,
        "effect": "manual_advice",
        "authorization": "none",
        "items": rows,
    }


def review_context(data: Any) -> dict[str, Any]:
    """Describe the validated review and bind a selection to its exact contents."""
    result = manual_review(data)
    canonical = json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return {**result, "review_digest": hashlib.sha256(canonical.encode("ascii")).hexdigest()}


def plan_selection(data: Any, proposal: Any) -> dict[str, Any]:
    """Select existing candidates only; never grant permission or change preferences."""
    context = review_context(data)
    if (
        not _object(proposal, {"schema_version", "review_digest", "selected_ids"})
        or not _integer(proposal["schema_version"], 1, 1)
        or type(proposal["review_digest"]) is not str
        or proposal["review_digest"] != context["review_digest"]
    ):
        raise ReviewError("Invalid proposal or review contents changed")
    ids = proposal["selected_ids"]
    if (
        not isinstance(ids, list) or len(ids) > MAX_ROWS
        or not all(_integer(row_id, 1, MAX_ROWS) for row_id in ids)
        or len(set(ids)) != len(ids)
    ):
        raise ReviewError("Invalid or duplicate selected row IDs")
    selected = set(ids)
    candidates = {row["id"] for row in context["items"] if row["status"] == "manual_candidate"}
    if not selected.issubset(candidates):
        raise ReviewError("Selection includes a non-candidate or unknown row")
    # Keep the operator's original row order, not an assistant-supplied execution order.
    return {
        "schema_version": 1,
        "review_digest": context["review_digest"],
        "effect": "manual_advice",
        "authorization": "none",
        "items": [row for row in context["items"] if row["id"] in selected],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("summarize", "review", "context", "plan"))
    parser.add_argument("input", type=Path, help="Explicit local JSON input")
    parser.add_argument("proposal", type=Path, nargs="?", help="Explicit local selection for plan")
    args = parser.parse_args()
    if (args.command == "plan") != (args.proposal is not None):
        parser.error("Provide a proposal file only for plan")
    try:
        data = read_json(args.input)
        if args.command == "summarize":
            result = summarize_startup(data)
        elif args.command == "review":
            result = manual_review(data)
        elif args.command == "context":
            result = review_context(data)
        else:
            result = plan_selection(data, read_json(args.proposal))
    except (ReviewError, OSError):
        print("Input unavailable or rejected; inspect the local input.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
