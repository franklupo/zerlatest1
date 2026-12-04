# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The branch pages: pushed only over the commit read, the READMEs kept, the index of every package, the owner from
# the repository. Real git: the address of the registry leads to a bare origin.
import json, os

from support import slow
from support.bot import BotTest, add_site, entry, package
from support.gitkit import ID, run, scratch, sh


class PushPages(BotTest):
    def setUp(self):
        super().setUp()
        self.origin, (self.r,) = self.bots(1)
        self.route_registry(self.origin)
        self.m1 = sh("git", "rev-parse", "HEAD", cwd=self.r.ROOT)

    def pages_repo(self, built, text, push=False):
        d = scratch("pages-")
        run(["git", "init", "-q", "-b", "pages", d], d)
        with open(os.path.join(d, "who"), "w") as f:
            f.write(text)
        run(["git", "add", "."], d)
        run(["git", *ID, "commit", "-q", "-m", f"The index of main {built}"], d)
        if push:
            run(["git", "push", "-q", "-f", self.origin, "pages"], d)
        return d

    def who(self):
        return sh("git", "show", "pages:who", cwd=self.origin)

    @slow
    def test_push_pages_over_the_commit_read(self):
        # a newer main m2 on the origin
        other = self.twin(self.r)
        with open(os.path.join(other.ROOT, "f"), "w") as f:
            f.write("2")
        run(["git", "add", "."], other.ROOT)
        run(["git", *ID, "commit", "-q", "-m", "m2"], other.ROOT)
        run(["git", "push", "-q", "origin", "HEAD:main"], other.ROOT)
        m2 = sh("git", "rev-parse", "HEAD", cwd=other.ROOT)
        self.r.push_pages(self.pages_repo(self.m1, "mine-1"), self.m1, "")
        self.assertEqual(self.who(), "mine-1", "no pages: written")
        lease = sh("git", "rev-parse", "pages", cwd=self.origin)
        self.r.push_pages(self.pages_repo(self.m1, "mine-2"), self.m1, lease)
        self.assertEqual(self.who(), "mine-2", "lease right: written")
        self.pages_repo(m2, "newer", push=True)
        self.r.push_pages(self.pages_repo(self.m1, "mine-3"), self.m1, lease)
        self.assertEqual(self.who(), "newer", "moved to a newer main: it stays, no error")
        self.pages_repo("0" * 40, "older", push=True)
        self.r.push_pages(self.pages_repo(self.m1, "mine-4"), self.m1, lease)
        self.assertEqual(self.who(), "mine-4", "moved, from an older main: written over")
        self.pages_repo(self.m1, "same", push=True)
        self.r.push_pages(self.pages_repo(self.m1, "mine-5"), self.m1, lease)
        self.assertEqual(self.who(), "same", "moved, from this main: stays")

    def test_readmes_of_names_not_registered_go(self):
        d = scratch("pages-")
        run(["git", "init", "-q", "-b", "pages", d], d)
        for rel, text in {"readme/x/a/keep.md": "k",
                          "readme/x/a/keep.json": json.dumps({"version": "1.0.0", "commit": "c" * 40}),
                          "readme/x/a/gone.md": "g", "readme/x/a/gone.json": "{}", "readme/x/a/empty.md": "e"}.items():
            p = os.path.join(d, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as f:
                f.write(text)
        run(["git", "add", "."], d)
        run(["git", *ID, "commit", "-q", "-m", "The index of main " + "0" * 40], d)
        run(["git", "push", "-q", "-f", self.origin, "pages"], d)
        r = self.r
        r.write_package("x/a/keep", package("x/a/keep", "http://x:3000/a/keep", rid=1, owner="a"))
        r.write_package("x/a/empty", package("x/a/empty", "http://x:3000/a/empty", rid=2, owner="a"))
        r.write_versions("x/a/keep", {"1.0.0": entry(readme="yes")})
        r.commit_main("pk")
        add_site(r.ROOT)
        r.downloads = lambda: {}
        r.owner_of = lambda login: {"login": login, "url": "u", "avatar": ""}
        r.index()
        tree = sh("git", "ls-tree", "-r", "--name-only", "pages", "--", "readme", cwd=self.origin).splitlines()
        self.assertEqual(tree, ["readme/x/a/keep.json", "readme/x/a/keep.md"])


class IndexData(BotTest):
    def test_latest_version(self):
        r, _ = self.registry()
        self.assertEqual(r.latest_version({"1.0.0": {}, "2.0.0-rc.1": {}, "0.9.0": {}}), "1.0.0")
        self.assertEqual(r.latest_version({"1.0.0": {"yanked": True}, "0.9.0": {}}), "0.9.0")
        self.assertEqual(r.latest_version({"1.0.0-rc.1": {}, "1.0.0-beta": {}}), "1.0.0-rc.1")
        self.assertEqual(r.latest_version({"1.0.0": {"yanked": True}}), "1.0.0")

    def test_index_of_every_package(self):
        origin, (r,) = self.bots(1)
        self.route_registry(origin)
        r.write_package("x/a/lib", package("x/a/lib", "http://x:3000/maola-lang/lib", rid=1, owner="zerla-admin"))
        r.write_versions("x/a/lib", {"1.0.0": entry()})
        # app: its old version used lib, its latest does not
        r.write_package("x/a/app", package("x/a/app", "http://x:3000/a/app", rid=2, owner="a"))
        r.write_versions("x/a/app", {"0.1.0": entry(dependencies=["x/a/lib 1.0.0"]), "0.2.0": entry()})
        # tool: the latest stable uses lib, a newer pre-release does not
        r.write_package("x/a/tool", package("x/a/tool", "http://x:3000/a/tool", rid=3, owner="a"))
        r.write_versions("x/a/tool", {"1.0.0": entry(dependencies=["x/a/lib 1.0.0"]), "2.0.0-rc.1": entry()})
        r.write_package("x/a/new", package("x/a/new", "http://x:3000/corsinvest/new", rid=4, owner="zerla-admin"))
        r.commit_main("pk")
        add_site(r.ROOT)
        r.downloads = lambda: {}
        r.owner_of = lambda login: {"login": login, "url": "http://x:3000/" + login, "avatar": ""}
        r.index()
        show = lambda path: json.loads(sh("git", "show", f"pages:{path}", cwd=origin))
        lib = show("index/x/a/lib.json")
        self.assertEqual(lib["used_by"], ["x/a/tool"], "used_by from the latest stable")
        self.assertEqual(lib["owners"][0]["login"], "maola-lang", "owner from the repository")
        new = show("index/x/a/new.json")
        self.assertEqual(new["versions"], [])
        self.assertEqual(new["owners"][0]["login"], "corsinvest")
        self.assertTrue(new["repository"].endswith("/new"))
        search = show("search.json")
        self.assertEqual(search["registered"], ["x/a/new"])
        self.assertNotIn("x/a/new", [p["name"] for p in search["packages"]])
        self.assertEqual([p["used_by"] for p in search["packages"] if p["name"] == "x/a/lib"], [1])

    def test_the_round_corrects_the_owner_once(self):
        r, _ = self.registry()
        r.write_package("x/a/lib", package("x/a/lib", "http://x:3000/maola-lang/lib", rid=1, owner="zerla-admin"))
        commits = []
        r.commit_main = lambda message, **k: commits.append(message)
        r.api = lambda method, path, body=None, **k: ({"full_name": "maola-lang/lib", "owner": {"login": "maola-lang"}}
                                                     if path == "/repositories/1" else None)
        read = lambda: r.read_toml(os.path.join(r.package_dir("x/a/lib"), "package.toml"))
        self.assertIsNone(r.same_repository("x/a/lib", read()))
        self.assertEqual(read()["owner"], "maola-lang")
        self.assertEqual(commits, ["Package x/a/lib: owner maola-lang"])
        commits.clear()
        self.assertIsNone(r.same_repository("x/a/lib", read()))
        self.assertEqual(commits, [], "second round: nothing")
        r.api = lambda method, path, body=None, **k: {"full_name": "evil/lib", "owner": {"login": "evil"}}
        self.assertIn("moved to another owner", r.same_repository("x/a/lib", read()))
        self.assertEqual(commits, [], "moved: no owner change")
