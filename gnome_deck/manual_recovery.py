"""Persist a reviewed pointer-speed baseline and inspect manual changes.

The operator, not this module, changes Windows settings. A local record is
not an approval token, an authenticated target binding or an OS journal.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .windows_settings import SETTING, SettingError, read_speed, validate_speed

MAX_BYTES = 4096
MAX_PROPOSAL_BYTES = 1024
REVIEW_SECONDS = 120
ALIAS = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}", re.ASCII)
NONCE = re.compile(r"[0-9a-f]{32}", re.ASCII)


class RecordError(ValueError):
    """Invalid or stale manual-change record."""


@dataclass(frozen=True)
class Intent:
    target_alias: str
    before: int
    desired: int
    nonce: str

    def payload(self) -> dict[str, Any]:
        return {"schema_version": 1, "setting": SETTING, **asdict(self)}

    @property
    def digest(self) -> str:
        data = json.dumps(self.payload(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(data.encode("ascii")).hexdigest()


def _validate_alias(value: Any) -> None:
    if type(value) is not str or ALIAS.fullmatch(value) is None:
        raise RecordError("Invalid target alias")


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise RecordError("Duplicate record field")
        result[key] = value
    return result


def parse_proposal(raw: bytes) -> int:
    """Accept only a fixed setting and desired value, not authority or paths."""
    if len(raw) > MAX_PROPOSAL_BYTES:
        raise RecordError("Proposal exceeds size limit")
    try:
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
    except (UnicodeError, RecursionError, ValueError):
        raise RecordError("Malformed or duplicate-key proposal JSON") from None
    if (
        not isinstance(data, dict)
        or data.keys() != {"schema_version", "setting", "desired"}
        or type(data["schema_version"]) is not int
        or data["schema_version"] != 1
        or data["setting"] != SETTING
    ):
        raise RecordError("Unsupported proposal")
    return validate_speed(data["desired"])


def read_proposal(path: Path) -> int:
    """The trusted operator selects the file; the proposal never selects paths."""
    if path.is_symlink() or not path.is_file():
        raise RecordError("Expected a regular local proposal file")
    with path.open("rb") as stream:
        return parse_proposal(stream.read(MAX_PROPOSAL_BYTES + 1))


def read_record(path: Path) -> Intent:
    """Load an operator-selected trusted local record; no device access."""
    if path.is_symlink() or not path.is_file():
        raise RecordError("Expected a regular local record")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise RecordError("Record exceeds size limit")
    try:
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
    except (UnicodeError, RecursionError, ValueError):
        raise RecordError("Malformed or duplicate-key record JSON") from None
    if not isinstance(data, dict) or data.keys() != {
        "schema_version", "setting", "target_alias", "before", "desired", "nonce", "digest",
    }:
        raise RecordError("Unexpected record fields")
    if type(data["schema_version"]) is not int or data["schema_version"] != 1 or data["setting"] != SETTING:
        raise RecordError("Unsupported record schema or setting")
    _validate_alias(data["target_alias"])
    before, desired = validate_speed(data["before"]), validate_speed(data["desired"])
    if before == desired or type(data["nonce"]) is not str or NONCE.fullmatch(data["nonce"]) is None:
        raise RecordError("Invalid record values")
    intent = Intent(data["target_alias"], before, desired, data["nonce"])
    if data["digest"] != intent.digest:
        raise RecordError("Record checksum mismatch")
    return intent


def prepare(
    path: Path, target_alias: str, desired: int, review: Callable[[Intent], bool],
    *, reader: Callable[[], int] = read_speed, expected_before: int | None = None,
) -> Intent | None:
    """Trusted host only: read, review, reread and save a new recovery reference.

    The host must establish the correct target/account, ownership and consent
    before the first read. Review confirms saving the private record only.
    No OS mutation is performed, even after review.
    """
    _validate_alias(target_alias)
    desired = validate_speed(desired)
    if expected_before is not None:
        expected_before = validate_speed(expected_before)
    if path.exists() or path.is_symlink():
        raise RecordError("Record already exists; inspect it first")
    before = validate_speed(reader())
    if expected_before is not None and before != expected_before:
        raise RecordError("Current value does not match the reviewed recovery reference")
    if before == desired:
        raise RecordError("No change needed")
    intent = Intent(target_alias, before, desired, secrets.token_hex(16))
    deadline = time.monotonic_ns() + REVIEW_SECONDS * 1_000_000_000
    if review(intent) is not True:
        return None
    if time.monotonic_ns() >= deadline:
        raise RecordError("Review expired")
    if validate_speed(reader()) != before:
        raise RecordError("Original value changed; review a fresh proposal")
    if time.monotonic_ns() >= deadline:
        raise RecordError("Review expired")
    raw = json.dumps({**intent.payload(), "digest": intent.digest}, indent=2).encode("ascii") + b"\n"
    # Exclusive creation prevents replacement, including a competing prepare.
    # An interrupted/failed write may leave an invalid file; never auto-reset it.
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    if read_record(path) != intent:
        raise RecordError("Record readback failed")
    return intent


def prepare_undo(
    source: Path, destination: Path, target_alias: str, review: Callable[[Intent], bool],
    *, reader: Callable[[], int] = read_speed,
) -> Intent | None:
    """Prepare a fresh manual reversal only if the previous desired value is observed.

    Preserve the original record. Neither a matching value nor a new record
    proves causation or grants permission to change a setting.
    """
    _validate_alias(target_alias)
    original = read_record(source)
    if original.target_alias != target_alias:
        raise RecordError("Target alias does not match the record")
    return prepare(
        destination, target_alias, original.before, review,
        reader=reader, expected_before=original.desired,
    )


def inspect(
    path: Path, target_alias: str, *, reader: Callable[[], int] = read_speed,
) -> dict[str, Any]:
    """Compare one observation to a saved reference; never replay or roll back."""
    _validate_alias(target_alias)
    intent = read_record(path)
    if intent.target_alias != target_alias:
        raise RecordError("Target alias does not match the record")
    observed = validate_speed(reader())
    if observed == intent.before:
        status = "original_observed"
    elif observed == intent.desired:
        status = "desired_observed"
    else:
        status = "different_observed"
    return {
        "schema_version": 1, "setting": SETTING, "record_digest": intent.digest,
        "before": intent.before, "desired": intent.desired, "observed": observed,
        "status": status, "authorization": "none",
        "automatic_recovery": False,
    }


def _require_terminal() -> None:
    if not sys.stdin.isatty() or not sys.stdout.isatty() or not sys.stderr.isatty():
        raise RecordError("Interactive operator terminal required")


def _paste_proposal() -> int:
    _require_terminal()
    print("Paste the one-line proposal JSON (not a shell command):", flush=True)
    raw = sys.stdin.readline(MAX_PROPOSAL_BYTES + 1)
    if not raw.endswith("\n"):
        raise RecordError("Incomplete or oversized proposal")
    try:
        return parse_proposal(raw.encode("utf-8"))
    except UnicodeError:
        raise RecordError("Invalid proposal encoding") from None


def _interactive_read_consent(target_alias: str) -> bool:
    _require_terminal()
    _validate_alias(target_alias)
    print(f"Target alias: {target_alias}")
    print("Confirm this is the intended Windows device, account and interactive session,")
    print("you have authority, and consent to local pointer-speed reads.")
    print("Use only a trusted local terminal and private directory inaccessible to the proposer.")
    return input("Type READ to continue: ") == "READ"


def _terminal_review(intent: Intent) -> bool:
    print(f"Pointer speed: {intent.before} -> {intent.desired}")
    print(f"Original value for manual recovery: {intent.before}")
    print("A change may affect comfort and accessibility; use the supported Windows Settings UI.")
    print("Verify the new value and user-visible behavior; stop on unexpected changes.")
    print(f"Record digest: {intent.digest}")
    print("Save this private recovery reference only; no setting is changed.")
    return input("Type RECORD to save within 120 seconds: ") == "RECORD"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("prepare")
    create.add_argument("record", type=Path)
    create.add_argument("target_alias")
    create.add_argument("desired", type=int)
    imported = commands.add_parser("prepare-proposal")
    imported.add_argument("record", type=Path)
    imported.add_argument("target_alias")
    imported.add_argument("proposal", type=Path)
    pasted = commands.add_parser("prepare-pasted")
    pasted.add_argument("record", type=Path)
    pasted.add_argument("target_alias")
    undo = commands.add_parser("prepare-undo")
    undo.add_argument("record", type=Path, help="New recovery reference")
    undo.add_argument("target_alias")
    undo.add_argument("source", type=Path, help="Original recovery reference")
    observe = commands.add_parser("inspect")
    observe.add_argument("record", type=Path)
    observe.add_argument("target_alias")
    args = parser.parse_args()
    try:
        if sys.platform != "win32":
            raise RecordError("Windows is required")
        desired: int | None = None
        if args.command == "prepare":
            desired = validate_speed(args.desired)
        elif args.command == "prepare-proposal":
            _require_terminal()
            desired = read_proposal(args.proposal)
        elif args.command == "prepare-pasted":
            desired = _paste_proposal()
        if desired is not None:
            print(f"Proposed pointer speed: {desired}. No setting will be changed.")
        if not _interactive_read_consent(args.target_alias):
            print("Declined. No record or setting changed.")
            return 0
        if args.command == "inspect":
            print(json.dumps(inspect(args.record, args.target_alias), indent=2))
        else:
            if args.command == "prepare-undo":
                intent = prepare_undo(args.source, args.record, args.target_alias, _terminal_review)
            else:
                assert desired is not None
                intent = prepare(args.record, args.target_alias, desired, _terminal_review)
            if intent is None:
                print("Declined. No record or setting changed.")
                return 0
            print("Recovery reference saved and read back. No setting changed.")
            print("Recheck the original value immediately before any manual change.")
    except (RecordError, SettingError, OSError, EOFError, KeyboardInterrupt):
        print("Operation rejected or interrupted; inspect the local record before retrying.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
