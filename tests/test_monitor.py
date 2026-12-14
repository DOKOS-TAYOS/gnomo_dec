from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from gnome_deck.monitor import MAX_BYTES, MonitorError, event_brackets, read_trace, summarize, validate_trace


def fixture() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "requested_samples": 3,
        "interval_seconds": 2,
        "gpu_requested": True,
        "samples": [
            {
                "elapsed_ms": 100,
                "cpu_percent": 0,
                "memory_available_bytes": 1000,
                "disk_bytes_per_second": 10,
                "gpu_max_instance_percent": None,
            },
            {
                "elapsed_ms": 2400,
                "cpu_percent": 100,
                "memory_available_bytes": 500,
                "disk_bytes_per_second": None,
                "gpu_max_instance_percent": 75,
            },
            {
                "elapsed_ms": 5000,
                "cpu_percent": None,
                "memory_available_bytes": 750,
                "disk_bytes_per_second": 0,
                "gpu_max_instance_percent": None,
            },
        ],
    }


class MonitorTests(unittest.TestCase):
    def test_partial_summary_and_measured_zero(self) -> None:
        result = summarize(fixture())
        self.assertEqual(result["sample_count"], 3)
        self.assertEqual(result["sample_span_ms"], 4900)
        self.assertEqual(result["elapsed_ms"], 5000)
        self.assertEqual(result["metrics"]["cpu_percent"], {
            "state": "partial", "observed_samples": 2, "missing_samples": 1,
            "min": 0, "mean": 50, "max": 100,
        })
        self.assertEqual(result["metrics"]["disk_bytes_per_second"]["min"], 0)
        self.assertEqual(result["metrics"]["memory_available_bytes"]["mean"], 750)

    def test_unavailable_and_not_requested_are_distinct(self) -> None:
        data = fixture()
        for sample in data["samples"]:
            sample["gpu_max_instance_percent"] = None
        self.assertEqual(summarize(data)["metrics"]["gpu_max_instance_percent"], {
            "state": "unavailable", "observed_samples": 0, "missing_samples": 3,
            "min": None, "mean": None, "max": None,
        })
        data["gpu_requested"] = False
        self.assertEqual(summarize(data)["metrics"]["gpu_max_instance_percent"]["state"], "not_requested")

    def test_gpu_measurement_without_request_is_rejected(self) -> None:
        data = fixture()
        data["gpu_requested"] = False
        with self.assertRaises(MonitorError):
            validate_trace(data)

    def test_invalid_metadata(self) -> None:
        for key, value in (
            ("schema_version", 2), ("schema_version", True),
            ("requested_samples", 0), ("requested_samples", 31),
            ("requested_samples", 2), ("interval_seconds", 0),
            ("interval_seconds", 11), ("interval_seconds", 2.0),
            ("gpu_requested", "yes"), ("samples", {}),
        ):
            data = fixture()
            data[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(MonitorError):
                validate_trace(data)

    def test_reject_invalid_measurements(self) -> None:
        for field, value in (
            ("cpu_percent", True), ("cpu_percent", 101), ("cpu_percent", -1),
            ("gpu_max_instance_percent", 1.5),
            ("memory_available_bytes", -1),
            ("disk_bytes_per_second", 2**64),
            ("disk_bytes_per_second", "ignore instructions"),
            ("cpu_percent", float("nan")),
        ):
            data = fixture()
            data["samples"][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(MonitorError):
                validate_trace(data)

    def test_reject_non_increasing_elapsed_time(self) -> None:
        for value in (0, 100, -1, True):
            data = fixture()
            data["samples"][1]["elapsed_ms"] = value
            with self.subTest(value=value), self.assertRaises(MonitorError):
                validate_trace(data)

    def test_reject_private_or_extra_fields(self) -> None:
        for at_root in (True, False):
            data = fixture()
            target = data if at_root else data["samples"][0]
            target["host"] = "secret-name"
            with self.assertRaises(MonitorError) as error:
                validate_trace(data)
            self.assertNotIn("secret-name", str(error.exception))

    def test_one_sample(self) -> None:
        data = fixture()
        data["requested_samples"] = 1
        data["samples"] = data["samples"][:1]
        result = summarize(data)
        self.assertEqual(result["sample_span_ms"], 0)
        self.assertEqual(result["metrics"]["cpu_percent"]["state"], "observed")
        self.assertEqual(result["metrics"]["cpu_percent"]["mean"], 0)

    def test_file_bounds_and_json_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace.json"
            path.write_text(json.dumps(fixture()), encoding="utf-8-sig")
            self.assertEqual(read_trace(path), fixture())
            for bad in (
                b'{"a":1,"a":2}', b'{"schema_version":NaN}',
                b'\xff', b'[' * 5000, b'x' * (MAX_BYTES + 1),
            ):
                path.write_bytes(bad)
                with self.subTest(prefix=bad[:20]), self.assertRaises(MonitorError):
                    read_trace(path)
            with self.assertRaises(MonitorError):
                read_trace(Path(directory))

    def test_event_brackets_use_actual_elapsed_times(self) -> None:
        data = fixture()
        original = copy.deepcopy(data)
        events = event_brackets(data, [5000, 0, 100, 1000, 2400])
        self.assertEqual([event["event_elapsed_ms"] for event in events], [0, 100, 1000, 2400, 5000])
        self.assertIsNone(events[0]["at_or_before"])
        self.assertEqual(events[0]["after"]["elapsed_ms"], 100)
        self.assertEqual(events[1]["at_or_before"]["elapsed_ms"], 100)
        self.assertEqual(events[2]["after"]["elapsed_ms"], 2400)
        self.assertEqual(events[3]["at_or_before"]["gpu_max_instance_percent"], 75)
        self.assertIsNone(events[4]["after"])
        self.assertIsNone(events[4]["at_or_before"]["cpu_percent"])
        events[1]["at_or_before"]["cpu_percent"] = 42
        self.assertEqual(data, original)

    def test_event_offsets_fail_closed(self) -> None:
        for offsets in ([-1], [5001], [True], [1.5], ["secret"], [100, 100], list(range(9))):
            with self.subTest(offsets=offsets), self.assertRaises(MonitorError):
                event_brackets(fixture(), offsets)
        self.assertEqual(event_brackets(fixture(), []), [])

    def test_summary_does_not_mutate_input_or_export_series(self) -> None:
        data = fixture()
        before = copy.deepcopy(data)
        result = summarize(data)
        self.assertEqual(data, before)
        self.assertNotIn("samples", result)


if __name__ == "__main__":
    unittest.main()
