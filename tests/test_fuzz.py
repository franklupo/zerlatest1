# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# Random manifests, paths and trees, from a fixed seed: whatever an author writes, the bot refuses it (Refused) or takes
# it, never fails with another exception; a path it takes never leads out of the folder of the zip; the zip of the same
# files is the same bytes. ZERLA_FUZZ_ITERATIONS multiplies the rounds (1 by default); ZERLA_FUZZ_SEED changes the
# seed. Standard library only.
import datetime, io, math, os, posixpath, random, unittest, zipfile

from support.bot import BotTest
from support.gitkit import commit_of

SEED = int(os.environ.get("ZERLA_FUZZ_SEED") or 20261204)
SCALE = max(1, int(os.environ.get("ZERLA_FUZZ_ITERATIONS") or 1))

# The characters a value or a path is made of: plain ones, separators, the ones Windows refuses, controls, invisible
# ones, letters of other scripts, a surrogate-free emoji. "[" and "]" stay out of addresses: an unclosed bracket is the
# known bug of test_semver.test_an_unclosed_bracket_is_refused.
PLAIN = "abcxyzABC019_-. "
ODD = ".\\:<>|?*\"'`%#@!$&~^{}()=+,;"
CONTROL = "\x01\x07\x09\x0a\x0d\x1b\x1f\x7f\x85"
INVISIBLE = "​‌‍  ‮﻿­"
OTHER = "éßİΣЖ中ا\U0001f600K¹．․"
ALPHABET = PLAIN * 4 + ODD + CONTROL + INVISIBLE + OTHER


def text(rng, most=12, alphabet=ALPHABET):
    return "".join(rng.choice(alphabet) for _ in range(rng.randint(0, most)))


def value(rng, depth=0):
    # Any value tomllib can give: a string, an integer, a float (inf and nan too), a boolean, a date, a list, a table.
    kind = rng.randrange(9 if depth < 2 else 6)
    if kind == 0:
        return text(rng)
    if kind == 1:
        return rng.choice([0, 1, -1, 2 ** 63 - 1, -(2 ** 63), rng.randint(-1000, 1000)])
    if kind == 2:
        return rng.choice([0.0, -0.0, 1.5, math.inf, -math.inf, math.nan])
    if kind == 3:
        return rng.choice([True, False])
    if kind == 4:
        return rng.choice([datetime.date(2026, 12, 4), datetime.datetime(2026, 12, 4, 1, 2, 3),
                           datetime.time(1, 2, 3)])
    if kind == 5:
        return text(rng, 40)
    if kind in (6, 7):
        return [value(rng, depth + 1) for _ in range(rng.randint(0, 4))]
    return {text(rng, 6): value(rng, depth + 1) for _ in range(rng.randint(0, 4))}


def address(rng):
    scheme = rng.choice(["https://", "http://", "ftp://", "", "https:/", "HTTPS://", "http://x:3000/"])
    host = text(rng, 10, PLAIN + "@:/.%" + INVISIBLE + OTHER)
    return scheme + host + rng.choice(["", "/", "/a b", "/p?q#f", ":443", ":99999", "@evil"])


def version(rng):
    # Short numbers only: a number of more than 4300 digits is the known bug of test_semver.
    n = lambda: rng.choice(["0", "1", "01", "10", "999", ""])
    return rng.choice([f"{n()}.{n()}.{n()}", f"1.0.0-{text(rng, 6)}", f"1.0.0+{text(rng, 6)}", text(rng, 8)])


def maybe(rng, good, bad):
    return good() if rng.random() < 0.6 else bad()


def near_valid(rng, name, tagged):
    # A manifest that passes, with at most one field changed to a random value: the edges of each check.
    package = {"name": name, "version": tagged, "description": text(rng, 30, PLAIN), "license": "MIT",
               "homepage": "https://a.example/" + text(rng, 6, "abc019"), "keywords": [text(rng, 6, "abc")]}
    found = {"package": package, "build": {"targets": ["windows-x64"]}}
    if rng.random() < 0.6:
        table = rng.choice([package, found])
        table[rng.choice(list(table) + [text(rng, 6)])] = value(rng)
    return found


def manifest(rng, name):
    package = {}
    for key, good in (("name", lambda: name), ("version", lambda: version(rng)), ("description", lambda: text(rng, 60)),
                      ("license", lambda: rng.choice(["MIT", "Apache-2.0 OR MIT", "GPL-2.0+", "MIT WITH x", "(MIT",
                                                      "LicenseRef-a.b", text(rng, 10)])),
                      ("homepage", lambda: address(rng)), ("documentation", lambda: address(rng)),
                      ("issues", lambda: address(rng)), ("maola_version", lambda: version(rng)),
                      ("keywords", lambda: [text(rng, 8) for _ in range(rng.randint(0, 12))]),
                      ("authors", lambda: [rng.choice([text(rng), {"name": value(rng)}, value(rng)])
                                           for _ in range(rng.randint(0, 3))]),
                      ("company", lambda: {"name": value(rng), "url": rng.choice([address(rng), value(rng)])}),
                      ("publish", lambda: rng.choice([True, False]))):
        if rng.random() < 0.7:
            package[key] = maybe(rng, good, lambda: value(rng))
    for _ in range(rng.randint(0, 2)):
        package[text(rng, 6)] = value(rng)
    found = {"package": package} if rng.random() < 0.95 else {}
    if rng.random() < 0.05:
        found["package"] = value(rng)
    deps = lambda: {rng.choice([name + "x", "x.dev/a", "local/a", text(rng, 8)]):
                    rng.choice([version(rng), {"version": value(rng)}, {"path": "../a"}, {"url": address(rng)},
                                value(rng)]) for _ in range(rng.randint(0, 3))}
    tables = lambda keys: {rng.choice([text(rng, 8), "my-tool", "a b"]):
                           rng.choice([{k: rng.choice([text(rng), value(rng)]) for k in keys}, value(rng)])
                           for _ in range(rng.randint(0, 3))}
    for section, make in (("dependencies", deps), ("dev-dependencies", deps),
                          ("c-dependencies", lambda: tables(("version", "license"))),
                          ("tools", lambda: tables(("package", "type"))), ("dev-tools", lambda: tables(("package",))),
                          ("build", lambda: {"targets": rng.choice([[text(rng, 8)], value(rng)])}),
                          ("patch", lambda: {}), (text(rng, 6), lambda: value(rng))):
        if rng.random() < 0.3:
            found[section] = maybe(rng, make, lambda: value(rng))
    return found


def path(rng):
    # A path of a tree as git may hold it: any byte but NUL and /, so `..`, `\`, controls and bytes that are not UTF-8.
    parts = []
    for _ in range(rng.randint(1, 4)):
        part = rng.choice(["a", "src", "maola.toml", "README.md", "_test_", ".", "..", "...", "con", "CON.txt", "lpt¹",
                           "a.", "a ", " a", "a:b", "a\\b", "C:", "a|b", "é", "é", "A", "a\x01", "\x7f",
                           text(rng, 8, PLAIN + ODD + INVISIBLE + OTHER)])
        if not part or part in (".", ".."):
            part = part or "x"
        raw = part.encode("utf-8")
        if rng.random() < 0.05:
            raw += b"\xff"
        parts.append(raw.replace(b"/", b"_").replace(b"\0", b"_"))
    return b"/".join(parts)


def tree_files(rng):
    # Paths that fit in one tree: none is the folder of another, as git requires.
    files, folders = {}, set()
    for _ in range(rng.randint(1, 12)):
        raw = path(rng)
        parts = raw.split(b"/")
        prefixes = {b"/".join(parts[:i]) for i in range(1, len(parts))}
        if raw in folders or raw in files or prefixes & set(files):
            continue
        files[raw] = text(rng, 20).encode("utf-8")
        folders |= prefixes
    if rng.random() < 0.7:
        files.setdefault(b"maola.toml", b"[package]\n")
    return files


class Fuzz(BotTest):
    def setUp(self):
        super().setUp()
        self.r, _ = self.registry()

    def only_refused(self, work, what):
        try:
            return work()
        except self.r.Refused as reason:
            self.assertTrue(str(reason), f"a refusal says why: {what!r}")
            return None
        except Exception as error:
            self.fail(f"{type(error).__name__}: {error} on {what!r}")

    def test_manifests_only_refused(self):
        rng = random.Random(SEED)
        for i in range(300 * SCALE):
            name = rng.choice(["x.dev/a", "x/acme/pkg", text(rng, 10)])
            tagged = rng.choice(["1.0.0", "0.1.0"])
            found = near_valid(rng, name, tagged) if rng.random() < 0.4 else manifest(rng, name)
            result = self.only_refused(lambda: self.r.check_manifest(found), found)
            if result is not None:
                problems, sections = result
                self.assertTrue(all(isinstance(p, self.r.Refused) for p in problems), found)
            self.only_refused(lambda: self.r.check(name, tagged, found, b"z" * rng.randint(0, 9)),
                              found)

    def test_paths_never_leave_the_folder(self):
        rng = random.Random(SEED + 1)
        for _ in range(3000 * SCALE):
            raw = path(rng)
            try:
                candidate = raw.decode("utf-8")
            except UnicodeDecodeError:
                continue  # tree() refuses it before bad_path
            reason = self.only_refused(lambda: self.r.bad_path(candidate), candidate)
            if reason is None:
                self.assertInside(candidate)

    def assertInside(self, inner, top="top"):
        for p in (inner, f"{top}/{inner}"):
            self.assertFalse(p.startswith(("/", "\\")) or "\\" in p or ":" in p, p)
            self.assertFalse(any(ord(c) < 32 or c == "\x7f" for c in p), repr(p))
        self.assertNotIn("..", inner.split("/"), inner)
        self.assertTrue(posixpath.normpath(f"{top}/{inner}").startswith(f"{top}/"), inner)

    def test_trees_pack_inside_and_the_same_bytes(self):
        rng = random.Random(SEED + 2)
        for _ in range(12 * SCALE):
            files = tree_files(rng)
            directory = rng.choice(["", "", "a", "src"])
            checkout, commit = commit_of(files)
            entries = self.only_refused(lambda: self.r.tree(checkout, commit, directory), files)
            packed = self.only_refused(lambda: self.r.pack(checkout, commit, directory, "top"), files)
            if packed is None:
                continue
            self.assertFalse(entries[1], "pack took a tree with problems")
            data, files_hash, taken = packed
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for info in z.infolist():
                    self.assertTrue(info.filename.startswith("top/"), info.filename)
                    self.assertInside(info.filename[len("top/"):])
                self.assertEqual(sorted(i.filename[4:] for i in z.infolist()), sorted(taken))
            again = self.r.pack(checkout, commit, directory, "top")
            self.assertEqual(again[0], data, "the same files, the same bytes")
            self.assertEqual(files_hash, self.r.zip_hash(data), "the hash of the zip is the hash of its files")
            self.assertEqual(commit_of(files)[1], commit, "the same files, the same commit")


if __name__ == "__main__":
    unittest.main()
