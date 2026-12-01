from __future__ import annotations

import copy
import csv
import io
import tempfile
import unittest
from pathlib import Path
from typing import Any

from gnome_deck.frame_comparison import ComparisonError, MAX_FRAMES
from gnome_deck.presentmon_import import MAX_CSV_BYTES, compare_captures, parse_capture


def capture(interval_us: int = 20_000, *, count: int = 121, millis: bool = False,
            pid: int = 100, change: tuple[int, int, str] | None = None,
            metric: str = "MsBetweenPresents") -> bytes:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Application", "ProcessID", "SwapChainAddress",
                     "TimeInMs" if millis else "TimeInSeconds", metric, "Ignored"])
    for i in range(count):
        elapsed = i * interval_us
        stamp = f"{elapsed // 1000}.{elapsed % 1000:03d}" if millis else f"{elapsed // 1_000_000}.{elapsed % 1_000_000:06d}"
        row = ["private.exe", str(pid), "0x0001", stamp,
               "NA" if i == 0 else f"{interval_us // 1000}.{interval_us % 1000:03d}", "ignored text"]
        if change is not None and i == change[0]:
            row[change[1]] = change[2]
        writer.writerow(row)
    return output.getvalue().encode()


def template() -> dict[str, Any]:
    return {
        "schema_version": 1, "stream": "presented", "comparable": True,
        "repeats": 3, "baseline_id": 1, "quality_objective": False,
        "constraints": {"min_fps": 50, "max_p95_us": None, "min_quality": None},
        "candidates": [
            {"id": i, "screening": "passed", "quality": None, "runs": [None] * 3}
            for i in (1, 2)
        ],
    }


class PresentMonImportTests(unittest.TestCase):
    def test_seconds_and_first_boundary(self) -> None:
        self.assertEqual(parse_capture(capture()), [20_000] * 120)
        self.assertEqual(parse_capture(capture(change=(0, 4, "0"))), [20_000] * 120)

    def test_milliseconds_legacy_case_and_bom(self) -> None:
        raw = capture(16_667, millis=True, metric="msBetweenPresents")
        self.assertEqual(parse_capture(b"\xef\xbb\xbf" + raw), [16_667] * 120)

    def test_rounding_half_up(self) -> None:
        raw = capture(20_000).replace(b",20.000,", b",20.0005,")
        self.assertEqual(parse_capture(raw), [20_001] * 120)

    def test_reject_mixed_process_chain_or_application(self) -> None:
        for column, value in ((0, "other.exe"), (1, "101"), (2, "0x2"), (2, "0x0")):
            with self.subTest(column=column, value=value), self.assertRaises(ComparisonError):
                parse_capture(capture(change=(1, column, value)))

    def test_reject_bad_intervals(self) -> None:
        for value in ("NA", "", "0", "-1", "nan", "1e10000", "60000.001"):
            with self.subTest(value=value), self.assertRaises(ComparisonError):
                parse_capture(capture(change=(2, 4, value)))

    def test_reject_gap_and_ordering(self) -> None:
        for value in ("0.01", "0.02", "0.06"):
            with self.subTest(value=value), self.assertRaises(ComparisonError):
                parse_capture(capture(change=(2, 3, value)))

    def test_reject_missing_duplicate_or_ambiguous_headers(self) -> None:
        raw = capture()
        for bad in (
            raw.replace(b"MsBetweenPresents", b"FrameTime"),
            raw.replace(b"Ignored", b"msbetweenpresents"),
            raw.replace(b"Ignored", b"TimeInMs"),
            raw.replace(b"SwapChainAddress", b"Unknown"),
        ):
            with self.assertRaises(ComparisonError):
                parse_capture(bad)

    def test_reject_generated_frames_when_tagged(self) -> None:
        raw = capture().replace(b"Ignored", b"FrameType").replace(b"ignored text", b"Application")
        self.assertEqual(len(parse_capture(raw)), 120)
        with self.assertRaises(ComparisonError):
            parse_capture(raw.replace(b",Application\r\n", b",AMD AFMF\r\n", 1))

    def test_reject_malformed_csv_and_encoding(self) -> None:
        for raw in (b"", b"\xff", b"\x00", capture() + b"bad,row\n",
                    capture().replace(b"private.exe", b'"unclosed', 1)):
            with self.assertRaises(ComparisonError):
                parse_capture(raw)

    def test_capture_limits(self) -> None:
        for raw in (capture(count=120), capture(count=MAX_FRAMES + 2), b"x" * (MAX_CSV_BYTES + 1)):
            with self.assertRaises(ComparisonError):
                parse_capture(raw)

    def test_batch_end_to_end_and_privacy(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data = template()
            before = copy.deepcopy(data)
            mappings = []
            for row_id, interval in ((1, 20_000), (2, 10_000)):
                for slot in range(1, 4):
                    path = Path(directory) / f"{row_id}-{slot}.csv"
                    path.write_bytes(capture(interval, pid=100 + slot))
                    mappings.append((row_id, slot, path))
            result = compare_captures(data, mappings)
            self.assertEqual(result["frontier_ids"], [2])
            self.assertEqual(result["candidates"][1]["fps"]["median"], 100)
            self.assertNotIn("private.exe", str(result))
            self.assertNotIn(directory, str(result))
            self.assertEqual(data, before)
            partial = compare_captures(data, mappings[:2])
            self.assertEqual(partial["frontier_ids"], [])
            self.assertEqual(partial["candidates"][0]["missing_trials"], 1)

    def test_reject_duplicate_and_invalid_mapping(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trial.csv"
            path.write_bytes(capture())
            for mappings in (
                [(1, 1, path), (1, 1, path)], [(1, 1, path), (2, 1, path)],
                [(3, 1, path)], [(1, 0, path)], [(True, 1, path)],
            ):
                with self.assertRaises(ComparisonError):
                    compare_captures(template(), mappings)

    def test_template_cannot_supply_paths_or_prefilled_trials(self) -> None:
        data = template()
        data["stream"] = "displayed"
        with self.assertRaises(ComparisonError):
            compare_captures(data, [])
        data = template()
        data["candidates"][0]["runs"][0] = [20_000] * 120
        with self.assertRaises(ComparisonError):
            compare_captures(data, [])
        data = template()
        data["candidates"][0]["runs"][0] = "private.csv"
        with self.assertRaises(ComparisonError):
            compare_captures(data, [])


if __name__ == "__main__":
    unittest.main()
