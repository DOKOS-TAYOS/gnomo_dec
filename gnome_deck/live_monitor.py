"""Run the reviewed Windows monitor in a bounded child process, not a service."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from .monitor import MAX_SAMPLES, MonitorError, parse_trace, summarize

MAX_TIMEOUT_SECONDS = 900


def collector_command(samples: int, interval_seconds: int, gpu: bool) -> list[str]:
    """Build the fixed local Windows command; never accept an arbitrary executable."""
    if sys.platform != "win32":
        raise MonitorError("Live collector requires Windows")
    root = Path(os.environ.get("SystemRoot", ""))
    executable = root / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    script = Path(__file__).resolve().parents[1] / "tools" / "windows" / "monitor.ps1"
    if not root.is_absolute() or not executable.is_file() or not script.is_file():
        raise MonitorError("Expected Windows PowerShell or repository collector unavailable")
    command = [
        str(executable), "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(script),
        "-SampleCount", str(samples), "-IntervalSeconds", str(interval_seconds),
    ]
    if gpu:
        command.append("-IncludeGpu")
    return command


def capture(samples: int, interval_seconds: int, gpu: bool, timeout_seconds: int) -> dict[str, Any]:
    """Collect a complete validated numeric trace within a bounded subprocess wait."""
    if (
        type(samples) is not int or not 1 <= samples <= MAX_SAMPLES
        or type(interval_seconds) is not int or not 1 <= interval_seconds <= 10
        or type(gpu) is not bool
        or type(timeout_seconds) is not int or not 1 <= timeout_seconds <= MAX_TIMEOUT_SECONDS
        or timeout_seconds <= (samples - 1) * interval_seconds
    ):
        raise MonitorError("Invalid capture bounds or insufficient timeout")
    command = collector_command(samples, interval_seconds, gpu)
    try:
        process = subprocess.run(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=timeout_seconds, check=False,
        )
    except subprocess.TimeoutExpired:
        # subprocess.run kills and waits for its direct child on timeout.
        raise MonitorError("Capture timed out; no complete trace available") from None
    except OSError:
        raise MonitorError("Could not start the Windows collector") from None
    if process.returncode != 0:
        raise MonitorError("Windows collector failed; no trace accepted")
    trace = parse_trace(process.stdout)
    if (
        trace["requested_samples"] != samples
        or trace["interval_seconds"] != interval_seconds
        or trace["gpu_requested"] != gpu
    ):
        raise MonitorError("Collector output does not match the requested capture")
    return trace


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=6)
    parser.add_argument("--interval-seconds", type=int, default=2)
    parser.add_argument("--gpu", action="store_true")
    parser.add_argument("--timeout-seconds", type=int, required=True)
    parser.add_argument("--raw", action="store_true", help="Emit complete numeric trace for local review only")
    args = parser.parse_args()
    try:
        trace = capture(args.samples, args.interval_seconds, args.gpu, args.timeout_seconds)
        result = trace if args.raw else summarize(trace)
    except KeyboardInterrupt:
        print("Capture interrupted; no complete trace accepted", file=sys.stderr)
        return 130
    except MonitorError as exc:
        print(f"Capture rejected: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
