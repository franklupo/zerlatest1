# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# `python tools/registry.py check [path]` (v0.3.16): every problem of a zerla.toml, one line each with the key and the
# value, exit 1 on any; no network, no token, no environment of a workflow.
import os, subprocess, sys, unittest

from support import REPO, REGISTRY_PY, scratch
from support.bot import BotTest, FakeHost, load

sys.path.insert(0, os.path.join(REPO, "tools"))
import config  # noqa: E402

GOOD = '[registry]\nname = "acme"\npages = "https://packages.acme.example"\n'


def check(text, name="zerla.toml"):
    folder = scratch("zcheck-")
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return run(path)


def run(*args):
    environment = {k: v for k, v in os.environ.items()
                   if k not in ("FORGE_URL", "ZERLA_BOT_TOKEN", "REGISTRY_REPOSITORY")}
    environment["PYTHONIOENCODING"] = "utf-8"
    done = subprocess.run([sys.executable, REGISTRY_PY, "check", *args], capture_output=True, text=True,
                          encoding="utf-8", env=environment, timeout=60, cwd=scratch("zcwd-"))
    return done.returncode, done.stdout + done.stderr




class CheckCommand(unittest.TestCase):
    def test_a_right_file(self):
        code, out = check(GOOD)
        self.assertEqual(code, 0, out)
        self.assertIn("no problem", out)

    def test_the_example_and_the_examples(self):
        for path in ("zerla.toml.example", "examples/maola/zerla.toml", "examples/cargo/zerla.toml",
                     "examples/npm/zerla.toml"):
            with self.subTest(path):
                code, out = run(os.path.join(REPO, path))
                self.assertEqual(code, 0, out)

    def test_every_problem_with_its_key_and_value(self):
        code, out = check(GOOD + '[packages]\nmax_size_mb = 0\n[archives]\nstore = "cloud"\n'
                          '[site]\naccent = "red"\ncolour = "x"\n[access]\nregister = "closed"\nallow = ["Acme"]\n'
                          '[use]\ncommands = [{ label = "x", run = "add {nome}" }]\n[extra]\n')
        self.assertEqual(code, 1, out)
        for expected in ("`max_size_mb` of [packages] is a whole number above 0, not 0",
                         "`store` of [archives] is \"archives\" or \"registry\", not 'cloud'",
                         "`accent` of [site] is a color", "'red'",
                         "[site] has a key other than", "colour",
                         "`register` of [access] is \"open\", \"approval\" or \"members\", not 'closed'",
                         "`allow` of [access] has 'Acme'",
                         "{nome}",
                         "the tables are", "[extra]"):
            self.assertIn(expected, out)
        self.assertEqual(len([l for l in out.splitlines() if l.strip()]), 8, out)

    def test_required_keys(self):
        code, out = check('[registry]\nname = "a b"\n')
        self.assertEqual(code, 1)
        self.assertIn("`pages` of [registry] is required", out)
        self.assertIn("`name` of [registry] is a name of a repository", out)

    def test_not_toml(self):
        code, out = check("[registry\n")
        self.assertEqual(code, 1)
        self.assertIn("not TOML", out)

    def test_no_file(self):
        code, out = run(os.path.join(scratch("zempty-"), "zerla.toml"))
        self.assertEqual(code, 1)
        self.assertIn("cannot be read", out)

    def test_the_default_path(self):
        folder = scratch("zdefault-")
        with open(os.path.join(folder, "zerla.toml"), "w", encoding="utf-8") as f:
            f.write(GOOD + "[site]\nlogo = \"assets/none.svg\"\n")
        environment = {k: v for k, v in os.environ.items() if k not in ("FORGE_URL", "ZERLA_BOT_TOKEN")}
        done = subprocess.run([sys.executable, REGISTRY_PY, "check"], capture_output=True, text=True, cwd=folder,
                              env=environment, timeout=60)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("a file the registry does not have", done.stdout)


class Problems(unittest.TestCase):
    def test_every_table(self):
        found = config.problems({
            "registry": {"name": "acme", "pages": "ftp://x", "official": "maola/pkg", "api": "gitlab",
                         "maintainers": ["@anna"], "language": {"name": ""}},
            "manifest": {"file": "a/b"},
            "owners": {"Acme": []},
            "site": {"owner": {"name": 1}, "links": [{"text": "x"}], "banner_link": "javascript:x"},
            "update": {"from": 3},
            "access": {"versions": "members", "allow": "acme.example", "other": 1},
        })
        for expected in ("`pages` of [registry]", "`official` of [registry]", "`api` of [registry]",
                         "`maintainers` of [registry]", "`name` of `language` of [registry]",
                         "`file` of [manifest]", "[owners] has 'Acme'", "`Acme` of [owners]",
                         "`name` of `owner` of [site]", "`links` 1 of [site]", "`banner_link` of [site]",
                         "`from` of [update]", "`versions` of [access]", "`allow` of [access] is a list",
                         "[access] has a key other than"):
            self.assertTrue(any(expected in p for p in found), (expected, found))

    def test_the_owners_of_allow(self):
        self.assertEqual(config.access_problems({"allow": ["corsinvest.it", "github.com/franklupo"]}), [])
        self.assertEqual(len(config.access_problems({"allow": ["github.com/", "a/b/c", "Corsinvest.it", 3]})), 4)

    def test_a_wrong_access_waits_on_everything(self):
        self.assertEqual(config.access({}), ({"register": "open", "versions": "open", "allow": []}, []))
        found, problems = config.access({"access": {"register": "never"}})
        self.assertEqual(found, {"register": "approval", "versions": "approval", "allow": []})
        self.assertEqual(len(problems), 1)


class ConfigIssue(BotTest):
    # A zerla.toml error found by a round: one issue for the maintainers, labelled `config error`, with the problems,
    # updated when they change, closed by the round once the file is right. The round still fails on them.
    def setUp(self):
        super().setUp()
        self.r, self.root = self.registry()
        self.host = FakeHost().install(self.r)
        self.r.CONFIG["registry"]["maintainers"] = ["anna"]

    def issues(self):
        return [i for i in self.host.issues.values() if "config error" in self.host.label_names(i["number"])]

    def test_opened_updated_closed(self):
        self.r.CONFIG["use"] = {"commands": []}
        self.r.check_config()
        (issue,) = self.issues()
        self.assertEqual(issue["title"], "zerla.toml has errors")
        self.assertIn("`commands` of [use]", issue["body"])
        self.assertIn("For @anna.", issue["body"])
        self.assertTrue(any("`commands` of [use]" in e for e in self.r.ERRORS), "the round still fails")
        self.r.ERRORS.clear()
        self.r.check_config()
        self.assertEqual(len(self.issues()), 1)
        self.assertEqual(self.host.bodies(issue["number"]), [], "the same problems: nothing said again")
        self.r.CONFIG["access"] = {"register": "never"}
        self.r.check_config()
        self.assertEqual(len(self.issues()), 1)
        self.assertIn("`register` of [access]", self.host.issues[issue["number"]]["body"])
        self.assertEqual(self.host.bodies(issue["number"]), ["updated: zerla.toml has errors\n\nFor @anna."])
        del self.r.CONFIG["use"], self.r.CONFIG["access"]
        self.r.ERRORS.clear()
        self.r.check_config()
        self.assertEqual(self.host.state(issue["number"]), "closed")
        self.assertIn("right again", self.host.bodies(issue["number"])[-1])
        self.assertEqual(self.r.ERRORS, [])

    def test_a_right_file_opens_nothing(self):
        self.r.check_config()
        self.assertEqual(self.host.issues, {})
        self.assertEqual(self.r.ERRORS, [])

    def test_a_file_the_bot_cannot_run_with(self):
        with open(os.path.join(self.root, "zerla.toml"), "w", encoding="utf-8", newline="\n") as f:
            f.write('[registry]\nname = "acme"\nmaintainers = ["anna"]\n[archives]\nstore = "cloud"\n')
        r = load(self.root)
        host = FakeHost().install(r)
        self.assertEqual(len(r.FATAL), 2, r.FATAL)
        r.check_config()
        (issue,) = host.issues.values()
        self.assertIn("`pages` of [registry] is required", issue["body"])
        self.assertIn("`store` of [archives]", issue["body"])
        self.assertIn("For @anna.", issue["body"])
        self.assertEqual(len(r.ERRORS), 2)

    def test_not_toml(self):
        with open(os.path.join(self.root, "zerla.toml"), "w", encoding="utf-8", newline="\n") as f:
            f.write("[registry\n")
        r = load(self.root)
        self.assertEqual(len(r.FATAL), 1)
        self.assertIn("not TOML", r.FATAL[0])

    def test_every_command_stops_on_it(self):
        with open(os.path.join(self.root, "zerla.toml"), "w", encoding="utf-8", newline="\n") as f:
            f.write('[registry]\nname = "acme"\n')
        environment = {**os.environ, "FORGE_URL": "http://x:3000", "ZERLA_BOT_TOKEN": "t",
                       "REGISTRY_REPOSITORY": "acme/reg", "PYTHONIOENCODING": "utf-8"}
        done = subprocess.run([sys.executable, REGISTRY_PY, "index"], capture_output=True, text=True, cwd=self.root,
                              env=environment, timeout=60)
        self.assertEqual(done.returncode, 1)
        self.assertIn("error: zerla.toml: `pages` of [registry] is required", done.stderr)
