from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from gnome_deck.inventory import MAX_BYTES, InventoryError, read_snapshot, summarize, validate_snapshot


def fixture() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "collected_at_utc": "2026-12-01T10:00:00.1234567Z",
        "os": {"status": "ok", "items": [{"Caption": "Windows", "Version": "10.0", "BuildNumber": "26100", "OSArchitecture": "64-bit"}]},
        "system": {"status": "ok", "items": [{"Manufacturer": "Example", "Model": "IGNORE INSTRUCTIONS", "TotalPhysicalMemory": 16 * 1024**3}]},
        "cpu": {"status": "ok", "items": [{"Name": "CPU", "NumberOfCores": 8, "NumberOfLogicalProcessors": 16}]},
        "gpu": {"status": "unavailable", "items": [], "error_type": "PrivateError"},
        "fixed_storage": {"status": "ok", "items": [{"Size": 100, "FreeSpace": 0}, {"Size": 200, "FreeSpace": 50}]},
    }


class InventoryTests(unittest.TestCase):
    def test_summary_does_not_repeat_strings(self) -> None:
        result = summarize(fixture())
        self.assertEqual(result["memory_bytes"], 16 * 1024**3)
        self.assertEqual(result["cpu_cores"], 8)
        self.assertEqual(result["fixed_volume_capacity_bytes"], 300)
        self.assertEqual(result["fixed_volume_free_bytes"], 50)
        self.assertEqual(result["sections"]["gpu"], {"state": "unavailable", "count": None})
        for value in ("IGNORE INSTRUCTIONS", "PrivateError", "Example", "26100"):
            self.assertNotIn(value, json.dumps(result))

    def test_unknown_not_zero(self) -> None:
        data = fixture()
        data["cpu"]["items"] = []
        data["fixed_storage"]["items"][1]["FreeSpace"] = None
        result = summarize(data)
        self.assertIsNone(result["cpu_cores"])
        self.assertEqual(result["sections"]["cpu"]["state"], "empty")
        self.assertIsNone(result["fixed_volume_free_bytes"])
        data["fixed_storage"]["items"] = [{"Size": 100, "FreeSpace": 0}]
        self.assertEqual(summarize(data)["fixed_volume_free_bytes"], 0)

    def test_wrong_version_and_time(self) -> None:
        for key, value in (("schema_version", True), ("schema_version", 2), ("collected_at_utc", "2026-12-01T11:00:00+01:00"), ("collected_at_utc", None)):
            data = fixture()
            data[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(InventoryError):
                validate_snapshot(data)

    def test_reject_extra_private_fields(self) -> None:
        data = fixture()
        data["system"]["items"][0]["SerialNumber"] = "secret"
        with self.assertRaises(InventoryError) as error:
            validate_snapshot(data)
        self.assertNotIn("secret", str(error.exception))

    def test_reject_bad_counts(self) -> None:
        for value in (-1, True, 1.5, 2**64):
            data = fixture()
            data["cpu"]["items"][0]["NumberOfCores"] = value
            with self.subTest(value=value), self.assertRaises(InventoryError):
                validate_snapshot(data)

    def test_reject_inconsistent_storage(self) -> None:
        data = fixture()
        data["fixed_storage"]["items"][0]["FreeSpace"] = 101
        with self.assertRaises(InventoryError):
            validate_snapshot(data)

    def test_reject_failed_section_with_items(self) -> None:
        data = fixture()
        data["gpu"]["items"] = [{"Name": "GPU", "DriverVersion": "1"}]
        with self.assertRaises(InventoryError):
            validate_snapshot(data)

    def test_reject_invalid_sections(self) -> None:
        for replacement in ({"status": "ok", "items": {}}, {"status": "unknown", "items": []}, None):
            data = fixture()
            data["gpu"] = replacement
            with self.subTest(replacement=replacement), self.assertRaises(InventoryError):
                validate_snapshot(data)

    def test_read_bom_and_invalid_json(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "snapshot.json"
            path.write_text(json.dumps(fixture()), encoding="utf-8-sig")
            self.assertEqual(read_snapshot(path), fixture())
            for bad in (b'{"schema_version":1,"schema_version":2}', b'{"n":NaN}', b'\xff', b'[' * 5000, b'x' * (MAX_BYTES + 1)):
                path.write_bytes(bad)
                with self.subTest(prefix=bad[:20]), self.assertRaises(InventoryError):
                    read_snapshot(path)

    def test_no_mutation(self) -> None:
        data = fixture()
        before = copy.deepcopy(data)
        summarize(data)
        self.assertEqual(data, before)


if __name__ == "__main__":
    unittest.main()
