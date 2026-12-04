# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# Collisions: names that differ by case, `_` and `-`, Unicode forms, homoglyphs; a name that starts another; reserved
# prefixes; one folder under several spellings, a folder inside another; files that are one file on Windows or macOS;
# device names; the tags of a package in a folder read by the package of the root.
import os, unicodedata, unittest

from support.bot import BotTest, FakeHost
from support.gitkit import commit_of


class Names(BotTest):
    def setUp(self):
        super().setUp()
        self.r, _ = self.registry()

    def test_only_one_spelling_is_a_name(self):
        valid = ["acme.example/db", "acme.example/my_db", "my-co.example/db", "x/acme/db", "x/acme-1/db"]
        invalid = ["acme.example/DB", "Acme.example/db", "ACME.EXAMPLE/db", "acme.example/my-db", "my_co.example/db",
                   "x/Acme/db", "аcme.example/db", "acme.example/dб", "acme.example/café",
                   unicodedata.normalize("NFD", "acme.example/café"), "acme.example/db\n", "acme.example/db/",
                   "acme.example//db", "local/db", "acme.example", "ａcme.example/db", "acme.example/db ",
                   "acme.example/ı"]
        for name in valid:
            self.assertTrue(self.r.valid_name(name), name)
        for name in invalid:
            self.assertFalse(self.r.valid_name(name), repr(name))

    def test_a_name_that_starts_another(self):
        packages = {"acme.example/db": {"name": "acme.example/db"}}
        clash = lambda name: self.r.name_clash(name, packages=packages)
        self.assertIn("is the start of another name", clash("acme.example/db/sql"))
        self.assertIn("is the start of another name", clash("acme.example/db/sql/lite"))
        self.assertIsNone(clash("acme.example/dbx"))
        self.assertIsNone(clash("acme.example/db_x"))
        self.assertIsNone(clash("acme.example/d"))
        packages = {"acme.example/db/sql": {"name": "acme.example/db/sql"}}
        self.assertIn("is the start of another name", self.r.name_clash("acme.example/db", packages=packages))

    def test_reserved_prefixes(self):
        with open(os.path.join(self.r.ROOT, "reserved.toml"), "w", newline="\n") as f:
            f.write('[names."acme.example/db"]\nreason = "removed"\n[names."x/evil"]\nreason = "account"\n')
        for name in ("acme.example/db", "acme.example/db/sql", "x/evil/pkg", "x/evil/a/b"):
            self.assertIn("is reserved", self.r.name_clash(name, packages={}), name)
        for name in ("acme.example/dbx", "acme.example/d", "x/evilx/pkg"):
            self.assertIsNone(self.r.name_clash(name, packages={}), name)

    def test_one_folder_one_package_a_folder_inside_another_is_another(self):
        packages = {"x/acme/a": {"name": "x/acme/a", "repository_id": 9, "directory": "a"},
                    "x/acme/root": {"name": "x/acme/root", "repository_id": 9, "directory": ""}}
        self.assertIn("already the package x/acme/a", self.r.name_clash("x/acme/b", 9, "a", packages))
        self.assertIn("already the package x/acme/root", self.r.name_clash("x/acme/b", 9, "", packages))
        self.assertIsNone(self.r.name_clash("x/acme/b", 9, "a/b", packages), "a folder inside: another package")
        self.assertIsNone(self.r.name_clash("x/acme/b", 10, "a", packages), "another repository")


class FolderSpellings(BotTest):
    # One folder written as `a/b`, `a/b/`, `/a/b`, `./a/b`, `a//b`: one package, or a refusal, never two packages.
    def test_one_folder_under_every_spelling(self):
        origin, (r,) = self.bots(1)
        host = FakeHost().install(r)
        host.repo("acme/mono", folders=["a/b", "a/b/c"])
        r.can_write = lambda user, address: True
        r.refresh_pages = lambda n: None

        def reg(name, directory):
            try:
                r.register(name, False, {"repository": "http://x:3000/acme/mono", "directory": directory}, "acme", "")
                return "ok"
            except r.Refused as e:
                return str(e)
        self.assertEqual(reg("x/acme/one", "a/b"), "ok")
        for i, spelling in enumerate(("a/b/", "/a/b", "/a/b/", "a/b//")):
            with self.subTest(spelling):
                self.assertEqual(reg(f"x/acme/s{i}", spelling), "this folder is already the package x/acme/one")
        for i, spelling in enumerate(("./a/b", "a//b", "a/./b", "a/b/.", "a/../a/b", "a\\b", " a/b")):
            with self.subTest(spelling):
                self.assertIn("the field `directory:` is a folder of the repository", reg(f"x/acme/t{i}", spelling))
        self.assertEqual(reg("x/acme/inner", "a/b/c"), "ok", "a folder inside another: another package")
        self.assertEqual(sorted(r.registered()), ["x/acme/inner", "x/acme/one"])


class SameFile(BotTest):
    def setUp(self):
        super().setUp()
        self.r, _ = self.registry()

    def problems(self, files):
        d, c = commit_of({"maola.toml": b"x", **files})
        return self.r.tree(d, c, "")[1]

    def test_case_and_unicode_forms(self):
        nfc, nfd = "café.txt", unicodedata.normalize("NFD", "café.txt")
        for files in ({"Doc.md": b"1", "doc.md": b"2"}, {"README.MD": b"1", "readme.md": b"2"},
                      {nfc: b"1", nfd: b"2"}, {"A/x": b"1", "a/y": b"2", "a": b"3"},
                      {"a": b"1", "A/b": b"2"}, {"Café/x": b"1", unicodedata.normalize("NFD", "café") + "/x": b"2"},
                      {"Å.txt": b"1", "Å.txt": b"2"}):
            with self.subTest(sorted(files)):
                found = self.problems(files)
                self.assertTrue(any("are the same file on Windows and macOS" in p for p in found), found)

    def test_different_files_pass(self):
        for files in ({"a.txt": b"1", "а.txt": b"2"}, {"a_b": b"1", "a-b": b"2"}, {"a": b"1", "ab/c": b"2"},
                      {"x/a": b"1", "y/A": b"2"}, {"a.b": b"1", "a.b.c": b"2"}):
            with self.subTest(sorted(files)):
                self.assertEqual(self.problems(files), [])

    def test_device_names_in_any_case(self):
        bad = ["CON.txt", "con", "Aux", "src/com1.tar.gz", "LPT9", "deep/x/NUL.json", "PRN.", "nul ", "com²",
               "Lpt3.txt.bak", "con .txt", "x/aux/y.txt"]
        found = self.problems({p: b"1" for p in bad})
        for path in bad:
            self.assertTrue(any(f"`{path}`" in p for p in found), (path, found))

    def test_trailing_dots_and_spaces(self):
        for path in ("a.", "a..", "a ", "dir./x", "dir /x", "x/y. ", "..."):
            with self.subTest(path):
                self.assertIsNotNone(self.r.bad_path(path))

    def test_lookalike_device_names_pass(self):
        for path in ("console.txt", "conx", "com10", "lpt", "auxiliary/a", "nul_x", "com_1", "xcon.txt"):
            with self.subTest(path):
                self.assertIsNone(self.r.bad_path(path))


class TagsOfAnotherFolder(BotTest):
    # The package at the root reads the tags `v<version>`; a package in the folder `v2` (Go writes its majors so)
    # reads `v2/v<version>`. The root starts with `v` and the tag of the folder starts with `v` and a digit.
    def tags_read(self, directory, tags):
        r, _ = self.registry()
        r.write_package("x/acme/root", {"name": "x/acme/root", "repository": "http://x:3000/acme/mono",
                                        "repository_id": 1, "directory": directory, "owner": "acme"})
        r.same_repository = lambda n, p: None
        r.remote_tags = lambda p: dict(tags)
        r.commit_package = lambda *a: None
        read = []
        r.publish = lambda name, package, d, tag, version, seen, result: read.append(tag)
        r.scan_package("x/acme/root", False, r.new_result())
        return read

    def test_the_root_reads_its_own_tags(self):
        self.assertEqual(self.tags_read("", {"v1.0.0": "c1", "vendor": "c2", "latest": "c3"}), ["v1.0.0"])

    # BUG: scan_package reads `v2/v1.0.0` as the version `2/v1.0.0` of the package at the root (it starts with `v` and
    # a digit), refuses it as not SemVer, and writes [refused."v2/v1.0.0"] into the versions.toml of the root: the
    # tag of the package of the folder v2 shows as a refusal of another package.
    @unittest.expectedFailure
    def test_the_root_ignores_the_tags_of_a_folder_named_v2(self):
        self.assertEqual(self.tags_read("", {"v1.0.0": "c1", "v2/v1.0.0": "c2", "v3-tools/v0.1.0": "c3"}), ["v1.0.0"])

    # BUG: the same for a package in a folder: `a/v1/v1.0.0` (the package of a/v1) is read by the package of `a`.
    @unittest.expectedFailure
    def test_a_folder_ignores_the_tags_of_a_folder_inside_it(self):
        self.assertEqual(self.tags_read("a", {"a/v1.0.0": "c1", "a/v1/v1.0.0": "c2"}), ["a/v1.0.0"])
