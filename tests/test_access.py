# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# [access] of zerla.toml (v0.3.16): a register or a version of an owner not in `allow` waits for the approval of the
# maintainers (the label `approved`, put by an account with triage or write on the registry repository, read from
# the host), or, register = "members", is refused. The defaults, open and open, change nothing.
import subprocess, tomllib

from support import slow
from support.bot import BotTest, FakeHost, ago, load
from support.gitkit import PackageRepo, plain_repo, route
from support.host import GITHUB

NAME = "x/anna/pkg"
ADDRESS = "http://x:3000/anna/pkg"


def manifest(version):
    return {"maola.toml": f'[package]\nname = "{NAME}"\nversion = "{version}"\nlicense = "MIT"\n'.encode()}


class Clock:
    # The time of the host, moved by the test: what the bot listed before the label, and after it. Two hours ago and
    # on: the commits of the bot, at the real time, come after every issue.
    def __init__(self):
        self.minute = 0

    def __call__(self):
        return ago(7200 - 60 * self.minute)


class Access(BotTest):
    def setUp(self):
        super().setUp()
        self.origin, (self.r,) = self.bots(1)
        self.route_registry(self.origin)
        self.host = FakeHost().install(self.r)
        self.clock = self.host.clock = Clock()
        self.host.repo("anna/pkg", owner_kind="user")
        registry = self.host.repos["acme/reg"]
        registry["admin"] = True
        registry["permissions"] = {"mara": "write", "tom": "read"}
        self.package = PackageRepo()
        route(ADDRESS, self.package.path)
        self.package.tag("v1.0.0", manifest("1.0.0"))
        self.r.CONFIG["registry"]["maintainers"] = ["mara"]

    def versions(self):
        try:
            text = subprocess.run(["git", "show", f"main:packages/{NAME}/versions.toml"], cwd=self.origin,
                                  capture_output=True, check=True).stdout.decode()
        except subprocess.CalledProcessError:
            return None
        return sorted(tomllib.loads(text).get("versions", {}))

    def registered(self):
        done = subprocess.run(["git", "show", f"main:packages/{NAME}/package.toml"], cwd=self.origin,
                              capture_output=True)
        return done.returncode == 0

    def run_again(self, number):
        # Another run of the request, a new load as the workflow would start: a labelled event or the round.
        self.r = self.twin(self.r, self.host)
        self.r.CONFIG["registry"]["maintainers"] = ["mara"]
        self.r.CONFIG["access"] = self.access
        self.r.request(str(number))
        return self.host.bodies(number)

    def test_the_defaults_change_nothing(self):
        number = self.host.issue(f"register {NAME}", f"repository: {ADDRESS}", user="anna")
        self.r.request(str(number))
        self.assertIn(f"published {NAME} 1.0.0", self.host.bodies(number)[-1])
        self.assertEqual(self.host.state(number), "closed")

    @slow
    def test_a_register_waits_for_a_maintainer(self):
        self.access = self.r.CONFIG["access"] = {"register": "approval"}
        number = self.host.issue(f"register {NAME}", f"repository: {ADDRESS}", user="anna")
        self.r.request(str(number))
        bodies = self.host.bodies(number)
        self.assertEqual(bodies[0], self.r.fenced(self.r.APPROVAL_WAITING), "one neutral answer")
        self.assertEqual(bodies[1], f"For @mara: {self.r.APPROVAL_ASK}.", "the maintainers, not fenced")
        self.assertEqual((self.host.label_names(number), self.host.state(number)), (["waiting"], "open"))
        self.assertFalse(self.registered(), "nothing written while it waits")
        self.assertEqual(self.r.ERRORS, [])
        self.assertEqual(self.run_again(number), bodies, "said once, mentioned once")
        # a label put by an account without triage or write is ignored, and taken off
        self.clock.minute = 5
        self.host.add_label(number, "approved", "tom")
        self.assertEqual(self.run_again(number), bodies)
        self.assertEqual(self.host.label_names(number), ["waiting"])
        self.assertFalse(self.registered())
        # a maintainer approves: registered, its tag published (versions open), closed, label off
        self.clock.minute = 10
        self.host.add_label(number, "approved", "mara")
        last = self.run_again(number)[-1]
        self.assertIn(f"registered {NAME}: {ADDRESS}", last)
        self.assertIn(f"published {NAME} 1.0.0", last)
        self.assertEqual((self.host.state(number), self.host.label_names(number)), ("closed", ["approved"]))

    def test_a_register_refused_by_its_checks_does_not_wait(self):
        self.access = self.r.CONFIG["access"] = {"register": "approval"}
        number = self.host.issue(f"register {NAME}", "repository: http://x:3000/anna/none", user="anna")
        self.r.request(str(number))
        self.assertIn("does not exist", self.host.bodies(number)[-1])
        self.assertEqual(self.host.label_names(number), [])

    def test_members_only(self):
        self.access = self.r.CONFIG["access"] = {"register": "members", "allow": ["x/bob"]}
        number = self.host.issue(f"register {NAME}", f"repository: {ADDRESS}", user="anna")
        self.r.request(str(number))
        self.assertIn("only the owners in `allow` of [access] register names in this registry, and x/anna is not one",
                      self.host.bodies(number)[-1])
        self.assertFalse(self.registered())
        self.r.CONFIG["access"] = {"register": "members", "allow": ["x/anna"]}
        other = self.host.issue(f"register {NAME}", f"repository: {ADDRESS}", user="anna")
        self.r.request(str(other))
        self.assertIn(f"registered {NAME}", self.host.bodies(other)[-1])

    @slow
    def test_versions_wait_and_the_approval_covers_what_was_listed(self):
        self.access = self.r.CONFIG["access"] = {"versions": "approval"}
        number = self.host.issue(f"register {NAME}", f"repository: {ADDRESS}", user="anna")
        self.r.request(str(number))
        commit = self.package.head[:12]
        first = self.host.bodies(number)[0]
        self.assertIn(f"registered {NAME}: {ADDRESS}", first)
        self.assertIn(f"waits for approval: {NAME} 1.0.0 (commit {commit})", first)
        self.assertIn(self.r.APPROVAL_WAITING, first)
        self.assertTrue(self.registered())
        self.assertFalse(self.versions(), "registered, nothing published")
        self.assertEqual(self.host.label_names(number), ["waiting"])
        # the label, then a new tag before the run reads it: only 1.0.0 is covered
        self.clock.minute = 10
        self.host.add_label(number, "approved", "mara")
        self.package.tag("v1.1.0", manifest("1.1.0"))
        self.clock.minute = 20
        last = self.run_again(number)[-1]
        self.assertIn(f"published {NAME} 1.0.0", last)
        self.assertIn(f"waits for approval: {NAME} 1.1.0", last)
        self.assertEqual(self.versions(), ["1.0.0"])
        self.assertEqual((self.host.state(number), self.host.label_names(number)), ("open", ["waiting", "approved"]))
        # the round runs it again: 1.1.0 was listed after the label, it still waits
        self.r = self.twin(self.r, self.host)
        self.r.CONFIG["access"] = self.access
        self.r.run_approved()
        self.assertEqual(self.versions(), ["1.0.0"])
        # the label again: the round publishes 1.1.0 and closes the request
        self.host.issues[number]["labels"] = [l for l in self.host.issues[number]["labels"] if l["name"] != "approved"]
        self.clock.minute = 30
        self.host.add_label(number, "approved", "mara")
        self.r = self.twin(self.r, self.host)
        self.r.CONFIG["access"] = self.access
        self.r.run_approved()
        self.assertEqual(self.r.ERRORS, [])
        self.assertEqual(self.versions(), ["1.0.0", "1.1.0"])
        self.assertIn(f"published {NAME} 1.1.0", self.host.bodies(number)[-1])
        self.assertEqual(self.host.state(number), "closed")

    def test_an_owner_in_allow_never_waits(self):
        self.access = self.r.CONFIG["access"] = {"register": "approval", "versions": "approval", "allow": ["x/anna"]}
        number = self.host.issue(f"register {NAME}", f"repository: {ADDRESS}", user="anna")
        self.r.request(str(number))
        self.assertIn(f"published {NAME} 1.0.0", self.host.bodies(number)[-1])

    def test_the_round_never_publishes_a_version_that_waits(self):
        number = self.host.issue(f"register {NAME}", f"repository: {ADDRESS}", user="anna")
        self.r.request(str(number))
        self.package.tag("v1.1.0", manifest("1.1.0"))
        self.r = self.twin(self.r, self.host)
        self.r.CONFIG["access"] = {"versions": "approval"}
        result = self.r.scan()
        self.assertEqual(result["approval"], [f"{NAME} 1.1.0 {self.package.head[:12]}"])
        self.assertEqual(result["failed"] + result["refused"], [])
        self.assertEqual(self.r.versions_state(NAME)[1:], ({}, {}), "nothing written for the tag: no try")


class Approver(BotTest):
    # Who approves: triage or write on the registry repository, read from the host; the timeline says who put the
    # label. GitHub: "labeled" with its actor, role_name; Forgejo and Gitea: the type "label" with its user.
    def world(self, github):
        root = plain_repo()
        r = load(root, forge=GITHUB) if github else load(root)
        host = FakeHost(github=github).install(r)
        registry = host.repos["acme/reg"]
        registry["admin"] = True
        registry["permissions"] = {"tri": "triage", "rea": "read", "wri": "write"}
        return r, host

    def test_on_both_hosts(self):
        for github in (False, True):
            r, host = self.world(github)
            for who, expected in (("wri", True), ("rea", False), ("nobody", False)) + ((("tri", True),) if github else ()):
                with self.subTest(github=github, who=who):
                    number = host.issue("version x/a/b")
                    host.add_label(number, "approved", who)
                    self.assertEqual(r.approval_of(number) is not None, expected)
                    self.assertEqual("approved" in host.label_names(number), expected, "an ignored label is taken off")

    def test_a_permission_that_cannot_be_read_does_not_count_yet(self):
        r, host = self.world(True)
        host.repos["acme/reg"]["admin"] = False  # GitHub answers 403
        number = host.issue("version x/a/b")
        host.add_label(number, "approved", "wri")
        self.assertIsNone(r.approval_of(number))
        self.assertEqual(host.label_names(number), ["approved"], "kept: a later run reads it again")

    def test_forgejo_without_admin_reads_the_teams(self):
        r, host = self.world(False)
        registry = host.repos["acme/reg"]
        registry["admin"] = False
        registry["teams"] = [{"id": 7, "permission": "write", "members": ["teamer"]}]
        for who, expected in (("teamer", True), ("acme", True), ("other", False)):
            with self.subTest(who):
                number = host.issue("version x/a/b")
                host.add_label(number, "approved", who)
                self.assertEqual(r.approval_of(number) is not None, expected)

    def test_the_last_label_decides(self):
        r, host = self.world(False)
        number = host.issue("version x/a/b")
        host.add_label(number, "approved", "wri", at="2026-12-07T10:00:00Z")
        host.issues[number]["labels"] = []
        host.add_label(number, "approved", "rea", at="2026-12-07T10:05:00Z")
        self.assertIsNone(r.approval_of(number))
        self.assertEqual(host.label_names(number), [])

    def test_the_owner_of_a_name(self):
        r, _ = self.world(False)
        self.assertEqual(r.name_owner("x/anna/pkg/sub"), "x/anna")
        self.assertEqual(r.name_owner("acme.example/db"), "acme.example")
