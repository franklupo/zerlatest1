# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# maola.toml: every problem in one refusal, SPDX, https addresses, control and invisible characters.
import os

from support import REPO
from support.bot import BotTest


class Manifest(BotTest):
    def setUp(self):
        super().setUp()
        self.r, _ = self.registry()

    def problems(self, package=None, **sections):
        found, _ = self.r.check_manifest({"package": {"name": "x.dev/a", "version": "1.0.0", **(package or {})},
                                          **sections})
        return [str(p) for p in found]

    def refusal(self, name, version, manifest):
        with self.assertRaises(self.r.Refused) as caught:
            self.r.check(name, version, manifest, b"z")
        return caught.exception

    # ---- every problem at once (v0.3.5)

    def test_every_problem_of_package_listed(self):
        m = {"package": {"name": "x/a/b", "version": "1.0.0", "description": "d" * 301,
                         "keywords": [f"k{i}" for i in range(12)], "license": 5}}
        t = str(self.refusal("x/a/b", "1.0.0", m))
        self.assertIn("description", t)
        self.assertIn("12 keywords", t)
        self.assertIn("package.license` in maola.toml is not a string", t)

    def test_every_section_listed_and_waits_for_nothing(self):
        m = {"package": {"name": "x/a/c", "version": "2.0.0", "authors": 3, "company": "x"},
             "dependencies": {"x/a/zz": "1.0.0", "Bad": 1}, "tools": {"BAD": {"package": "x/a/c", "type": "T"}},
             "build": {"targets": [1]}}
        e = self.refusal("x/a/b", "1.0.0", m)
        for want in ("package.authors", "package.company", "dependencies.Bad", "BAD", "build.targets", "names `x/a/c`",
                     "the tag says 1.0.0", "x/a/zz is not a package"):
            self.assertIn(want, str(e))
        self.assertEqual(e.waits_for, "", "mixed problems: waits for nothing")

    def test_only_a_dependency_waits_for_it(self):
        e = self.refusal("x/a/b", "1.0.0", {"package": {"name": "x/a/b", "version": "1.0.0"},
                                            "dependencies": {"x/a/zz": "1.0.0"}})
        self.assertEqual(e.waits_for, "x/a/zz 1.0.0")

    def test_one_problem_alone(self):
        e = self.refusal("x/a/b", "1.0.0", {"package": {"name": "x/a/b", "version": "1.0.0", "keywords": "one"}})
        self.assertEqual(str(e), "`package.keywords` in maola.toml is not a list of strings")

    def test_a_good_manifest_passes(self):
        self.r.check("x/a/b", "1.0.0", {"package": {"name": "x/a/b", "version": "1.0.0", "keywords": ["a"],
                                                    "authors": [{"name": "n"}]}}, b"z")

    # ---- license and addresses (v0.3.8)

    def test_spdx_valid(self):
        for good in ("MIT", "mit", "MIT OR Apache-2.0", "(MIT OR Apache-2.0) AND BSD-3-Clause",
                     "GPL-2.0-or-later WITH Classpath-exception-2.0", "Apache-2.0 WITH LLVM-exception",
                     "LicenseRef-acme-1.0", "GPL-2.0+", "((MIT))"):
            self.assertIsNone(self.r.spdx_problem(good), good)

    def test_spdx_invalid(self):
        for bad, why in (("Foo-1.0", "`Foo-1.0` is not an SPDX license id"), ("MIT or Apache-2.0", "`or` where AND"),
                         ("MIT OR", "it ends"), ("(MIT", "not closed"), ("MIT WITH Foo", "after WITH"),
                         ("AND MIT", "`AND` where"), ("MIT Apache-2.0", "`Apache-2.0` where AND"),
                         ("LicenseRef-", "`LicenseRef-` is not")):
            p = self.r.spdx_problem(bad)
            self.assertIsNotNone(p, bad)
            self.assertIn(why, p)

    def test_addresses_all_good(self):
        self.assertEqual(self.problems({"license": "MIT", "homepage": "https://a.dev", "documentation": "https://a.dev/doc",
                                        "issues": "https://x:3000/a/issues",
                                        "company": {"name": "A", "url": "https://a.dev"}}), [])

    def test_empty_is_absent(self):
        self.assertEqual(self.problems({"license": "", "homepage": ""}), [])

    def test_every_address_problem_at_once(self):
        p = self.problems({"license": "Proprietary", "homepage": "javascript:alert(1)", "documentation": "http://a.dev",
                           "issues": "https://user:pw@a.dev/x", "company": {"url": "ftp://a.dev"}, "keywords": 3})
        self.assertEqual(len(p), 6, p)
        self.assertTrue(any("package.license" in x and "Proprietary" in x for x in p))
        for f in ("package.homepage", "package.documentation", "package.issues", "package.company.url"):
            self.assertIn(f"`{f}` in maola.toml is not an https:// address", p)

    def test_address_with_a_space(self):
        self.assertNotEqual(self.problems({"homepage": "https://a.dev/x y"}), [])

    def test_a_host_not_ascii_is_refused_with_its_punycode(self):
        # v0.3.12: a host shown in another script, or with a full width dot, reads as another host.
        p = self.problems({"homepage": "https://bücher.example/x"})
        self.assertEqual(len(p), 1, p)
        self.assertIn("not ASCII", p[0])
        self.assertIn("xn--bcher-kva.example", p[0])
        p = self.problems({"documentation": "https://a．example/"})
        self.assertEqual(len(p), 1, p)
        self.assertIn("not ASCII", p[0])
        self.assertEqual(self.problems({"homepage": "https://xn--bcher-kva.example/x"}), [])

    def test_an_ip_address_is_refused(self):
        for bad in ("https://[::1]:8443/x", "https://127.0.0.1/", "https://10.0.0.1:8080/a", "https://127.1/",
                    "https://0x7f000001/", "https://[2001:db8::1]/"):
            with self.subTest(bad):
                p = self.problems({"homepage": bad})
                self.assertEqual(len(p), 1, p)
                self.assertIn("an IP address", p[0])
        self.assertEqual(self.problems({"homepage": "https://a1.example/", "issues": "https://1a.dev/"}), [])

    def test_http_only_for_the_own_http_host(self):
        self.assertEqual(self.problems({"homepage": "http://x:3000/a/b"}), [])
        self.assertNotEqual(self.problems({"homepage": "http://y:3000/a/b"}), [])
        self.r.FORGE = "https://x"
        self.assertNotEqual(self.problems({"homepage": "http://x/a/b"}), [], "an https registry: http refused for its host too")

    # ---- control and invisible characters (v0.3.9)

    BASE = {"name": "x/a/b", "version": "0.1.0", "description": "plain, accents ok: caffè è 中"}

    def chars(self, manifest):
        return [str(p) for p in self.r.check_manifest(manifest)[0]]

    def test_plain_text_passes(self):
        self.assertEqual(self.chars({"package": dict(self.BASE)}), [])

    def test_each_field_refused_with_its_mark(self):
        cases = {
            "description": ("description", "evil‮gnp.exe", "U+202E"),
            "keywords": ("keywords", ["ok", "z​w"], "U+200B"),
            "authors": ("authors", [{"name": "Mario⁦", "email": "m@x"}], "U+2066"),
            "authors str": ("authors", ["Bob﻿"], "U+FEFF"),
            "company": ("company", {"name": "Acme‏", "url": "https://acme.example"}, "U+200F"),
            "license": ("license", "MIT‪", "U+202A"),
            "homepage": ("homepage", "https://a.example/⁩", "U+2069"),
            "maola_version": ("maola_version", "0.1\x07", "U+0007"),
            "newline elsewhere": ("keywords", ["two\nlines"], "U+000A"),
            "a lone CR in the description": ("description", "a\rb", "U+000D"),
            "tab in the description": ("description", "a\tb", "U+0009"),
            "LRM": ("description", "a‎b", "U+200E"),
            "ALM": ("description", "؜ab", "U+061C"),
            "separator": ("description", "a b", "U+2028"),
        }
        for what, (key, value, mark) in cases.items():
            with self.subTest(what):
                found = [p for p in self.chars({"package": {**self.BASE, key: value}})
                         if "control or invisible character" in p]
                self.assertEqual(len(found), 1, found)
                self.assertIn(mark, found[0])
                self.assertIn(f"package.{key}", found[0])

    def test_every_distinct_character_named(self):
        # Only the first was named, so a fix met the next refusal (v0.3.12): at most 5, then how many more.
        found = [p for p in self.chars({"package": {**self.BASE, "description": "a‮b​c‮"}})
                 if "invisible" in p]
        self.assertEqual(len(found), 1, found)
        self.assertIn("control or invisible characters, U+202E, U+200B:", found[0])
        many = "".join(chr(c) for c in range(0x2060, 0x2065)) + "​‎‏\x01"
        found = [p for p in self.chars({"package": {**self.BASE, "description": many}}) if "invisible" in p]
        self.assertIn("U+2060, U+2061, U+2062, U+2063, U+2064 and 4 more:", found[0])

    def test_c_dependency_version(self):
        found = [p for p in self.chars({"package": dict(self.BASE),
                                        "c-dependencies": {"zlib": {"version": "1.3‎", "license": "Zlib"}}})
                 if "invisible" in p]
        self.assertEqual(len(found), 1, found)
        self.assertIn("c-dependencies.zlib.version", found[0])
        self.assertIn("U+200E", found[0])

    def test_c_dependency_name_never_quoted(self):
        found = self.chars({"package": dict(self.BASE), "c-dependencies": {"zl‮ib": {"version": "1.3"}}})
        self.assertTrue(any("invisible" in p and "U+202E" in p for p in found), found)
        self.assertTrue(any("not a name of a C library" in p for p in found), found)
        self.assertTrue(all("‮" not in p for p in found), "the character itself is never quoted")

    def test_listed_with_the_other_problems(self):
        m = {"package": {"name": "x/a/b", "version": "0.1.0", "description": "a‮b", "license": "Foo",
                         "keywords": ["k​"]}}
        found = self.chars(m)
        self.assertEqual(len(found), 3, found)
        self.assertTrue(any("SPDX" in p for p in found))
        e = self.refusal("x/a/b", "0.1.0", m)
        self.assertEqual(str(e).count("invisible"), 2)
        self.assertIn("SPDX", str(e))

    def test_joiners_and_description_newlines_pass(self):
        fine = {"package": {"name": "x/a/b", "version": "0.1.0",
                            "description": "می‌خواهم\nक्‍ष "
                                           "family \U0001F468‍\U0001F469‍\U0001F467\r\nthird line",
                            "keywords": ["نم‌ک"], "authors": ["न्‍"],
                            "company": {"name": "a‍b"}}}
        self.assertEqual(self.chars(fine), [])
        entry = self.r.version_entry("v0.1.0", "c", "h", "u", b"z", "2026-12-04", fine, {})
        self.assertEqual(entry["description"].count("\n"), 2)
        self.assertNotIn("\r", entry["description"], "a CRLF is kept as LF")

    def test_text_is_nfc_and_combining_marks_pass(self):
        # v0.3.12: "e" and U+0301 is the "é" of another text, the same on the page; checked and stored as NFC.
        text = ('[package]\nname = "x/a/b"\nversion = "0.1.0"\ndescription = "café Häuser"\n'
                'keywords = ["réseau"]\nauthors = [{ name = "José" }, "Zoë"]\n'
                '[package.company]\nname = "Ångström"\n').encode("utf-8")
        manifest = self.r.read_manifest({"maola.toml": text})
        self.assertEqual(self.chars(manifest), [])
        package = manifest["package"]
        self.assertEqual(package["description"], "café Häuser")
        self.assertEqual(package["keywords"], ["réseau"])
        self.assertEqual(package["authors"], [{"name": "José"}, "Zoë"])
        self.assertEqual(package["company"]["name"], "Ångström")
        entry = self.r.version_entry("v0.1.0", "c", "h", "u", b"z", "2026-12-04", manifest, {})
        self.assertEqual(entry["description"], "café Häuser")
        # a mark with no letter to join: kept, never refused
        alone = {"package": {**self.BASE, "description": "́ alone"}}
        self.assertEqual(self.chars(alone), [])

    def test_publish_md_says_it(self):
        with open(os.path.join(REPO, "docs", "publish.md"), encoding="utf-8") as f:
            doc = f.read()
        for word in ("U+202E", "invisible", "U+200C", "U+200D"):
            self.assertIn(word, doc)
