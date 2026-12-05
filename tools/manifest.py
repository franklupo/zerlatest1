# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The manifest of a package: the file that makes a folder a package, and where each value the bot reads is in it.
# [manifest] of zerla.toml says both; without it, the maola.toml of Maola. Standard library only (tomllib, json), and
# no code of the registry: a mapping, nothing else.
#
# The bot reads a manifest as the shape of maola.toml (read()): each field at its place in maola.toml, whatever its
# place in the file of the package; source() turns a place of maola.toml back into the place of the file, for an
# answer that names what the author wrote.
import json, re, tomllib

# The file that makes a folder a package, when [manifest] names none.
FILE = "maola.toml"
FORMATS = ("toml", "json")
# Each field the bot reads, and its place in maola.toml: the default of [manifest.fields].
FIELDS = {
    "name": "package.name",
    "version": "package.version",
    "maola_version": "package.maola_version",
    "description": "package.description",
    "license": "package.license",
    "keywords": "package.keywords",
    "authors": "package.authors",
    "company": "package.company",
    "homepage": "package.homepage",
    "documentation": "package.documentation",
    "issues": "package.issues",
    "repository": "package.repository",
    "publish": "package.publish",
    "dependencies": "dependencies",
    "dev_dependencies": "dev-dependencies",
    "c_dependencies": "c-dependencies",
    "targets": "build.targets",
    "tools": "tools",
    "dev_tools": "dev-tools",
    "patch": "patch",
}
# The fields a [manifest.fields] always writes: without them no version can be checked against its tag.
REQUIRED = ("name", "version")
# A part of a dotted path: a key of a table, plain letters.
PART = re.compile(r"[A-Za-z0-9_-]+")
KEYS = ("file", "format", "fields")


class Unreadable(Exception):
    # The manifest cannot be read: not TOML or JSON, or a table on the way to a field that is not a table.
    pass


class Manifest:
    def __init__(self, file=FILE, format="toml", fields=None):
        self.file = file
        self.format = format
        self.fields = dict(FIELDS if fields is None else fields)

    def default(self):
        return self.file == FILE and self.format == "toml" and self.fields == FIELDS

    def source(self, where):
        # A place of maola.toml as the place of this file: `package.license` is `license` in a package.json. The
        # longest field that holds it wins; a place of no field stays as it is.
        best = None
        for field, path in self.fields.items():
            place = FIELDS[field]
            if (where == place or where.startswith(place + ".")) and (best is None or len(place) > len(best[0])):
                best = (place, path)
        return best[1] + where[len(best[0]):] if best else where

    def missing(self, field):
        # How an answer says that a field is not there: "maola.toml has no `name` in [package]" as before, for a
        # TOML file; "package.json has no `name`" for the others.
        path = self.fields.get(field, FIELDS[field])
        parent, _, leaf = path.rpartition(".")
        if parent and self.format == "toml":
            return f"{self.file} has no `{leaf}` in [{parent}]"
        return f"{self.file} has no `{path}`"

    def parse(self, data):
        # The file as a table, or Unreadable with why.
        try:
            text = data.decode("utf-8")
            found = tomllib.loads(text) if self.format == "toml" else json.loads(text)
        except (UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError) as error:
            raise Unreadable(f"{self.file} cannot be read: {error}") from None
        if not isinstance(found, dict):
            raise Unreadable(f"{self.file} is not a table of keys and values")
        return found

    def read(self, data):
        # The manifest in the shape of maola.toml: each field found at its place there, always a [package] table. A
        # field whose path is not in the file is not there, as a field missing from maola.toml; a value on the way
        # that is not a table is a refusal, with its place in the file.
        raw = self.parse(data)
        shaped = {"package": {}}
        problems = []
        for field, path in self.fields.items():
            value, problem = lookup(raw, path)
            if problem:
                if problem not in problems:
                    problems.append(problem)
                continue
            if value is not ABSENT:
                put(shaped, FIELDS[field], value)
        if problems:
            raise Unreadable("; ".join(f"`{p}` in {self.file} is not a table" for p in problems))
        return shaped


ABSENT = object()


def lookup(table, path):
    # (value, None), (ABSENT, None) when a key of the path is not there, or (ABSENT, prefix) when the prefix holds
    # something that is not a table.
    here = table
    parts = path.split(".")
    for i, part in enumerate(parts):
        if not isinstance(here, dict):
            return ABSENT, ".".join(parts[:i])
        if part not in here:
            return ABSENT, None
        here = here[part]
    return here, None


def put(table, path, value):
    parts = path.split(".")
    for part in parts[:-1]:
        table = table.setdefault(part, {})
    table[parts[-1]] = value


def shown(value):
    # A value of zerla.toml quoted in an error: as Python writes it, at most 80 characters.
    text = repr(value)
    return text if len(text) <= 80 else text[:77] + "..."


def config(table):
    # [manifest] of zerla.toml: (the Manifest, the problems, one line each). With a problem the Manifest is None: the
    # bot does not guess which file a package has.
    if table is None:
        return Manifest(), []
    if not isinstance(table, dict):
        return None, [f"[manifest] is a table, not {shown(table)}"]
    problems = []
    other = sorted(set(table) - set(KEYS))
    if other:
        problems.append(f"[manifest] has a key other than `file`, `format` and `fields`: {', '.join(map(str, other))}")
    file = table.get("file", FILE)
    if (not isinstance(file, str) or not file.strip() or file in (".", "..") or "/" in file or "\\" in file
            or any(ord(c) < 32 or ord(c) == 127 for c in file)):
        problems.append(f"`file` of [manifest] is the name of a file, no slash, not {shown(file)}")
        file = None
    format = table.get("format")
    if format is None and file is not None:
        format = {".toml": "toml", ".json": "json"}.get(file[file.rfind("."):].lower() if "." in file else "")
        if format is None:
            problems.append(f"`format` of [manifest] is needed: the extension of {file} says neither toml nor json")
    elif format is not None and format not in FORMATS:
        problems.append(f"`format` of [manifest] is \"toml\" or \"json\", not {shown(format)}")
    fields = table.get("fields")
    if fields is not None:
        if not isinstance(fields, dict):
            problems.append(f"`fields` of [manifest] is a table of dotted paths, not {shown(fields)}")
        else:
            for key, path in fields.items():
                if key not in FIELDS:
                    problems.append(f"`fields` of [manifest] has `{key}`, not a field: the fields are "
                                    + ", ".join(FIELDS))
                elif not isinstance(path, str) or not all(PART.fullmatch(p) for p in path.split(".")):
                    problems.append(f"`fields.{key}` of [manifest] is a dotted path of keys (`package.name`), not "
                                    f"{shown(path)}")
            for key in REQUIRED:
                if key not in fields:
                    problems.append(f"`fields` of [manifest] has no `{key}`: a version is checked against its tag")
    if problems:
        return None, problems
    return Manifest(file, format, fields), []
