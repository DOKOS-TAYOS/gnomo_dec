"""Operator-mediated, provider-independent bridge for a single Windows read.

This CLI is not a permission broker. Run it in an independently trusted local
terminal, not in an assistant-controlled terminal or remote capture session.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from .library import Library, LibraryError
from .windows_settings import SETTING, SettingError, validate_speed

MAX_REQUEST_BYTES = 512
MAX_RESPONSE_BYTES = 1024
TIMEOUT_SECONDS = 5
ROUTE = "#SETUP"
OPERATION = SETTING
ROOT = Path(__file__).resolve().parents[1]


class BridgeError(ValueError):
    """Rejected request or unavailable observation, without raw input details."""


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise BridgeError("Duplicate JSON field")
        result[key] = value
    return result


def _decode(raw: bytes, limit: int) -> Any:
    if len(raw) > limit:
        raise BridgeError("JSON exceeds size limit")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    except (UnicodeError, RecursionError, ValueError):
        raise BridgeError("Invalid JSON") from None


def request_template() -> dict[str, object]:
    """The entire allowed request; no paths, commands or claimed consent."""
    return {"schema_version": 1, "route": ROUTE, "operation": OPERATION}


def validate_request(raw: str) -> None:
    try:
        request = _decode(raw.encode("utf-8"), MAX_REQUEST_BYTES)
    except UnicodeError:
        raise BridgeError("Invalid request encoding") from None
    if (
        type(request) is not dict
        or request.keys() != request_template().keys()
        or type(request["schema_version"]) is not int
        or request != request_template()
    ):
        raise BridgeError("Unsupported read request")


def _validate_route() -> None:
    # Resolve a fixed, task-relevant request from the trusted local registry.
    # Never accept a caller-supplied effect or route arguments.
    route = Library(ROOT).route(ROUTE + " Read Windows pointer speed")
    if (
        route.get("mode") != "route"
        or route.get("command") != ROUTE
        or route.get("domain") != "system"
        or route.get("effect_ceiling") != "authorized_read"
        or route.get("authorization") != "none"
    ):
        raise BridgeError("Canonical route does not permit this read")


def describe() -> dict[str, object]:
    """Offline discovery, with no device observation or authority."""
    _validate_route()
    return {
        "schema_version": 1,
        "request": request_template(),
        "platform": "windows",
        "scope": "calling_interactive_user_session",
        "timeout_seconds": TIMEOUT_SECONDS,
        "output": "local_review_then_manual_transfer",
        "authorization": "none",
        "execution_permitted": False,
    }


def _read_pointer_speed() -> int:
    if sys.platform != "win32":
        raise BridgeError("Windows is required")
    # Fixed trusted script, no shell, user-controlled arguments or module search.
    script = Path(__file__).resolve().with_name("windows_settings.py")
    try:
        completed = subprocess.run(
            [sys.executable, "-I", str(script), "read"],
            capture_output=True, timeout=TIMEOUT_SECONDS, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        raise BridgeError("Read unavailable or timed out") from None
    if completed.returncode != 0:
        raise BridgeError("Native read failed")
    result = _decode(completed.stdout, MAX_RESPONSE_BYTES)
    if (
        type(result) is not dict
        or result.keys() != {"schema_version", "setting", "observed"}
        or type(result["schema_version"]) is not int
        or result["schema_version"] != 1
        or result["setting"] != OPERATION
    ):
        raise BridgeError("Unexpected native result")
    try:
        return validate_speed(result["observed"])
    except SettingError:
        raise BridgeError("Invalid native observation") from None


def collect() -> dict[str, object]:
    """Review a fixed request, then perform one bounded, locally reviewed read."""
    if not all(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)):
        raise BridgeError("An independent local interactive terminal is required")
    if sys.platform != "win32":
        raise BridgeError("Windows is required")
    print("Paste the read request JSON on one line (no private information):",
          file=sys.stderr, flush=True)
    raw = sys.stdin.readline(MAX_REQUEST_BYTES + 1)
    if not raw.endswith("\n"):
        raise BridgeError("Incomplete or oversized request")
    validate_request(raw)
    _validate_route()
    print(
        "Read: Windows pointer speed (1-20), once, in this calling user session.\n"
        "Timeout: 5 seconds. No elevation, settings change, storage or upload.\n"
        "Continue only if this is your intended device/account, you have authority,\n"
        "the checkout and Python are trusted, and no assistant or remote service\n"
        "can see this terminal before you review the result.\n"
        "Type READ to consent to this exact collection, or anything else to stop:",
        file=sys.stderr, flush=True,
    )
    if sys.stdin.readline(6) != "READ\n":
        raise BridgeError("Read not approved")
    speed = _read_pointer_speed()
    return {
        "schema_version": 1,
        "operation": OPERATION,
        "scope": "calling_interactive_user_session",
        "state": "observed",
        "observed": speed,
        "authorization": "none",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("describe", "collect"))
    args = parser.parse_args()
    try:
        result = describe() if args.command == "describe" else collect()
    except (BridgeError, LibraryError, OSError, UnicodeError, KeyboardInterrupt):
        print("Read bridge stopped: request, route, consent or collection unavailable.",
              file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    if args.command == "collect":
        print("Review locally. Share only the intended result manually if you agree.",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
