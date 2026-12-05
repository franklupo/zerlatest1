# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The README of a registry: the round replaces the README of the template (or none) with one written from zerla.toml,
# never a README the owner changed; update keeps it in a merge of Zerla.
import hashlib, os

from support import REPO
from support.bot import BotTest, load
from support.gitkit import ID, ZERLA_TOML, posix, run, scratch, sh

TEMPLATE = os.path.join(REPO, "README.md")


def template_text():
    with open(TEMPLATE, "rb") as f:
        return f.read()


class Readme(BotTest):
    def setUp(self):
        super().setUp()
        self.origin, (self.r,) = self.bots(1)
        self.r.CONFIG["site"] = {"title": "Acme packages", "tagline": "The packages of Acme",
                                 "owner": {"name": "Acme Srl", "url": "https://acme.example"}}
        self.r.CONFIG["update"] = {"from": "https://forge.example/zerla/zerla"}

    def readme(self, where=None):
        with open(os.path.join(where or self.r.ROOT, "README.md"), encoding="utf-8") as f:
            return f.read()

    def put(self, data):
        with open(os.path.join(self.r.ROOT, "README.md"), "wb") as f:
            f.write(data)
        run(["git", "add", "README.md"], self.r.ROOT)
        run(["git", *ID, "commit", "-q", "-m", "readme"], self.r.ROOT)
        run(["git", "push", "-q", "origin", "HEAD:main"], self.r.ROOT)

    def on_origin(self):
        return sh("git", "--git-dir", self.origin, "show", "main:README.md", cwd=self.r.ROOT)

    def test_the_readme_of_this_version_is_known(self):
        # A version of Zerla that changes README.md lists its hash: else the round never replaces it.
        self.assertIn(self.r.text_hash(template_text()), self.r.TEMPLATE_READMES)
        lf = template_text().replace(b"\r\n", b"\n")
        self.assertEqual(self.r.text_hash(lf.replace(b"\n", b"\r\n")), self.r.text_hash(lf))

    def test_none_is_written(self):
        self.assertTrue(self.r.registry_readme())
        text = self.readme()
        self.assertTrue(text.startswith("# Acme packages\n"))  # no SPDX header: the README is the owner's
        self.assertIn("# Acme packages\n", text)
        self.assertIn("The packages of Acme", text)
        self.assertIn("<http://pages.test>", text)
        self.assertIn("[publish](docs/publish.md)", text)
        self.assertIn("maola deps add", text)
        self.assertIn('"<owner>" = "http://pages.test"', text)
        self.assertIn("Run by [Acme Srl](https://acme.example).", text)
        version = self.r.zerla_version()
        self.assertIn(f"Made with [Zerla{' ' + version if version else ''}](https://forge.example/zerla/zerla).", text)
        self.assertNotIn("\u2014", text)
        self.assertNotIn("\u2013", text)
        self.assertEqual(self.on_origin(), text.strip())
        self.assertEqual(sh("git", "status", "--porcelain", cwd=self.r.ROOT), "")

    def test_the_readme_of_the_template_is_replaced(self):
        self.put(template_text())
        self.assertTrue(self.r.registry_readme())
        self.assertIn("# Acme packages\n", self.readme())

    def test_an_older_readme_of_the_template_is_replaced(self):
        # A first merge of Zerla with --allow-unrelated-histories keeps the README of the registry (merge=ours): the
        # README of the version it was made from, older than the one it runs.
        old = sh("git", "-C", REPO, "show", "v0.3.11:README.md", cwd=REPO) if sh(
            "git", "-C", REPO, "tag", "-l", "v0.3.11", cwd=REPO) else None
        if old is None:
            self.skipTest("no tag v0.3.11 in this clone of Zerla")
        self.put((old + "\n").encode())
        self.assertTrue(self.r.registry_readme())
        self.assertIn("# Acme packages\n", self.readme())

    def test_a_readme_of_the_owner_is_never_touched(self):
        for data in (template_text() + b"\nOurs.\n", b"# Ours\n"):
            with self.subTest(data[:10]):
                self.put(data)
                self.assertFalse(self.r.registry_readme())
                with open(os.path.join(self.r.ROOT, "README.md"), "rb") as f:
                    self.assertEqual(f.read(), data)

    def test_a_generated_readme_is_not_written_again(self):
        self.assertTrue(self.r.registry_readme())
        self.r.CONFIG["site"]["tagline"] = "Another"
        self.assertFalse(self.r.registry_readme())
        self.assertNotIn("Another", self.readme())

    def test_the_defaults(self):
        self.r.CONFIG.pop("site")
        self.r.CONFIG.pop("update")
        text = self.r.readme_of_registry()
        self.assertIn("# acme\n", text)
        self.assertNotIn("Run by", text)
        self.assertIn("](https://github.com/maola-lang/zerla).", text)
        self.r.CONFIG["site"] = {"owner": {"name": "Acme", "url": ""}}
        self.assertIn("Run by Acme.", self.r.readme_of_registry())

    def test_the_commands_of_use(self):
        # Default: the command of Maola, after the [registries] of its config.toml.
        text = self.r.readme_of_registry()
        self.assertIn("## Use it\n", text)
        self.assertIn("Maola:\n\n```shell\nmaola deps add <name>\n```", text)
        self.assertIn('[registries]\n"<owner>" = "http://pages.test"', text)
        # Other commands: the placeholders of the package as <name> and <version>, the registry filled in, and no
        # [registries] of Maola without a command of maola.
        self.r.CONFIG["use"] = {"commands": [
            {"label": "Other tool", "run": "tool add {name}@{version} {pages} {registry}"},
            {"label": "Pinned", "run": "tool pin {name}"}]}
        text = self.r.readme_of_registry()
        self.assertIn("Other tool:\n\n```shell\ntool add <name>@<version> http://pages.test acme\n```", text)
        self.assertIn("Pinned:\n\n```shell\ntool pin <name>\n```", text)
        self.assertNotIn("[registries]", text)
        self.assertNotIn("maola deps add", text)
        self.r.CONFIG["use"]["commands"].append({"label": "Maola", "run": "maola deps add {name}@{version}"})
        text = self.r.readme_of_registry()
        self.assertIn("[registries]", text)
        self.assertIn("maola deps add <name>@<version>", text)
        self.assertNotIn("\u2014", text)
        self.assertNotIn("\u2013", text)

    def test_main_moved_meanwhile(self):
        other = os.path.join(scratch("other-"), "other")
        run(["git", "clone", "-q", self.origin, other], self.r.ROOT)
        with open(os.path.join(other, "x.txt"), "w") as f:
            f.write("x")
        run(["git", "add", "."], other)
        run(["git", *ID, "commit", "-q", "-m", "x"], other)
        run(["git", "push", "-q", "origin", "HEAD:main"], other)
        head = sh("git", "rev-parse", "HEAD", cwd=self.r.ROOT)
        self.assertFalse(self.r.registry_readme())
        self.assertEqual(sh("git", "rev-parse", "HEAD", cwd=self.r.ROOT), head, "the commit stays out of this run")
        self.assertFalse(os.path.exists(os.path.join(self.r.ROOT, "README.md")))


class UpdateKeepsTheReadme(BotTest):
    # A version of Zerla that changes README.md: the merge of update keeps the README of the registry, generated
    # or edited, by the rule README.md merge=ours that update adds when it is missing.
    def setUp(self):
        super().setUp()
        self.source = scratch("zsrc-")
        run(["git", "init", "-q", "-b", "main", self.source], self.source)
        self.write("CHANGELOG.md", "# Changelog\n\n## v0.0.1\n\n- one\n")
        self.write("README.md", "# Zerla\n\nthe template\n")
        self.write("zerla.toml", ZERLA_TOML)
        run(["git", "add", "."], self.source)
        run(["git", *ID, "commit", "-q", "-m", "one"], self.source)
        run(["git", "tag", "v0.0.1"], self.source)
        self.write("CHANGELOG.md", "# Changelog\n\n## v0.0.2\n\n- two\n\n## v0.0.1\n\n- one\n")
        self.write("README.md", "# Zerla\n\nthe template, again\n")
        run(["git", *ID, "commit", "-q", "-am", "two"], self.source)
        run(["git", "tag", "v0.0.2"], self.source)
        self.origin = posix(os.path.join(scratch("zorigin-"), "origin.git"))
        run(["git", "clone", "-q", "--bare", self.source, self.origin], self.source)
        run(["git", "--git-dir", self.origin, "update-ref", "refs/heads/main", "v0.0.1"], self.source)
        self.route_registry(self.origin)
        self.work = os.path.join(scratch("zwork-"), "work")
        run(["git", "clone", "-q", "-b", "main", self.origin, self.work], self.source)

    def write(self, name, text):
        with open(os.path.join(self.source, name), "w", newline="\n") as f:
            f.write(text)

    def test_the_merge_keeps_the_readme_of_the_registry(self):
        r = load(self.work)
        r.CONFIG["update"] = {"from": self.source}
        r.TEMPLATE_READMES = {r.text_hash(b"# Zerla\n\nthe template\n")}
        self.assertTrue(r.registry_readme())
        generated = sh("git", "show", "HEAD:README.md", cwd=self.work)
        pulls = []

        def api(method, path, body=None, **k):
            if path.startswith("/repos/acme/reg/pulls?"):
                return []
            if path == "/repos/acme/reg/pulls" and method == "POST":
                pulls.append(body["head"])
                return {}
            raise AssertionError((method, path))
        r.api = api
        r.update()
        self.assertEqual(pulls, ["zerla-v0.0.2"])
        self.assertEqual(sh("git", "--git-dir", self.origin, "show", "zerla-v0.0.2:README.md", cwd=self.work), generated)
        self.assertIn("README.md merge=ours", sh("git", "--git-dir", self.origin, "show", "zerla-v0.0.2:.gitattributes",
                                                  cwd=self.work))
        self.assertIn("v0.0.2", sh("git", "--git-dir", self.origin, "show", "zerla-v0.0.2:CHANGELOG.md", cwd=self.work))



class RepositoryFields(BotTest):
    # The website of the repository of the registry is its site; its description, when empty, the tagline.
    def bot(self, github=False):
        from support.host import FakeHost
        where = {"forge": "https://github.com"} if github else {}
        r, _ = self.registry(**where)
        r.CONFIG["site"] = {"tagline": "The packages of Acme"}
        host = FakeHost(github=github).install(r)
        host.patched = []
        host.on("PATCH", r"^/repos/acme/reg$", lambda method, path, body: host.patched.append((path, body)))
        return r, host, host.repos["acme/reg"]

    def patches(self, host):
        return host.patched

    def test_both_set_on_forgejo_and_github(self):
        for github in (False, True):
            with self.subTest(github=github):
                r, host, repo = self.bot(github)
                r.repository_fields()
                key = "homepage" if github else "website"
                self.assertEqual(self.patches(host), [("/repos/acme/reg", {key: "http://pages.test",
                                                                           "description": "The packages of Acme"})])
                self.assertEqual((repo["website"], repo["description"]), ("http://pages.test", "The packages of Acme"))
                r.repository_fields()
                self.assertEqual(len(self.patches(host)), 1, "nothing to change the second time")

    def test_a_description_is_kept(self):
        r, host, repo = self.bot()
        repo["description"] = "Ours"
        repo["website"] = "http://pages.test/"
        r.repository_fields()
        self.assertEqual(self.patches(host), [])
        repo["website"] = "http://old.test"
        r.repository_fields()
        self.assertEqual(self.patches(host), [("/repos/acme/reg", {"website": "http://pages.test"})])
        self.assertEqual(repo["description"], "Ours")

    def test_no_tagline_no_description(self):
        r, host, repo = self.bot()
        r.CONFIG["site"] = {}
        r.repository_fields()
        self.assertEqual(self.patches(host), [("/repos/acme/reg", {"website": "http://pages.test"})])

    def test_a_refusal_is_not_an_error_of_the_round(self):
        for code in (403, 404):
            with self.subTest(code):
                r, host, repo = self.bot(github=True)
                host.fail("PATCH", r"^/repos/acme/reg$", code)
                r.repository_fields()
                self.assertEqual(r.ERRORS, [])
                self.assertEqual(repo["website"], "")

    def test_another_failure_is(self):
        r, host, _ = self.bot()
        host.fail("PATCH", r"^/repos/acme/reg$", 422)
        with self.assertRaises(r.HostError):
            r.repository_fields()
