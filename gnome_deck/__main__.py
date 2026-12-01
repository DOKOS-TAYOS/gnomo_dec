"""CLI: only validate instruction files or emit a read-only routing plan."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .library import Library, LibraryError


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("validate")
    route = sub.add_parser("route")
    route.add_argument("request")
    args = parser.parse_args()
    library = Library(args.root)
    try:
        result = library.validate() if args.action == "validate" else library.route(args.request)
    except (LibraryError, OSError, UnicodeError, ValueError) as exc:
        print(f"Gnome Deck: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
