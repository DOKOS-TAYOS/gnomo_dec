"""Validate the public instruction library without running device operations."""
from __future__ import annotations

import csv
import re
from datetime import date
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

Row = dict[str, str]
COMMAND = re.compile(r"#[A-Z][A-Z0-9_]*\Z", re.IGNORECASE | re.ASCII)
IDENTIFIER = re.compile(r"[a-z][a-z0-9_]*\Z", re.ASCII)
ARGUMENT = re.compile(r"([a-z][a-z0-9_]*)(\.\.\.)?(\?)?\Z", re.ASCII)
SOURCE_ID = re.compile(r"S-[A-Z0-9-]+\Z", re.ASCII)
EFFECTS = {"read", "manual_advice", "authorized_read"}
SHARED = ["AGENTS.md", "info_for_ai/shared/safety.md", "info_for_ai/shared/interaction.md"]


class LibraryError(ValueError):
    """Invalid library or compact command; callers must stop rather than guess."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise LibraryError(message)


def safe_file(base: Path, relative: str) -> Path:
    """Resolve a portable, nonescaping indexed path; reject symlink components."""
    path = PurePosixPath(relative)
    require(bool(relative) and not path.is_absolute() and "\\" not in relative
            and ":" not in relative and all(p not in {"", ".", ".."} for p in relative.split("/")),
            f"Invalid indexed path: {relative!r}")
    current = base
    for part in path.parts:
        current = current / part
        require(not current.is_symlink(), f"Symlink in indexed path: {relative}")
    require(current.is_file(), f"Missing indexed file: {relative}")
    require(current.resolve().is_relative_to(base.resolve()), f"Escaping indexed path: {relative}")
    return current


def read_table(base: Path, relative: str, fields: tuple[str, ...]) -> list[Row]:
    file = safe_file(base, relative)
    try:
        with file.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            require(reader.fieldnames == list(fields), f"Invalid header: {relative}")
            result: list[Row] = []
            for i, row in enumerate(reader, 2):
                require(reader.line_num == i, f"Blank or multiline row: {relative}:{i}")
                require(None not in row and all(v is not None for v in row.values()),
                        f"Invalid CSV row: {relative}:{i}")
                require(all(v == v.strip() for v in row.values()), f"Untrimmed field: {relative}:{i}")
                result.append(row)
            require(reader.line_num == len(result) + 1, f"Blank or multiline row: {relative}")
            return result
    except (OSError, UnicodeError, csv.Error) as exc:
        raise LibraryError(f"Cannot read {relative}: {exc}") from exc


def keyed(rows: list[Row], field: str, label: str) -> dict[str, Row]:
    output: dict[str, Row] = {}
    for row in rows:
        key = row[field].casefold()
        require(bool(key) and key not in output, f"Duplicate/empty {label}: {row[field]!r}")
        output[key] = row
    return output


def argument_spec(spec: str) -> list[tuple[str, bool, bool]]:
    if not spec:
        return []
    args: list[tuple[str, bool, bool]] = []
    parts = spec.split(";")
    for i, part in enumerate(parts):
        match = ARGUMENT.fullmatch(part)
        require(match is not None, f"Invalid argument declaration: {part!r}")
        assert match is not None
        name, variadic, optional = match.groups()
        require(not variadic or i == len(parts) - 1, "Variadic argument must be last")
        require(not any(a[0] == name for a in args), f"Duplicate argument: {name}")
        require(not args or not args[-1][2] or bool(optional), "Required argument after optional")
        args.append((name, bool(variadic), bool(optional)))
    return args


def parse_arguments(spec: str, raw: str) -> dict[str, str]:
    args = argument_spec(spec)
    if not args:
        require(not raw.strip(), "This command takes no arguments")
        return {}
    values = raw.split(";", len(args) - 1) if args[-1][1] else raw.split(";")
    require(len(values) <= len(args), "Too many arguments")
    result: dict[str, str] = {}
    for i, (name, _, optional) in enumerate(args):
        value = values[i].strip() if i < len(values) else ""
        require(bool(value) or optional, f"Missing required argument: {name}")
        if value:
            result[name] = value
    return result


class Library:
    """Read and validate canonical tables. A route is a reading plan, not authority."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.ai = self.root / "info_for_ai"
        self.knowledge = self.root / "knowledge"
        self.domains: dict[str, Row] = {}
        self.modules: dict[str, set[str]] = {}
        self.commands: list[Row] = []
        self.lookup: dict[str, Row] = {}

    def validate(self) -> dict[str, int]:
        for path in SHARED + ["README.md", "LICENSE", "BOOTSTRAP.md", "PUBLIC_PROJECT_INSTRUCTIONS.md"]:
            safe_file(self.root, path)
        require(not self.ai.is_symlink() and not self.knowledge.is_symlink(), "Symlinked library root")
        domains = read_table(self.ai, "domains.csv", ("domain", "core", "index", "description"))
        self.domains = keyed(domains, "domain", "domain")
        self.modules = {}
        for domain in domains:
            name = domain["domain"]
            require(IDENTIFIER.fullmatch(name) is not None, f"Invalid domain: {name}")
            for field in ("core", "index"):
                require(domain[field].startswith(name + "/"), f"Wrong domain ownership: {domain[field]}")
                safe_file(self.ai, domain[field])
            entries = read_table(self.ai, domain["index"], ("id", "path", "description"))
            keyed(entries, "id", "module ID")
            paths: set[str] = set()
            for entry in entries:
                path = entry["path"]
                require(IDENTIFIER.fullmatch(entry["id"]) is not None, "Invalid module ID")
                require(path.startswith(name + "/") and path.endswith(".md") and path != domain["core"],
                        f"Wrong module ownership: {path}")
                require(path.casefold() not in {p.casefold() for p in paths}, f"Duplicate module path: {path}")
                safe_file(self.ai, path)
                paths.add(path)
            self.modules[name] = paths
        self.commands = read_table(self.ai, "commands.csv", ("command", "mode", "domain", "module", "arguments", "effect", "description"))
        commands = keyed(self.commands, "command", "command")
        for row in self.commands:
            command = row["command"]
            require(COMMAND.fullmatch(command) is not None, f"Invalid command: {command}")
            require(row["effect"] in EFFECTS, f"Unsupported effect: {command}")
            argument_spec(row["arguments"])
            if row["mode"] == "help":
                require(command.upper() == "#HELP" and row["effect"] == "read" and not any(row[k] for k in ("domain", "module", "arguments")),
                        "Invalid help contract")
            else:
                require(row["mode"] == "route", f"Unknown mode: {command}")
                require(row["domain"] in self.modules and row["module"] in self.modules[row["domain"]],
                        f"Unindexed command module: {command}")
        require("#help" in commands, "Missing #HELP")
        self.lookup = keyed(read_table(self.ai, "commands_lookup.csv", ("command", "line")), "command", "lookup command")
        require(self.lookup.keys() == commands.keys(), "Lookup and canonical commands differ")
        for i, row in enumerate(self.commands, 2):
            require(self.lookup[row["command"].casefold()]["line"] == str(i), f"Stale lookup: {row['command']}")
        guides = read_table(self.knowledge, "index.csv", ("id", "path", "description"))
        keyed(guides, "id", "guide ID")
        keyed(guides, "path", "guide path")
        sources = read_table(self.knowledge, "sources.csv", ("id", "publisher", "title", "url", "access_date", "status", "notes"))
        source_map = keyed(sources, "id", "source ID")
        for row in sources:
            require(SOURCE_ID.fullmatch(row["id"]) is not None, f"Invalid source ID: {row['id']}")
            url = urlsplit(row["url"])
            require(url.scheme == "https" and bool(url.hostname) and url.username is None and url.password is None,
                    f"Invalid source URL: {row['id']}")
            try:
                date.fromisoformat(row["access_date"])
            except ValueError as exc:
                raise LibraryError(f"Invalid source date: {row['id']}") from exc
            require(row["status"] in {"read", "access_blocked", "pending_review"}, f"Invalid source status: {row['id']}")
        for guide in guides:
            require(IDENTIFIER.fullmatch(guide["id"]) is not None and guide["path"].startswith("guides/") and guide["path"].endswith(".md"), "Invalid guide entry")
            content = safe_file(self.knowledge, guide["path"]).read_text(encoding="utf-8")
            for source in re.findall(r"\[(S-[A-Z0-9-]+)\]", content):
                require(source.casefold() in source_map, f"Unknown guide source: {source}")
        tools = read_table(self.knowledge, "tools.csv", ("id", "name", "kind", "capability", "compatibility", "license", "privileges", "effect", "sources", "limitations"))
        keyed(tools, "id", "tool ID")
        for tool in tools:
            require(IDENTIFIER.fullmatch(tool["id"]) is not None, "Invalid tool ID")
            require(tool["kind"] in {"native", "optional", "reference"}, f"Unexpected dependency category: {tool['id']}")
            require(all(tool.values()), f"Incomplete tool entry: {tool['id']}")
            for source in tool["sources"].split(";"):
                require(source.casefold() in source_map, f"Unknown tool source: {source}")
        return {"domains": len(domains), "modules": sum(map(len, self.modules.values())), "commands": len(commands), "guides": len(guides), "tools": len(tools), "sources": len(sources)}

    def route(self, request: str) -> dict[str, object]:
        # Full offline validation is intentional for the developer/local CLI. Remote chat
        # consumers use the bounded lookup and selected file reads in AGENTS.md instead.
        self.validate()
        parts = request.strip().split(maxsplit=1)
        require(bool(parts), "Empty request")
        token, raw = parts[0], parts[1] if len(parts) > 1 else ""
        if not token.startswith("#"):
            return {"mode": "semantic", "files": [*SHARED, "info_for_ai/domains.csv"], "request": request.strip(), "authorization": "none"}
        require(COMMAND.fullmatch(token) is not None, f"Malformed command: {token}")
        require(token.casefold() in self.lookup, f"Unknown command: {token}; use #HELP")
        row = self.commands[int(self.lookup[token.casefold()]["line"]) - 2]
        try:
            arguments = parse_arguments(row["arguments"], raw)
        except LibraryError as exc:
            usage = " ".join(filter(None, (row["command"], row["arguments"])))
            raise LibraryError(f"{exc}. Usage: {usage}") from exc
        if row["mode"] == "help":
            return {"mode": "help", "commands": self.commands, "authorization": "none"}
        domain = self.domains[row["domain"]]
        files = [*SHARED, "info_for_ai/commands_lookup.csv", "info_for_ai/commands.csv",
                 "info_for_ai/domains.csv", *(f"info_for_ai/{domain[k]}" for k in ("core", "index")), f"info_for_ai/{row['module']}"]
        return {"mode": "route", "command": row["command"], "arguments": arguments, "domain": row["domain"], "effect_ceiling": row["effect"], "files": files, "authorization": "none"}
