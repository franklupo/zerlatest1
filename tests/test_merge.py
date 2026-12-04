# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# Runs that commit together: a [failed] line never beats a publish, versions.toml is merged by entry, package.toml
# written again over main. Real git: a bare origin, two clones, two bots.
import os, tomllib

from support.bot import BotTest, FakeHost, ago, package
from support.gitkit import sh

NAME = "x/acme/pkg"


def stub_scan(r):
    r.same_repository = lambda n, p: None
    r.read_tag = lambda co, p, d, n, tag, v: ("c-" + tag, "2026-12-04", b"zip", "h-" + tag, {"maola.toml": b""})
    r.read_manifest = lambda files: {"package": {}}
    r.check = lambda *a: None


def publishes(r):
    r.upload = lambda name, version, package: ("acme-archive-001", f"http://x:3000/z/{version}.zip", b"zip")


def fails(r):
    def boom(name, version, package):
        raise RuntimeError("POST /repos/acme/acme-archive-001/releases: 500 b''")
    r.upload = boom


def run(r, tags):
    r.remote_tags = lambda p: tags
    res = r.new_result()
    r.scan_package(NAME, True, res)
    return res


class TwoRuns(BotTest):
    OLDER = False

    def setUp(self):
        super().setUp()
        self.origin, (self.A,) = self.bots(1)
        self.A.write_package(NAME, package(NAME, "http://x:3000/acme/pkg"))
        if self.OLDER:
            self.A.write_versions(NAME, {"0.0.9": {"tag": "v0.0.9", "commit": "c0"}})
        self.at(60, lambda: self.A.commit_main("Register"))
        self.B = self.twin(self.A)
        stub_scan(self.A)
        stub_scan(self.B)

    def main_state(self):
        return tomllib.loads(sh("git", "show", f"main:packages/{NAME}/versions.toml", cwd=self.origin))

    def log(self):
        return sh("git", "log", "--format=%s", "main", cwd=self.origin).splitlines()


class OtherDecisions(TwoRuns):
    OLDER = True

    def test_other_decisions_together_both_kept(self):
        publishes(self.A)

        def refuse_v3(name, version, package):
            raise self.B.Refused("bad")
        self.B.upload = refuse_v3
        run(self.A, {"v0.1.0": "c1"})
        run(self.B, {"v0.3.0": "c3", "v0.1.0": "c1"})  # B also reads v0.1.0: refused here (stub), published by A
        m = self.main_state()
        self.assertEqual(set(m["versions"]), {"0.0.9", "0.1.0"})
        self.assertEqual(set(m.get("refused", {})), {"v0.3.0"}, "the published v0.1.0 wins over its refusal")
        self.assertEqual(m["versions"]["0.1.0"]["commit"], "c-v0.1.0", "the publish of A stays")


class FailedNeverBeatsPublish(TwoRuns):

    def test_the_failure_first_then_the_publish(self):
        fails(self.B)
        publishes(self.A)
        rb = run(self.B, {"v0.1.0": "c1"})
        self.assertTrue(rb["failed"])
        self.assertIn("failed", self.main_state(), "B failed first, on main")
        ra = run(self.A, {"v0.1.0": "c1"})
        m = self.main_state()
        self.assertEqual(ra["published"], [f"{NAME} 0.1.0"])
        self.assertFalse(ra["failed"])
        self.assertEqual(self.A.ERRORS, [])
        self.assertIn("0.1.0", m["versions"])
        self.assertFalse(m.get("failed"), "main: version, no failed")
        self.B.published_meanwhile(NAME, rb, fetch=True)
        self.assertEqual(rb["published"], [f"{NAME} 0.1.0"], "B answers published")
        self.assertFalse(rb["failed"])
        self.assertEqual(self.B.ERRORS, [])
        self.assertEqual(len(self.log()), 4)

    def test_the_publish_first_then_the_failure(self):
        fails(self.B)
        publishes(self.A)
        run(self.A, {"v0.1.0": "c1"})
        rb = run(self.B, {"v0.1.0": "c1"})
        m = self.main_state()
        self.assertIn("0.1.0", m["versions"])
        self.assertFalse(m.get("failed"), "main: no failed entry")
        self.assertEqual(rb["published"], [f"{NAME} 0.1.0"])
        self.assertFalse(rb["failed"])
        self.assertEqual(self.B.ERRORS, [])
        self.assertEqual(sh("git", "status", "--porcelain", cwd=self.B.ROOT), "", "B clean")
        self.assertEqual(len(self.log()), 3, "no commit of B")

    def test_both_publish_the_same_version(self):
        publishes(self.A)
        publishes(self.B)
        ra = run(self.A, {"v0.1.0": "c1"})
        rb = run(self.B, {"v0.1.0": "c1"})
        self.assertEqual(ra["published"], [f"{NAME} 0.1.0"])
        self.assertEqual(rb["published"], [f"{NAME} 0.1.0"])
        self.assertEqual(self.A.ERRORS + self.B.ERRORS, [])

    def test_a_failure_with_nothing_on_main_is_written(self):
        fails(self.B)
        sh("git", "-c", "user.name=s", "-c", "user.email=s@s", "commit", "--allow-empty", "-q", "-m", "other",
           cwd=self.A.ROOT)
        sh("git", "push", "-q", "origin", "HEAD:main", cwd=self.A.ROOT)
        rb = run(self.B, {"v0.1.0": "c1"})
        self.assertTrue(rb["failed"])
        self.assertIn("v0.1.0", self.main_state().get("failed", {}), "main moved, failure merged and written")

    # ---- request() end to end (v0.3.6)

    def requests(self):
        host = FakeHost().install(self.A, self.B)
        for r in (self.A, self.B):
            r.refresh_pages = lambda n: None
            r.remote_tags = lambda p: {"v0.1.0": "c1"}
        one = host.issue(f"version {NAME}", number=1, created_at=ago(30))
        two = host.issue(f"version {NAME}", number=2, created_at=ago(30))
        return host, one, two

    def test_a_publishes_between_the_commit_and_the_answer_of_b(self):
        fails(self.B)
        publishes(self.A)
        host, one, two = self.requests()
        real_answer = self.B.answer

        def answer_late(*a, **k):
            self.A.request("1")
            return real_answer(*a, **k)
        self.B.answer = answer_late
        self.B.request("2")
        published = [self.A.fenced(f"published {NAME} 0.1.0")]
        self.assertEqual(host.bodies(one), published)
        self.assertEqual(host.state(one), "closed")
        self.assertEqual(host.bodies(two), published, "B: one answer, published")
        self.assertEqual(host.state(two), "closed")
        self.assertEqual(self.A.ERRORS, [])

    def test_a_publishes_between_the_commit_of_b_and_its_look_at_main(self):
        fails(self.B)
        publishes(self.A)
        host, one, two = self.requests()
        real_pm = self.B.published_meanwhile

        def pm_late(name, result, fetch=False):
            if fetch:
                self.A.answer = lambda *a, **k: None  # A publishes, but has not answered yet
                self.A.close_published = lambda *a, **k: None
                self.A.request("1")
            return real_pm(name, result, fetch)
        self.B.published_meanwhile = pm_late
        self.B.request("2")
        self.assertEqual(host.bodies(two), [self.A.fenced(f"published {NAME} 0.1.0")])
        self.assertEqual(host.state(two), "closed")
        self.assertEqual(self.B.ERRORS, [])


class MergeVersions(BotTest):
    # A publish removes a refusal of another tag at its commit (v0.3.9).
    def setUp(self):
        super().setUp()
        self.origin, (self.A,) = self.bots(1)
        self.B = self.twin(self.A)
        self.A.write_package(NAME, package(NAME))
        self.V = {"tag": "json/v0.1.0", "commit": "c1", "hash": "h"}

    def test_a_refusal_at_the_published_commit_goes(self):
        self.A.write_versions(NAME, {}, refused={
            "v0.1.0": {"commit": "c1", "reason": "the folder of the package has no maola.toml"},
            "v0.2.0": {"commit": "c2", "reason": "other commit: stays"}})
        self.A.commit_main("refused v0.1.0 at c1")
        self.B = self.twin(self.A)
        self.B.decisions(NAME)["versions"]["0.1.0"] = self.V
        self.B.merge_versions(NAME)
        self.assertEqual(list(self.B.versions_state(NAME)[1]), ["v0.2.0"])
        # a refusal at the commit of a version published before, not by this run, stays
        self.B.write_versions(NAME, {"0.0.9": {"tag": "json/v0.0.9", "commit": "c0"}},
                              refused={"v0.0.9": {"commit": "c0", "reason": "old"}})
        self.B.DECISIONS.clear()
        self.B.decisions(NAME)["versions"]["0.1.0"] = self.V
        self.B.merge_versions(NAME)
        self.assertIn("v0.0.9", self.B.versions_state(NAME)[1], "only the versions of this run")

    def test_publish_uses_the_same_rule(self):
        refusals = {"v1": {"commit": "x"}, "v2": {"commit": "y"}}
        self.B.drop_superseded(refusals, [{"commit": "x"}])
        self.assertEqual(list(refusals), ["v2"])


class PackageTomlAgain(BotTest):
    # The round writes a change of package.toml over main as it is now (v0.3.8).
    def test_a_rename_by_two_rounds_and_another_change_meanwhile(self):
        origin, (A,) = self.bots(1)
        A.write_package(NAME, package(NAME, "http://x:3000/acme/pkg"))
        A.commit_main("Register")
        B = self.twin(A)
        A.api = B.api = lambda m, p, b=None, **k: ({"full_name": "acme/pkg2", "owner": {"login": "acme"}}
                                                  if p == "/repositories/1" else None)
        path = lambda r: os.path.join(r.package_dir(NAME), "package.toml")
        self.assertIsNone(A.same_repository(NAME, A.read_toml(path(A))), "A writes the rename")
        self.assertIsNone(B.same_repository(NAME, B.read_toml(path(B))), "B: the same rename, nothing left")
        self.assertEqual(B.ERRORS, [])
        main = tomllib.loads(sh("git", "show", f"main:packages/{NAME}/package.toml", cwd=origin))
        self.assertEqual(main["repository"], "http://x:3000/acme/pkg2")
        # a conflicting line: A writes the archive, B the owner, both from the same main
        A.git("pull", "-q", "origin", "main")
        B.git("pull", "-q", "origin", "main")
        pa = A.read_toml(path(A))
        pa["archive"] = "acme-archive-001"
        A.write_package(NAME, pa)
        A.commit_main("archive")
        A.api = B.api = lambda m, p, b=None, **k: ({"full_name": "bob/pkg2", "owner": {"login": "bob"}}
                                                  if p == "/repositories/1" else None)
        pb = B.read_toml(path(B))
        pb["repository"] = "http://x:3000/bob/pkg2"  # the same owner check passes
        self.assertIsNone(B.same_repository(NAME, pb), "B: owner change committed over the archive of A")
        main = tomllib.loads(sh("git", "show", f"main:packages/{NAME}/package.toml", cwd=origin))
        self.assertEqual(main.get("archive"), "acme-archive-001")
        self.assertEqual(main["owner"], "bob")
