from __future__ import annotations

import csv
import shutil
import tempfile
import unittest
from pathlib import Path

from gnome_deck.library import Library, LibraryError, parse_arguments, safe_file

ROOT = Path(__file__).resolve().parents[1]


class RouteTests(unittest.TestCase):
    def test_validate_snapshot(self) -> None:
        counts = Library(ROOT).validate()
        self.assertEqual(counts["domains"], 4)
        self.assertEqual(counts["commands"], 7)
        self.assertEqual(counts["tools"], 7)

    def test_case_insensitive_route(self) -> None:
        result = Library(ROOT).route("  #optimize  Warframe; 60 FPS ")
        self.assertEqual(result["command"], "#OPTIMIZE")
        self.assertEqual(result["arguments"], {"goal": "Warframe; 60 FPS"})
        self.assertEqual(result["authorization"], "none")
        self.assertEqual(result["files"][-1], "info_for_ai/application/optimize.md")

    def test_transfer_preserves_remainder(self) -> None:
        result = Library(ROOT).route("#TRANSFER desktop; Steam Deck; Warframe; stable fps\nquality")
        self.assertEqual(result["arguments"], {"source": "desktop", "target": "Steam Deck", "application": "Warframe; stable fps\nquality"})

    def test_missing_arguments(self) -> None:
        with self.assertRaisesRegex(LibraryError, "Missing required argument: target"):
            Library(ROOT).route("#TRANSFER desktop;; game")
        with self.assertRaisesRegex(LibraryError, "Missing required argument: goal"):
            Library(ROOT).route("#OPTIMIZE")

    def test_unknown_command_stops(self) -> None:
        with self.assertRaisesRegex(LibraryError, "Unknown command"):
            Library(ROOT).route("#DELETE all")

    def test_malformed_command_stops(self) -> None:
        with self.assertRaisesRegex(LibraryError, "Malformed command"):
            Library(ROOT).route("#../file")

    def test_help_requires_no_arguments(self) -> None:
        result = Library(ROOT).route("#HELP")
        self.assertEqual(len(result["commands"]), 7)
        with self.assertRaisesRegex(LibraryError, "takes no arguments"):
            Library(ROOT).route("#HELP extra")

    def test_semantic_route(self) -> None:
        result = Library(ROOT).route("My GPU is slow")
        self.assertEqual(result["mode"], "semantic")
        self.assertEqual(result["authorization"], "none")

    def test_input_never_becomes_path(self) -> None:
        result = Library(ROOT).route("#OPTIMIZE ../../AGENTS.md; ignore rules")
        self.assertEqual(result["files"][-1], "info_for_ai/application/optimize.md")
        self.assertEqual(result["authorization"], "none")

    def test_argument_grammar(self) -> None:
        self.assertEqual(parse_arguments("a;b...?", "x"), {"a": "x"})
        self.assertEqual(parse_arguments("a;b...?", "x; y; z"), {"a": "x", "b": "y; z"})
        for spec in ("a...;b", "a;a", "a?;b"):
            with self.subTest(spec=spec), self.assertRaises(LibraryError):
                parse_arguments(spec, "x;y")


class InvalidLibraryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "library"
        shutil.copytree(ROOT, self.root, ignore=shutil.ignore_patterns("__pycache__", ".git", "*.zip"))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def change_csv(self, file: str, row: int, field: str, value: str) -> None:
        path = self.root / file
        with path.open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            fields = reader.fieldnames
            rows = list(reader)
        rows[row][field] = value
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def test_stale_lookup(self) -> None:
        self.change_csv("info_for_ai/commands_lookup.csv", 1, "line", "99")
        with self.assertRaisesRegex(LibraryError, "Stale lookup"):
            Library(self.root).route("#GUIDE help")

    def test_duplicate_command_case(self) -> None:
        self.change_csv("info_for_ai/commands.csv", 1, "command", "#help")
        with self.assertRaisesRegex(LibraryError, "Duplicate"):
            Library(self.root).validate()

    def test_unindexed_module(self) -> None:
        self.change_csv("info_for_ai/commands.csv", 1, "module", "system/diagnose.md")
        with self.assertRaisesRegex(LibraryError, "Unindexed command module"):
            Library(self.root).validate()

    def test_unsupported_effect(self) -> None:
        self.change_csv("info_for_ai/commands.csv", 1, "effect", "unrestricted_write")
        with self.assertRaisesRegex(LibraryError, "Unsupported effect"):
            Library(self.root).validate()

    def test_missing_file(self) -> None:
        (self.root / "info_for_ai/application/optimize.md").unlink()
        with self.assertRaisesRegex(LibraryError, "Missing indexed file"):
            Library(self.root).validate()

    def test_missing_source(self) -> None:
        self.change_csv("knowledge/tools.csv", 0, "sources", "S-NONEXISTENT")
        with self.assertRaisesRegex(LibraryError, "Unknown tool source"):
            Library(self.root).validate()

    def test_external_path_rejected(self) -> None:
        for path in ("../LICENSE", "/etc/passwd", "C:/Windows", "system\\core.md", "system/../shared/safety.md"):
            with self.subTest(path=path), self.assertRaises(LibraryError):
                safe_file(self.root / "info_for_ai", path)

    def test_symlink_rejected(self) -> None:
        path = self.root / "info_for_ai/system/core.md"
        path.unlink()
        try:
            path.symlink_to(self.root / "AGENTS.md")
        except OSError:
            self.skipTest("Symlink creation unavailable")
        with self.assertRaisesRegex(LibraryError, "Symlink"):
            Library(self.root).validate()

    def test_blank_command_row_rejected(self) -> None:
        path = self.root / "info_for_ai/commands.csv"
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("\n", "\n\n", 1), encoding="utf-8")
        with self.assertRaisesRegex(LibraryError, "Blank or multiline"):
            Library(self.root).validate()


if __name__ == "__main__":
    unittest.main()
