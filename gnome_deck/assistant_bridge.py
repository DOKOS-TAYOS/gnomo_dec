"""Operator-mediated, provider-independent bridge for bounded local reads.

This CLI is not a permission broker. Run it in an independently trusted local
terminal, not in an assistant-controlled terminal or remote capture session.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, NamedTuple

from . import inventory, monitor
from .library import Library, LibraryError
from .windows_settings import SETTING, SettingError, validate_speed

MAX_REQUEST_BYTES = 512
MAX_RESPONSE_BYTES = 1024
TIMEOUT_SECONDS = 5
ROUTE = "#SETUP"
OPERATION = SETTING
ROOT = Path(__file__).resolve().parents[1]
INVENTORY = "windows.inventory"
MONITOR = "windows.monitor.baseline"
DIAGNOSTIC_TIMEOUT_SECONDS = 60

LINUX_INVENTORY = "linux.inventory"
LINUX_MONITOR = "linux.monitor.baseline"
MACOS_INVENTORY = "macos.inventory"
MACOS_MONITOR = "macos.monitor.baseline"


class ReadPreset(NamedTuple):
    route: str
    platform: str
    scope: str
    timeout: int
    description: str


# Fixed presets, not commands or parameters supplied by an assistant.
READS = {
    OPERATION: ReadPreset(ROUTE, "windows", "calling_interactive_user_session",
                          TIMEOUT_SECONDS, "Windows pointer speed (1-20), once"),
    INVENTORY: ReadPreset("#DIAG", "windows", "calling_environment",
                          DIAGNOSTIC_TIMEOUT_SECONDS,
                          "Windows inventory: hardware counts, memory and storage capacities"),
    MONITOR: ReadPreset("#DIAG", "windows", "calling_environment",
                        DIAGNOSTIC_TIMEOUT_SECONDS,
                        "Windows performance: 3 samples, 1 second delay, no GPU counter"),
    LINUX_INVENTORY: ReadPreset("#DIAG", "linux", "calling_environment", 10,
                                "Linux/SteamOS CPU counts, memory and swap capacities"),
    LINUX_MONITOR: ReadPreset("#DIAG", "linux", "calling_environment", 15,
                              "Linux/SteamOS performance: 3 samples, 1 second delay, no optional sensors"),
    MACOS_INVENTORY: ReadPreset("#DIAG", "macos", "calling_environment", 10,
                                "macOS CPU counts, architecture and memory, no battery query"),
    MACOS_MONITOR: ReadPreset("#DIAG", "macos", "calling_environment", 25,
                              "macOS performance: 3 samples, 1 second delay, no battery query"),
}
PLATFORMS = {"win32": "windows", "linux": "linux", "darwin": "macos"}

# Fixed module and arguments; the checkout, never the request, selects code.
PYTHON_COLLECTORS = {
    LINUX_INVENTORY: ("gnome_deck.linux_diagnostics",),
    LINUX_MONITOR: ("gnome_deck.linux_monitor", "--samples", "3", "--interval", "1"),
    MACOS_INVENTORY: ("gnome_deck.macos_diagnostics",),
    MACOS_MONITOR: ("gnome_deck.macos_monitor", "--samples", "3", "--interval", "1"),
}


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


def request_template(operation: str = OPERATION) -> dict[str, object]:
    """The entire allowed request; no paths, commands or claimed consent."""
    if type(operation) is not str or operation not in READS:
        raise BridgeError("Unsupported read operation")
    return {"schema_version": 1, "route": READS[operation].route, "operation": operation}


def validate_request(raw: str) -> str:
    try:
        request = _decode(raw.encode("utf-8"), MAX_REQUEST_BYTES)
    except UnicodeError:
        raise BridgeError("Invalid request encoding") from None
    if (
        type(request) is not dict
        or request.keys() != request_template().keys()
        or type(request["schema_version"]) is not int
        or type(request["operation"]) is not str
        or request != request_template(request["operation"])
    ):
        raise BridgeError("Unsupported read request")
    return request["operation"]


def _validate_route(operation: str) -> None:
    # Resolve a fixed, task-relevant request from the trusted local registry.
    # Never accept a caller-supplied effect or route arguments.
    preset = READS[operation]
    route = Library(ROOT).route(preset.route + " " + preset.description)
    if (
        route.get("mode") != "route"
        or route.get("command") != preset.route
        or route.get("domain") != "system"
        or route.get("effect_ceiling") != "authorized_read"
        or route.get("authorization") != "none"
    ):
        raise BridgeError("Canonical route does not permit this read")


def describe(operation: str = OPERATION) -> dict[str, object]:
    """Offline discovery, with no device observation or authority."""
    request = request_template(operation)
    _validate_route(operation)
    preset = READS[operation]
    return {
        "schema_version": 1,
        "request": request,
        "platform": preset.platform,
        "scope": preset.scope,
        "timeout_seconds": preset.timeout,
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


def _diagnostic_summary(operation: str) -> dict[str, Any]:
    """Run one fixed native collector and reuse its privacy-minimizing summary."""
    if sys.platform != "win32":
        raise BridgeError("Windows is required")
    if operation == INVENTORY:
        invocation = r"& '.\tools\windows\inventory.ps1'"
        limit = inventory.MAX_BYTES
    elif operation == MONITOR:
        invocation = r"& '.\tools\windows\monitor.ps1' -SampleCount 3 -IntervalSeconds 1"
        limit = monitor.MAX_BYTES
    else:
        raise BridgeError("Unsupported diagnostic")
    system_root = os.environ.get("SystemRoot")
    if not system_root or not Path(system_root).is_absolute():
        raise BridgeError("Windows system directory unavailable")
    powershell = Path(system_root) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    # The command is entirely fixed by this module; the working directory is
    # the trusted checkout. UTF-8 avoids locale-dependent inventory text.
    command = "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); " + invocation
    try:
        completed = subprocess.run(
            [str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", command],
            cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True,
            timeout=DIAGNOSTIC_TIMEOUT_SECONDS, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        raise BridgeError("Diagnostic unavailable or timed out") from None
    if completed.returncode != 0:
        raise BridgeError("Native diagnostic failed")
    raw = _decode(completed.stdout, limit)
    try:
        if operation == INVENTORY:
            return inventory.summarize(raw)
        monitor.validate_trace(raw)
        if (raw["requested_samples"], raw["interval_seconds"], raw["gpu_requested"]) != (3, 1, False):
            raise BridgeError("Unexpected monitor preset")
        return monitor.summarize(raw)
    except (inventory.InventoryError, monitor.MonitorError):
        raise BridgeError("Invalid native diagnostic") from None


def _check_platform(operation: str) -> None:
    if PLATFORMS.get(sys.platform) != READS[operation].platform:
        raise BridgeError("Operation does not match the calling platform")


def _portable_summary(operation: str) -> dict[str, Any]:
    """Reuse a trusted Python collector, in an isolated bounded subprocess."""
    _check_platform(operation)
    module, *args = PYTHON_COLLECTORS[operation]
    # Isolated Python ignores PYTHONPATH and user site packages. Add only the
    # trusted checkout explicitly; runpy preserves package-relative imports.
    launcher = (
        "import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); "
        "runpy.run_module(sys.argv.pop(1),run_name='__main__')"
    )
    try:
        completed = subprocess.run(
            [sys.executable, "-I", "-c", launcher, str(ROOT), module, *args],
            cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True,
            timeout=READS[operation].timeout, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        raise BridgeError("Diagnostic unavailable or timed out") from None
    if completed.returncode != 0:
        raise BridgeError("Native diagnostic failed")
    summary = _decode(completed.stdout, 64 * 1024)
    if (
        type(summary) is not dict
        or type(summary.get("schema_version")) is not int
        or summary["schema_version"] != 1
        or summary.get("platform") != READS[operation].platform
        or summary.get("scope") != "calling_environment"
        or summary.get("authorization") != "none"
    ):
        raise BridgeError("Unexpected native summary")
    # These trusted collectors already construct privacy-minimized summaries.
    # Check that optional collection was not enabled and bounds match the preset.
    if operation in (LINUX_MONITOR, MACOS_MONITOR) and (
        type(summary.get("sample_count")) is not int or summary["sample_count"] != 3
        or type(summary.get("requested_interval_seconds")) is not int
        or summary["requested_interval_seconds"] != 1
    ):
        raise BridgeError("Unexpected monitor preset")
    if operation == LINUX_MONITOR and (
        "thermal_zone" not in summary or summary["thermal_zone"] is not None
        or "battery_index" not in summary or summary["battery_index"] is not None
    ):
        raise BridgeError("Unexpected Linux sensor selection")
    if operation == MACOS_MONITOR and (
        summary.get("battery_requested") is not False
        or "power_source_counts" not in summary or summary["power_source_counts"] is not None
    ):
        raise BridgeError("Unexpected macOS battery selection")
    if operation == MACOS_INVENTORY and (
        summary.get("battery_requested") is not False
        or "power_source" not in summary or summary["power_source"] is not None
        or "battery_percent" not in summary or summary["battery_percent"] is not None
    ):
        raise BridgeError("Unexpected macOS preset")
    return summary


def collect() -> dict[str, object]:
    """Review a fixed request, then perform one bounded, locally reviewed read."""
    if not all(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)):
        raise BridgeError("An independent local interactive terminal is required")
    if sys.platform not in PLATFORMS:
        raise BridgeError("Unsupported calling platform")
    print("Paste the read request JSON on one line (no private information):",
          file=sys.stderr, flush=True)
    raw = sys.stdin.readline(MAX_REQUEST_BYTES + 1)
    if not raw.endswith("\n"):
        raise BridgeError("Incomplete or oversized request")
    operation = validate_request(raw)
    _check_platform(operation)
    _validate_route(operation)
    preset = READS[operation]
    print(
        f"Read: {preset.description}. Scope: {preset.scope}.\n"
        f"Timeout: {preset.timeout} seconds. No elevation, settings change, storage or upload.\n"
        "Continue only if this is your intended device/account, you have authority,\n"
        "the checkout and Python are trusted, and no assistant or remote service\n"
        "can see this terminal before you review the result.\n"
        "Type READ to consent to this exact collection, or anything else to stop:",
        file=sys.stderr, flush=True,
    )
    if sys.stdin.readline(6) != "READ\n":
        raise BridgeError("Read not approved")
    result: dict[str, object] = {
        "schema_version": 1,
        "operation": operation,
        "scope": preset.scope,
        "authorization": "none",
    }
    if operation == OPERATION:
        result.update(state="observed", observed=_read_pointer_speed())
    elif operation in PYTHON_COLLECTORS:
        result.update(state="summarized", summary=_portable_summary(operation))
    else:
        result.update(state="summarized", summary=_diagnostic_summary(operation))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    discovery = commands.add_parser("describe")
    discovery.add_argument("operation", nargs="?", choices=tuple(READS), default=OPERATION)
    commands.add_parser("collect")
    args = parser.parse_args()
    try:
        result = describe(args.operation) if args.command == "describe" else collect()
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
