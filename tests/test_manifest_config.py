# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The bot with [manifest] and [registry] language of zerla.toml (v0.3.15): the file of a package, its nested-package
# rule, the answers that name it and its places, a wrong [manifest] that holds every version; the language named by
# the README and config.json. Without them, Maola as before.
import json, os

from support import REPO
from support.bot import BotTest, add_site, load
from support.gitkit import commit_of, plain_repo, sh

NPM = {"file": "package.json", "fields": {"name": "name", "version": "version", "license": "license",
                                          "description": "description", "keywords": "keywords",
                                          "homepage": "homepage", "repository": "repository.url"}}


class WithManifest(BotTest):
    TABLE = None

    def setUp(self):
        super().setUp()
        self.r, self.root = self.registry()
        self.set(self.TABLE)

    def set(self, table):
        self.r.ERRORS.clear()
        self.r.MANIFEST, self.r.MANIFEST_PROBLEMS = self.r.manifests.config(table)

    def refusal(self, files, name="x/a/b", version="1.0.0"):
        with self.assertRaises(self.r.Refused) as caught:
            self.r.check(name, version, self.r.read_manifest(files), b"z")
        return str(caught.exception)


class Default(WithManifest):
    def test_maola_toml_as_before(self):
        self.assertEqual(self.r.MF(), "maola.toml")
        m = self.r.read_manifest({"maola.toml": b'[package]\nname = "x/a/b"\nversion = "1.0.0"\n'})
        self.assertEqual(m, {"package": {"name": "x/a/b", "version": "1.0.0"}})
        self.assertEqual(self.refusal({"maola.toml": b'[package]\nversion = "1.0.0"\n'}),
                         "maola.toml has no `name` in [package]")
        with self.assertRaises(self.r.Refused) as caught:
            self.r.read_manifest({"package.json": b"{}"})
        self.assertEqual(str(caught.exception), "the folder of the package has no maola.toml")

    def test_the_repository_of_maola_toml_is_an_https_address(self):
        text = self.refusal({"maola.toml": b'[package]\nname = "x/a/b"\nversion = "1.0.0"\nrepository = "git@h:a/b"\n'})
        self.assertEqual(text, "`package.repository` in maola.toml is not an https:// address")
        m = self.r.read_manifest({"maola.toml": b'[package]\nname = "x/a/b"\nversion = "1.0.0"\n'
                                                b'repository = "https://h.example/a/b"\n'})
        entry = self.r.version_entry("v1.0.0", "c", "h", "u", b"z", "2026-12-05", m, {})
        self.assertEqual(entry["repository"], "https://h.example/a/b")
        self.assertNotIn("repository", self.r.version_entry("v1.0.0", "c", "h", "u", b"z", "2026-12-05",
                                                            {"package": {}}, {}), "none: no key in versions.toml")

    def test_the_language_is_maola(self):
        self.assertEqual(self.r.language(), {"name": "Maola", "url": "https://github.com/maola-lang/maola"})
        self.assertIn("A registry of packages for [Maola](https://github.com/maola-lang/maola).",
                      self.r.readme_of_registry())
        self.assertIn("`maola.toml` and every refusal", self.r.readme_of_registry())


class Json(WithManifest):
    TABLE = NPM

    def test_read_and_checked(self):
        good = {"package.json": json.dumps({"name": "x/a/b", "version": "1.0.0", "license": "MIT",
                                            "repository": {"type": "git", "url": "https://h.example/a/b"},
                                            "dependencies": {"left-pad": "^1.0.0"}}).encode()}
        m = self.r.read_manifest(good)
        self.r.check("x/a/b", "1.0.0", m, b"z")
        self.assertNotIn("dependencies", m, "a field not in [manifest.fields] is not read")

    def test_the_answers_name_the_file_and_its_places(self):
        bad = {"name": "x/a/c", "version": "2.0.0", "license": "MIT-ish", "homepage": "http://h.example",
               "repository": {"url": "javascript:x"}, "description": "a‮b", "keywords": "one"}
        text = self.refusal({"package.json": json.dumps(bad).encode()})
        for want in ("package.json names `x/a/c`, the registry has `x/a/b`",
                     "the tag says 1.0.0, package.json says 2.0.0",
                     "`license` in package.json is not an SPDX expression",
                     "`homepage` in package.json is not an https:// address",
                     "`repository.url` in package.json is not an https:// address",
                     "`description` in package.json has a control or invisible character, U+202E",
                     "`keywords` in package.json is not a list of strings"):
            self.assertIn(want, text)
        self.assertNotIn("maola.toml", text)
        self.assertNotIn("package.license", text)

    def test_missing_and_unreadable(self):
        self.assertIn("package.json has no `name`", self.refusal({"package.json": b'{"version": "1.0.0"}'}))
        with self.assertRaises(self.r.Refused) as caught:
            self.r.read_manifest({"maola.toml": b""})
        self.assertEqual(str(caught.exception), "the folder of the package has no package.json")
        with self.assertRaises(self.r.Refused) as caught:
            self.r.read_manifest({"package.json": b"{"})
        self.assertTrue(str(caught.exception).startswith("package.json cannot be read: "))
        with self.assertRaises(self.r.Refused) as caught:
            self.r.read_manifest({"package.json": b'{"repository": "github:a/b"}'})
        self.assertEqual(str(caught.exception), "`repository` in package.json is not a table")

    def test_nfc(self):
        m = self.r.read_manifest({"package.json": '{"description": "é"}'.encode()})
        self.assertEqual(m["package"]["description"], "é")

    def test_a_folder_with_the_file_is_another_package(self):
        d, c = commit_of({"package.json": b"{}", "index.js": b"x", "sub/package.json": b"{}", "sub/a.js": b"a",
                          "lib/maola.toml": b"m"})
        files, problems = self.r.tree(d, c, "")
        self.assertEqual(problems, [])
        self.assertEqual(sorted(p for _, p, _ in files), ["index.js", "lib/maola.toml", "package.json"])

    def test_the_readme_names_the_file(self):
        self.assertIn("`package.json` and every refusal", self.r.readme_of_registry())


class Wrong(WithManifest):
    TABLE = {"file": "pkg/package.json"}

    def test_an_error_of_the_round_and_every_version_waits(self):
        self.r.versions_state = lambda name: ({}, {}, {})
        result = self.r.new_result()
        self.r.publish("x/a/b", {}, "", "v1.0.0", "1.0.0", "c", result)
        self.assertEqual(result["waiting"], ["x/a/b 1.0.0"])
        self.assertEqual((result["refused"], result["failed"]), ([], []))
        self.assertEqual(self.r.ERRORS, ["zerla.toml: `file` of [manifest] is the name of a file, no slash, not "
                                         "'pkg/package.json'"])
        self.r.publish("x/a/b", {}, "", "v1.0.1", "1.0.1", "c", result)
        self.assertEqual(len(self.r.ERRORS), 1, "said once")

    def test_a_wrong_manifest_at_load_does_not_stop_the_bot(self):
        root = plain_repo()
        with open(os.path.join(root, "zerla.toml"), "a", newline="\n") as f:
            f.write('\n[manifest]\nfile = "package.json"\nformat = "yaml"\n')
        r = load(root)
        self.assertIsNone(r.MANIFEST)
        self.assertEqual(r.manifest_summary()["file"], "maola.toml")
        self.assertEqual(r.ERRORS, ["zerla.toml: `format` of [manifest] is \"toml\" or \"json\", not 'yaml'"])


class Language(WithManifest):
    def language(self, value):
        self.r.ERRORS.clear()
        self.r.CONFIG["registry"]["language"] = value
        return self.r.language()

    def test_written(self):
        rust = {"name": "Rust", "url": "https://www.rust-lang.org"}
        self.assertEqual(self.language(rust), rust)
        self.assertIn("A registry of packages for [Rust](https://www.rust-lang.org).", self.r.readme_of_registry())
        self.assertEqual(self.r.ERRORS, [])

    def test_wrong_is_an_error_and_maola_stays(self):
        cases = [("Rust", "`language` of [registry] is a table with `name` and `url`"),
                 ({"name": "", "url": "https://r.example"}, "`name` of `language` of [registry]"),
                 ({"name": "R‮", "url": "https://r.example"}, "`name` of `language` of [registry]"),
                 ({"name": "R", "url": "http://r.example"}, "`url` of `language` of [registry]"),
                 ({"name": "R"}, "`url` of `language` of [registry]"),
                 ({"name": "R", "url": "https://r.example", "logo": "x"}, "has a key other than `name` and `url`")]
        for value, want in cases:
            with self.subTest(value=value):
                self.assertEqual(self.language(value)["name"], "Maola")
                self.assertTrue(self.r.ERRORS and all(e.startswith("zerla.toml: ") for e in self.r.ERRORS))
                self.assertTrue(any(want in e for e in self.r.ERRORS), self.r.ERRORS)


class OnTheSite(BotTest):
    def test_config_json_carries_the_language_and_the_manifest(self):
        origin, (r,) = self.bots(1)
        self.route_registry(origin)
        add_site(r.ROOT)
        r.downloads = lambda: {}
        r.CONFIG["registry"]["language"] = {"name": "JavaScript", "url": "https://developer.mozilla.org"}
        r.MANIFEST, r.MANIFEST_PROBLEMS = r.manifests.config(NPM)
        r.index()
        config = json.loads(sh("git", "show", "pages:config.json", cwd=origin))
        self.assertEqual(config["language"], {"name": "JavaScript", "url": "https://developer.mozilla.org"})
        self.assertEqual(config["manifest"], {"file": "package.json", "format": "json",
                                              "fields": sorted(NPM["fields"])})
        self.assertEqual(r.ERRORS, [])

    def test_the_site_reads_the_language_and_the_file(self):
        # The site names the language and the file from config.json, not Maola and maola.toml written in it.
        with open(os.path.join(REPO, "site", "app.js"), encoding="utf-8") as f:
            app = f.read()
        for word in ("CFG.language", "CFG.manifest"):
            self.assertIn(word, app)
        for text in ("its <code>maola.toml</code>", "'Maola &ge; '", "'Maola packages'",
                     "<code>maola/pkg/db/sqlite</code>"):
            self.assertNotIn(text, app)
        # The line of [dependencies] is of maola.toml: shown only when the manifest is maola.toml.
        self.assertIn("MF()==='maola.toml'?", app)
