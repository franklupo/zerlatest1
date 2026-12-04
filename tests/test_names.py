# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The names: a name is registered once, one folder is one package, reserved names, two registers together. Real git:
# a bare origin and two clones.
import os

from support.bot import BotTest, FakeHost, package
from support.gitkit import ID, sh


def stub_register(r, ids=None):
    # The host as register() reads it: the repository with the id of `ids` (or one per address), the user writes.
    r.repository_info = lambda repo: {"id": ids[0] if ids else abs(hash(repo)) % 100000,
                                      "full_name": repo.split("x:3000/")[1], "owner": {"login": repo.split("/")[-2]},
                                      "default_branch": "main"}
    r.can_write = lambda user, address: True
    r.check_directory = lambda directory, found: None


def reg(r, name, repo="http://x:3000/acme/repo", directory="", user="acme", number=""):
    try:
        r.register(name, False, {"repository": repo, "directory": directory}, user, number)
        return "ok"
    except r.Refused as e:
        return str(e)


def main_packages(origin):
    return sorted(sh("git", "ls-tree", "-r", "--name-only", "main", "--", "packages", cwd=origin).splitlines())


class RegisterOnce(BotTest):
    def setUp(self):
        super().setUp()
        self.origin, (self.A, self.B) = self.bots(2)
        self.ids = [1]
        stub_register(self.A, self.ids)
        stub_register(self.B, self.ids)

    def behind(self, steps):
        self.B.git("fetch", "-q", "origin")
        self.B.git("reset", "-q", "--hard", f"origin/main~{steps}")

    def test_a_name_that_exists_is_refused_its_owner_too(self):
        self.assertEqual(reg(self.A, "x/acme/pkg"), "ok")
        self.assertEqual(reg(self.A, "x/acme/pkg", directory="other"), "x/acme/pkg is already registered")
        pkg = self.A.read_toml(os.path.join(self.A.package_dir("x/acme/pkg"), "package.toml"))
        self.assertEqual(pkg["directory"], "", "not rebound")

    def test_race_other_content_conflicts(self):
        self.assertEqual(reg(self.A, "x/acme/pkg"), "ok")
        # B is behind: it sees no x/acme/pkg, commits, then rebases on main
        self.assertEqual(reg(self.B, "x/acme/pkg", directory="other"), "x/acme/pkg is already registered")
        self.assertEqual(sh("git", "status", "--porcelain", cwd=self.B.ROOT), "", "B clean after")

    def test_race_same_content_refused_after_rebase(self):
        # Two requests are two issues: the number in the message keeps the two commits apart, else in the same second
        # they are one commit (same tree, parent, author, time) and the push of B finds it on main already.
        self.ids[0] = 11
        self.assertEqual(reg(self.A, "x/acme/same", number="1"), "ok")
        self.behind(1)
        self.assertEqual(reg(self.B, "x/acme/same", number="2"), "x/acme/same is already registered by #1")

    def test_race_prefix(self):
        self.ids[0] = 2
        self.assertEqual(reg(self.A, "x/acme/db", repo="http://x:3000/acme/db"), "ok")
        self.behind(1)
        self.ids[0] = 3
        self.assertIn("is the start of another name", reg(self.B, "x/acme/db/sql", repo="http://x:3000/acme/sql"))

    def test_same_folder_of_the_same_repository(self):
        self.ids[0] = 7
        self.assertEqual(reg(self.A, "x/acme/one", repo="http://x:3000/acme/mono", directory="f"), "ok")
        self.assertEqual(reg(self.A, "x/acme/two", repo="http://x:3000/acme/mono", directory="f"),
                         "this folder is already the package x/acme/one")
        self.assertEqual(reg(self.A, "x/acme/three", repo="http://x:3000/acme/mono", directory="g"), "ok")
        self.behind(2)
        self.assertEqual(reg(self.B, "x/acme/two", repo="http://x:3000/acme/mono", directory="f"),
                         "this folder is already the package x/acme/one")
        self.assertEqual(main_packages(self.origin),
                         ["packages/x/acme/one/package.toml", "packages/x/acme/three/package.toml"])


class Reserved(BotTest):
    def setUp(self):
        super().setUp()
        self.origin, (self.A, self.B) = self.bots(2)
        stub_register(self.A)
        stub_register(self.B)

    def reg(self, r, name):
        return reg(r, name, repo="http://x:3000/acme/" + name.split("/")[-1])

    def reserve(self, text):
        with open(os.path.join(self.A.ROOT, "reserved.toml"), "w", newline="\n") as f:
            f.write(text)

    def test_reserved_names(self):
        self.assertEqual(self.A.reserved(), {}, "no file: nothing reserved")
        self.assertEqual(self.reg(self.A, "x/acme/free"), "ok")
        self.reserve('[names."x/acme/evil"]\nreason = "removed for malicious code"\ndate = 2026-12-04\n'
                     '[names."x/acme/kept"]\ndate = 2026-12-01\n')
        sh("git", "add", "reserved.toml", cwd=self.A.ROOT)
        sh("git", *ID, "commit", "-q", "-m", "reserve", cwd=self.A.ROOT)
        sh("git", "push", "-q", "origin", "HEAD:main", cwd=self.A.ROOT)
        evil = "x/acme/evil is reserved: removed for malicious code"
        self.assertEqual(self.reg(self.A, "x/acme/evil"), evil, "exact")
        self.assertEqual(self.reg(self.A, "x/acme/evil/core"), evil, "starts with it")
        self.assertEqual(self.reg(self.A, "x/acme"), evil, "the start of it")
        self.assertEqual(self.reg(self.A, "x/acme/evilx"), "ok", "a longer word is another name")
        self.assertEqual(self.reg(self.A, "x/acme/kept"), "x/acme/kept is reserved: kept by the maintainers")
        # B is behind main, with no reserved.toml: the check after the rebase reads the file of main
        self.assertFalse(os.path.exists(os.path.join(self.B.ROOT, "reserved.toml")))
        self.assertEqual(self.reg(self.B, "x/acme/evil"), evil, "race with the reserve commit")
        self.assertEqual(main_packages(self.origin),
                         ["packages/x/acme/evilx/package.toml", "packages/x/acme/free/package.toml"])

    def test_a_broken_file_never_lets_a_name_through(self):
        self.reserve("names = 3\n")
        with self.assertRaises(RuntimeError) as caught:
            self.reg(self.A, "x/acme/other")
        self.assertIn("reserved.toml", str(caught.exception))
        self.reserve("[names\n")
        with self.assertRaises(Exception) as caught:
            self.reg(self.A, "x/acme/other")
        self.assertNotIsInstance(caught.exception, self.A.Refused)


NAME = "x/acme/pkg"


class TwoRegisters(BotTest):
    def setUp(self):
        super().setUp()
        self.origin, (self.A, self.B) = self.bots(2)
        pa = package(NAME, "http://x:3000/acme/pkg", rid=1)
        self.A.write_package(NAME, pa)
        self.A.commit_main(f"Register {NAME} (#5)", register=pa)

    def test_the_loser_says_by_whom(self):
        pb = package(NAME, "http://x:3000/acme/other", rid=2)
        self.B.write_package(NAME, pb)
        with self.assertRaises(self.B.Refused) as caught:
            self.B.commit_main(f"Register {NAME} (#6)", register=pb)
        self.assertEqual(str(caught.exception), f"{NAME} is already registered by #5")
        self.assertEqual(self.B.name_clash(NAME), f"{NAME} is already registered by #5")
        self.assertEqual(self.B.registered_by("x/acme"), "", "another name: nothing")
        self.assertEqual(sh("git", "status", "--porcelain", cwd=self.B.ROOT), "", "B clean")

    def test_close_published_never_closes_a_register_the_bot_did_not_take(self):
        host = FakeHost().install(self.A)
        five = host.issue(f"register {NAME}", number=5,
                          comments=[("bot", self.A.fenced(f"registered {NAME}: http://x:3000/acme/pkg\nrefused {NAME} 0.1.0: bad"))])
        six = host.issue(f"register {NAME}", number=6)
        seven = host.issue(f"version {NAME}", number=7)
        self.A.close_published([f"{NAME} 0.2.0"])
        self.assertEqual(host.state(five), "closed")
        self.assertEqual(host.state(seven), "closed")
        self.assertEqual(host.state(six), "open")
        self.assertEqual(host.bodies(six), [], "the register that lost stays open, untouched")

    def test_the_run_of_the_loser_answers_and_closes(self):
        host = FakeHost()
        self.B = self.twin(self.A, host)
        self.B.refresh_pages = lambda n: None
        eight = host.issue(f"register {NAME}", number=8)
        self.B.request("8")
        self.assertEqual(host.bodies(eight), [self.B.fenced(f"error: {NAME} is already registered by #5")])
        self.assertEqual(host.state(eight), "closed")
        # another refusal of a register stays open, as before
        nine = host.issue("register Bad/Name", number=9)
        self.B.request("9")
        self.assertEqual(host.state(nine), "open")
        self.assertIn("is not a name of the registry", host.bodies(nine)[0])
        # a version request refused: open
        ten = host.issue("version x/acme/none", number=10)
        self.B.request("10")
        self.assertEqual(host.state(ten), "open")

    def test_the_register_that_took_the_name_reopened_reads_its_tags(self):
        host = FakeHost()
        self.B = self.twin(self.A, host)
        self.B.refresh_pages = lambda n: None
        host.issue(f"register {NAME}", number=5)
        calls = []
        self.B.scan = lambda name: calls.append(name) or self.B.new_result()
        self.B.answer = lambda number, name, result, registered_as=None: calls.append(("answer", registered_as))
        self.B.close_published = lambda *a, **k: None
        self.B.request("5")
        self.assertEqual(calls, [NAME, ("answer", None)])
