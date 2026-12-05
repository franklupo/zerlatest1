# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# tools/manifest.py (v0.3.15): [manifest] of zerla.toml, the file that makes a folder a package and the place of each
# field in it; without it, the maola.toml of Maola, as before.
import importlib.util, os, unittest

from support import REPO

_spec = importlib.util.spec_from_file_location("zerla_manifest", os.path.join(REPO, "tools", "manifest.py"))
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)


def problems(table):
    found, said = M.config(table)
    if said:
        assert found is None
    return said


class Defaults(unittest.TestCase):
    def test_without_manifest_maola_toml(self):
        m, said = M.config(None)
        self.assertEqual(said, [])
        self.assertEqual((m.file, m.format, m.fields), ("maola.toml", "toml", M.FIELDS))
        self.assertTrue(m.default())

    def test_the_default_reads_maola_toml_as_it_is(self):
        m = M.Manifest()
        data = (b'[package]\nname = "x/a/b"\nversion = "1.0.0"\nlicense = "MIT"\nkeywords = ["k"]\n'
                b'[dependencies]\n"x/a/c" = "1.0.0"\n[build]\ntargets = ["t"]\n[tools]\nfmt = { package = "x/a/b" }\n'
                b'[other]\nkept = false\n')
        self.assertEqual(m.read(data), {"package": {"name": "x/a/b", "version": "1.0.0", "license": "MIT",
                                                    "keywords": ["k"]},
                                        "dependencies": {"x/a/c": "1.0.0"}, "build": {"targets": ["t"]},
                                        "tools": {"fmt": {"package": "x/a/b"}}})

    def test_a_missing_section_is_a_missing_field(self):
        m = M.Manifest()
        self.assertEqual(m.read(b'[other]\na = 1\n'), {"package": {}})
        self.assertEqual(m.missing("name"), "maola.toml has no `name` in [package]")

    def test_a_value_on_the_way_that_is_not_a_table(self):
        with self.assertRaises(M.Unreadable) as caught:
            M.Manifest().read(b'package = 5\nbuild = "x"\n')
        self.assertEqual(str(caught.exception),
                         "`package` in maola.toml is not a table; `build` in maola.toml is not a table")

    def test_unreadable(self):
        with self.assertRaises(M.Unreadable) as caught:
            M.Manifest().read(b'[package\n')
        self.assertTrue(str(caught.exception).startswith("maola.toml cannot be read: "))
        with self.assertRaises(M.Unreadable):
            M.Manifest().read(b'\xff')


class Json(unittest.TestCase):
    NPM = {"name": "name", "version": "version", "license": "license", "repository": "repository.url"}

    def manifest(self):
        m, said = M.config({"file": "package.json", "fields": self.NPM})
        self.assertEqual(said, [])
        return m

    def test_format_from_the_extension(self):
        self.assertEqual(self.manifest().format, "json")
        self.assertFalse(self.manifest().default())

    def test_read_and_shaped_as_maola_toml(self):
        data = b'{"name": "x/a/b", "version": "1.0.0", "license": "MIT", "repository": {"url": "https://r"}, "dependencies": {"left": "^1"}}'
        self.assertEqual(self.manifest().read(data),
                         {"package": {"name": "x/a/b", "version": "1.0.0", "license": "MIT", "repository": "https://r"}})

    def test_source_names_the_place_in_the_file(self):
        m = self.manifest()
        self.assertEqual(m.source("package.repository"), "repository.url")
        self.assertEqual(m.source("package.license"), "license")
        self.assertEqual(m.source("package.description"), "package.description", "no field: as it is")
        self.assertEqual(m.missing("name"), "package.json has no `name`")
        self.assertEqual(M.Manifest().source("dependencies.x.version"), "dependencies.x.version")
        cargo = M.Manifest("Cargo.toml", "toml", {"name": "package.name", "version": "package.version",
                                                   "dependencies": "deps"})
        self.assertEqual(cargo.source("dependencies.x.version"), "deps.x.version")

    def test_not_an_object(self):
        with self.assertRaises(M.Unreadable) as caught:
            self.manifest().read(b'[1, 2]')
        self.assertEqual(str(caught.exception), "package.json is not a table of keys and values")
        with self.assertRaises(M.Unreadable) as caught:
            self.manifest().read(b'{"repository": "github:a/b"}')
        self.assertEqual(str(caught.exception), "`repository` in package.json is not a table")


class BadConfig(unittest.TestCase):
    def test_each_problem_names_its_key(self):
        cases = [
            ("x", "[manifest] is a table"),
            ({"file": "a/maola.toml"}, "`file` of [manifest]"),
            ({"file": "a\\b.toml"}, "`file` of [manifest]"),
            ({"file": ""}, "`file` of [manifest]"),
            ({"file": 5}, "`file` of [manifest]"),
            ({"file": "manifest.yaml"}, "`format` of [manifest] is needed"),
            ({"format": "yaml"}, "`format` of [manifest] is \"toml\" or \"json\""),
            ({"fields": {"name": "a", "version": "b", "colour": "c"}}, "`fields` of [manifest] has `colour`"),
            ({"fields": {"name": "a..b", "version": "b"}}, "`fields.name` of [manifest]"),
            ({"fields": {"name": "", "version": "b"}}, "`fields.name` of [manifest]"),
            ({"fields": {"name": ["a"], "version": "b"}}, "`fields.name` of [manifest]"),
            ({"fields": {"name": "a b", "version": "b"}}, "`fields.name` of [manifest]"),
            ({"fields": {"name": "a"}}, "`fields` of [manifest] has no `version`"),
            ({"fields": "name"}, "`fields` of [manifest] is a table"),
            ({"file": "maola.toml", "plugin": "x.py"}, "[manifest] has a key other than"),
        ]
        for table, want in cases:
            with self.subTest(table=table):
                said = problems(table)
                self.assertTrue(any(want in p for p in said), said)

    def test_format_written_beats_the_extension(self):
        m, said = M.config({"file": "manifest", "format": "json"})
        self.assertEqual((said, m.format), ([], "json"))

    def test_fields_written_are_the_only_ones_read(self):
        m, _ = M.config({"fields": {"name": "package.name", "version": "package.version"}})
        self.assertEqual(m.read(b'[package]\nname = "a"\nversion = "1.0.0"\nlicense = "MIT"\n[dependencies]\nx = "1"\n'),
                         {"package": {"name": "a", "version": "1.0.0"}})


if __name__ == "__main__":
    unittest.main()
