"""Read a real Windows mouse setting and prepare manual, reversible advice.

No device-write API is exposed. The caller must verify the target user/session
and obtain consent for read-only collection before using the adapter.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import sys
from ctypes import wintypes
from typing import Any

SETTING = "windows.mouse.pointer_speed"
SPI_GETMOUSESPEED = 0x0070
LOAD_LIBRARY_SEARCH_SYSTEM32 = 0x00000800


class SettingError(ValueError):
    """Unsupported or unavailable observation, not permission to improvise."""


def validate_speed(value: Any) -> int:
    if type(value) is not int or not 1 <= value <= 20:
        raise SettingError("Pointer speed must be an integer from 1 to 20")
    return value


def read_speed() -> int:
    """Query the calling Windows session's current system mouse speed."""
    if sys.platform != "win32":
        raise SettingError("Windows is required")
    try:
        library = ctypes.WinDLL("user32.dll", use_last_error=True,
                               winmode=LOAD_LIBRARY_SEARCH_SYSTEM32)
        query = library.SystemParametersInfoW
        query.argtypes = [wintypes.UINT, wintypes.UINT, wintypes.LPVOID, wintypes.UINT]
        query.restype = wintypes.BOOL
        speed = ctypes.c_int()
        if not query(SPI_GETMOUSESPEED, 0, ctypes.byref(speed), 0):
            raise SettingError("Windows did not return pointer speed")
    except OSError:
        raise SettingError("Windows pointer speed query unavailable") from None
    return validate_speed(speed.value)


def manual_plan(before: int, desired: int) -> dict[str, object]:
    """Describe a manual change; neither this object nor its contents authorize it."""
    before, desired = validate_speed(before), validate_speed(desired)
    return {
        "schema_version": 1,
        "setting": SETTING,
        "effect": "manual_advice",
        "before": before,
        "desired": desired,
        "rollback_value": before,
        "status": "no_change_needed" if before == desired else "manual_change_proposed",
        "authorization": "none",
    }


def compare_speed(expected: int, observed: int) -> dict[str, object]:
    """A value match is an observation, not proof of who changed it."""
    expected, observed = validate_speed(expected), validate_speed(observed)
    return {
        "schema_version": 1,
        "setting": SETTING,
        "expected": expected,
        "observed": observed,
        "status": "matches_expected" if expected == observed else "mismatch",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("read")
    plan = commands.add_parser("plan")
    plan.add_argument("desired", type=int)
    verify = commands.add_parser("verify")
    verify.add_argument("expected", type=int)
    args = parser.parse_args()
    try:
        if args.command == "read":
            result: dict[str, object] = {
                "schema_version": 1, "setting": SETTING, "observed": read_speed(),
            }
        elif args.command == "plan":
            desired = validate_speed(args.desired)
            result = manual_plan(read_speed(), desired)
        else:
            expected = validate_speed(args.expected)
            result = compare_speed(expected, read_speed())
    except SettingError as exc:
        print(f"Setting unavailable or invalid: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 3 if result.get("status") == "mismatch" else 0


if __name__ == "__main__":
    raise SystemExit(main())
