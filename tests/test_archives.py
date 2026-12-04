# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The archives: the next one made ahead, or asked of the maintainers with one issue; a version that waits; repositories
# made by hand; no empty release left behind. A fake host.
import io, zipfile

from support.bot import BotTest, FakeHost


def rel(i, n=1):
    # The release of a package x.dev/p<i> with n zips of 10 bytes.
    return {"tag_name": f"x.dev+p{i}", "assets": [{"name": f"0.{k}.0.zip", "size": 10} for k in range(n)]}


class Archives(BotTest):
    # v0.3.7: the next archive without the permission to create it.
    def setUp(self):
        super().setUp()
        self.r, _ = self.registry()
        self.r.CONFIG["archives"] = {"max_packages": 10, "max_size_mb": 100}
        self.r.CONFIG["registry"]["maintainers"] = ["anna", "bob.x"]
        self.host = FakeHost()
        self.fresh()

    def fresh(self, host=None):
        # A new run on the same host: nothing kept in memory from the last one.
        if host is not None:
            self.host = host
        self.host.install(self.r)
        self.r.REFUSED_CREATE.clear()
        self.r.BOT.clear()
        self.r.ARCHIVE_INFO.clear()
        del self.r.ERRORS[:]

    def archive(self, n, releases=(), **info):
        return self.host.repo(f"acme/acme-archive-{n:03d}", releases=releases, **info)

    def admin_issues(self):
        return [i for i in self.host.issues.values() if self.r.ARCHIVE_MARK in (i["body"] or "")]

    def posts(self, what):
        return [p for m, p in self.host.log if m == "POST" and what in p]

    def writes_to(self, name):
        return [p for m, p in self.host.log if m != "GET" and name in p]

    def test_made_ahead_at_80_percent(self):
        self.archive(1, [rel(i) for i in range(8)])
        self.assertEqual(self.r.current_archive(0), "acme-archive-001")
        self.assertIn("acme-archive-002", self.host.archive_repos(), "created ahead")
        self.assertEqual(self.admin_issues(), [])
        self.host.log.clear()
        self.assertEqual(self.r.current_archive(0), "acme-archive-001")
        self.assertEqual(self.posts("/orgs/"), [], "a spare exists: nothing created again")

    def test_403_at_80_percent_one_issue_updated(self):
        self.host.can_create = False
        self.archive(1, [rel(i) for i in range(8)])
        self.assertEqual(self.r.current_archive(0), "acme-archive-001", "the open archive still takes the package")
        issues = self.admin_issues()
        self.assertEqual([i["title"] for i in issues], ["needs acme-archive-002"])
        body = issues[0]["body"]
        for word in ("@anna", "@bob.x", "403", "80%", "initialized with a README"):
            self.assertIn(word, body)
        self.assertEqual(self.host.label_names(issues[0]["number"]), ["archive needed"])
        self.assertEqual(self.r.ERRORS, [])
        self.fresh()
        self.r.check_archives()
        self.assertEqual(len(self.admin_issues()), 1)
        self.assertEqual(self.host.bodies(issues[0]["number"]), [], "same state: no new issue, no comment")
        self.host.add_release("acme/acme-archive-001", "x.dev+p8", [{"name": "0.0.0.zip", "size": 10}])
        self.fresh()
        self.r.check_archives()
        notes = self.host.bodies(issues[0]["number"])
        self.assertEqual(len(self.admin_issues()), 1)
        self.assertEqual(len(notes), 1)
        self.assertIn("@anna", notes[0], "the state changed: body updated, one comment with mentions")

    def full_then_wait(self):
        self.host.can_create = False
        self.archive(1, [rel(i) for i in range(10)])
        files = {"maola.toml": b'[package]\nname = "x.dev/new"\nversion = "1.0.0"\n'}
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for p, d in files.items():
                z.writestr("new-1.0.0/" + p, d)
        data = buf.getvalue()
        self.r.read_tag = lambda co, p, d, n, tag, v: ("c" * 40, "2026-12-04", data, self.r.content_hash(files), files)
        self.r.check = lambda *a: None
        self.r.write_package("x.dev/new", {"name": "x.dev/new", "repository": "http://x:3000/a/new", "repository_id": 1})
        res = self.r.new_result()
        self.r.publish("x.dev/new", {"name": "x.dev/new"}, "", "v1.0.0", "1.0.0", "c" * 40, res)
        return res

    def test_full_and_missing_the_version_waits(self):
        res = self.full_then_wait()
        self.assertEqual(res["waiting"], ["x.dev/new 1.0.0"])
        self.assertEqual((res["failed"], res["refused"]), ([], []))
        self.assertEqual(self.r.versions_state("x.dev/new"), ({}, {}, {}), "nothing written for the tag: no try")
        self.assertEqual(self.r.ERRORS, [])
        issues = self.admin_issues()
        self.assertEqual([i["title"] for i in issues], ["needs acme-archive-002"])
        self.assertIn("wait", issues[0]["body"], "the issue says versions wait")
        req = self.host.issue("version x.dev/new")
        self.r.answer(req, "x.dev/new", res)
        self.r.answer(req, "x.dev/new", res)
        self.assertEqual(self.host.bodies(req), [self.r.fenced(self.r.WAITING)], "one neutral answer")
        for word in ("archive", "maintainer", "permission"):
            self.assertNotIn(word, self.host.bodies(req)[0].lower())
        self.assertEqual((self.host.label_names(req), self.host.state(req)), (["waiting"], "open"))
        # the repository appears by hand: the round closes the issue, publishes, closes the request
        self.archive(2)
        self.fresh()
        self.r.check_archives()
        self.assertEqual([i for i in self.admin_issues() if i["state"] == "open"], [])
        res = self.r.new_result()
        self.r.publish("x.dev/new", {"name": "x.dev/new"}, "", "v1.0.0", "1.0.0", "c" * 40, res)
        self.assertEqual(res["published"], ["x.dev/new 1.0.0"])
        self.assertEqual(self.host.assets("acme-archive-002"), {"x.dev+new": ["1.0.0.zip"]})
        self.r.close_published(res["published"])
        self.assertEqual((self.host.state(req), self.host.label_names(req)), ("closed", []))

    def test_a_foreign_repository_under_the_next_name(self):
        self.host.can_create = False
        self.archive(1, [rel(i) for i in range(10)])
        self.archive(2, files=("README.md", "src", "main.go"))
        with self.assertRaises(self.r.ArchiveWait):
            self.r.current_archive(10)
        issue = self.admin_issues()[0]
        self.assertEqual(issue["title"], "needs acme-archive-003")
        self.assertIn("acme-archive-002", issue["body"])
        self.assertIn("main.go", issue["body"])
        self.assertEqual(self.writes_to("acme-archive-002"), [])
        self.host.can_create = True
        self.fresh()
        self.assertEqual(self.r.current_archive(10), "acme-archive-003", "002 skipped")
        self.assertEqual(self.writes_to("acme-archive-002"), [])

    def test_foreign_releases_and_an_empty_repository(self):
        self.host.can_create = False
        self.archive(1, [rel(i) for i in range(10)])
        self.archive(2, [{"tag_name": "v2.0", "assets": [{"name": "app.exe", "size": 1}]}])
        self.archive(3, empty=True)
        with self.assertRaises(self.r.ArchiveWait):
            self.r.current_archive(10)
        issue = self.admin_issues()[0]
        self.assertEqual(issue["title"], "needs acme-archive-004")
        self.assertIn("not of Zerla", issue["body"])
        self.assertIn("no commit", issue["body"])

    def test_made_by_hand_with_zerla_releases_only(self):
        self.host.can_create = False
        self.archive(1, [rel(i) for i in range(10)])
        self.archive(2, [rel(50)])
        self.assertEqual(self.r.current_archive(10), "acme-archive-002")
        self.assertEqual(self.admin_issues(), [])

    def test_bad_maintainers(self):
        self.r.CONFIG["registry"]["maintainers"] = ["anna", "@bob", "a b"]
        self.assertEqual(self.r.maintainers(), ["anna"])
        self.assertIn("@bob", self.r.ERRORS[-1])

    def test_the_round_on_a_fresh_registry_makes_nothing(self):
        self.r.check_archives()
        self.assertEqual(self.host.archive_repos(), [])
        self.assertEqual(self.host.issues, {})

    def test_another_error_on_create_stays_an_error(self):
        self.archive(1, [rel(i) for i in range(10)])
        self.host.fail("POST", r"^/orgs/acme/repos$", 500)
        with self.assertRaises(self.r.HostError):
            self.r.current_archive(10)
        self.assertEqual(self.admin_issues(), [])

    def test_the_updated_note_said_once(self):
        # v0.3.8: two runs update the issue for the maintainers together: the note is said once.
        self.r.CONFIG["registry"]["maintainers"] = ["anna"]
        n = self.host.issue("needs acme-archive-002", "old", user="bot", number=200)
        stale = dict(self.host._item(self.host.issues[n]))
        self.r.archive_issue = lambda: dict(stale)  # both runs read the issue before either updated it
        need = {"name": "acme-archive-002", "why": "full", "refused": "POST: 403 forbidden"}
        self.r.tell_maintainers(need, {}, close=False)
        self.r.tell_maintainers(need, {}, close=False)
        self.assertEqual(self.host.bodies(n), ["updated: needs acme-archive-002\n\nFor @anna."], "not fenced, mention kept")
        self.assertEqual(self.r.ERRORS, [])
        self.r.tell_maintainers(None, {"acme-archive-003": "foreign"}, close=False)
        stale = dict(self.host._item(self.host.issues[n]))
        self.r.archive_issue = lambda: dict(stale)
        self.r.tell_maintainers(need, {}, close=False)
        notes = self.host.bodies(n)
        self.assertEqual(len(notes), 3)
        self.assertEqual(notes[2], notes[0], "the same note after another: said again")

    def test_made_ahead_at_80_percent_of_the_size(self):
        big = {"tag_name": "x.dev+big", "assets": [{"name": "1.0.0.zip", "size": 81 * 1024 * 1024}]}
        self.archive(1, [big])
        self.assertEqual(self.r.current_archive(0), "acme-archive-001")
        self.assertIn("acme-archive-002", self.host.archive_repos(), "81 of 100 MB: created ahead")

    def test_ahead_counts_only_releases_with_a_zip(self):
        empty = [{"tag_name": f"x.dev+e{i}"} for i in range(3)]
        self.archive(1, [rel(i) for i in range(7)] + empty)
        self.assertEqual(self.r.current_archive(0), "acme-archive-001")
        self.assertEqual(self.host.archive_repos(), ["acme-archive-001"], "7 packages of 10: nothing made ahead")

    def test_401_when_full_the_version_waits(self):
        self.archive(1, [rel(i) for i in range(10)])
        self.host.fail("POST", r"^/orgs/acme/repos$", 401)
        with self.assertRaises(self.r.ArchiveWait):
            self.r.current_archive(10)
        issue = self.admin_issues()[0]
        self.assertEqual(issue["title"], "needs acme-archive-002")
        self.assertIn("401", issue["body"])
        self.assertEqual(self.r.ERRORS, [])
        self.host.log.clear()
        with self.assertRaises(self.r.ArchiveWait):
            self.r.current_archive(10)
        self.assertEqual(self.posts("/orgs/"), [], "refused once: not asked again in the same run")

    def test_closed_in_archives_toml_and_no_permission(self):
        self.host.can_create = False
        self.archive(1, [rel(0)])
        with open(self.r.ROOT + "/archives.toml", "w", newline="\n") as f:
            f.write('closed = ["acme-archive-001"]\n')
        with self.assertRaises(self.r.ArchiveWait):
            self.r.current_archive(10)
        self.assertIn("closed in archives.toml", self.admin_issues()[0]["body"])

    def test_made_by_hand_with_a_readme_only(self):
        self.host.can_create = False
        self.archive(1, [rel(i) for i in range(10)])
        self.archive(2, files=("README.md", "LICENSE", ".gitignore"))
        self.assertEqual(self.r.current_archive(10), "acme-archive-002", "the files the host writes: usable")
        self.assertEqual(self.admin_issues(), [])

    def test_made_by_hand_on_another_branch(self):
        self.host.can_create = False
        self.archive(1, [rel(i) for i in range(10)])
        self.archive(2, default_branch="master")
        with self.assertRaises(self.r.ArchiveWait):
            self.r.current_archive(10)
        issue = self.admin_issues()[0]
        self.assertEqual(issue["title"], "needs acme-archive-003")
        self.assertIn("its default branch is master", issue["body"])

    def test_the_issue_closes_once_the_archive_exists(self):
        self.host.can_create = False
        self.archive(1, [rel(i) for i in range(10)])
        with self.assertRaises(self.r.ArchiveWait):
            self.r.current_archive(10)
        number = self.admin_issues()[0]["number"]
        self.archive(2, files=("README.md",))
        self.fresh()
        self.r.check_archives()
        self.assertEqual(self.host.state(number), "closed")
        self.assertEqual(self.host.bodies(number), [self.r.fenced("the archives are in order now: closed by the bot")])


class EmptyReleases(BotTest):
    # v0.3.9: no empty release is left behind; an empty release does not count toward max_packages.
    TAG = "x+a+b"
    PKG = {"_data": b"zip", "_hash": "h"}

    def setUp(self):
        super().setUp()
        self.r, _ = self.registry()
        self.host = FakeHost().install(self.r)
        self.host.repo("acme/acme-archive-001", files=())
        self.host.add_release("acme/acme-archive-001", "x+o+other", ["1.0.0.zip"])

    def tags(self, n=1):
        return [r["tag_name"] for r in self.host.repos[f"acme/acme-archive-{n:03d}"]["releases"]]

    def upload(self):
        return self.r.upload("x/a/b", "0.1.0", dict(self.PKG))

    def test_the_release_this_run_made_goes(self):
        self.host.fail("POST", r"/assets", "timeout")
        with self.assertRaises(TimeoutError):
            self.upload()
        self.assertNotIn(self.TAG, self.tags())

    def test_a_release_with_a_zip_uploaded_meanwhile_stays(self):
        def zip_meanwhile(method, path, body):
            release = next(r for r in self.host.repos["acme/acme-archive-001"]["releases"] if r["tag_name"] == self.TAG)
            self.host._asset(self.host.repos["acme/acme-archive-001"], release, "0.1.0.zip", b"zip")
        self.host.on("POST", r"/assets", zip_meanwhile)
        self.host.fail("POST", r"/assets", "timeout")
        with self.assertRaises(TimeoutError):
            self.upload()
        self.assertIn(self.TAG, self.tags())

    def test_a_release_of_another_run_is_taken_and_never_deleted(self):
        theirs = self.host.add_release("acme/acme-archive-001", self.TAG)
        self.host.fail("POST", r"/assets", "timeout")
        with self.assertRaises(TimeoutError):
            self.upload()
        self.assertIn(self.TAG, self.tags())
        self.assertEqual(next(r for r in self.host.repos["acme/acme-archive-001"]["releases"]
                              if r["tag_name"] == self.TAG)["id"], theirs["id"])
        self.assertEqual([p for m, p in self.host.log if m == "POST" and p.endswith("/releases")], [],
                         "taken: no second release made")

    def test_an_empty_release_in_another_archive_goes(self):
        self.r.CONFIG["archives"] = {"max_packages": 1}
        self.host.repo("acme/acme-archive-002", files=())
        self.host.add_release("acme/acme-archive-001", self.TAG)  # the empty release of da_b6
        archive, _, _ = self.upload()
        self.assertEqual(archive, "acme-archive-002")
        self.assertNotIn(self.TAG, self.tags(1))
        self.assertEqual(self.host.assets("acme-archive-002"), {self.TAG: ["0.1.0.zip"]})

    def test_an_empty_release_counts_no_package(self):
        self.r.CONFIG["archives"] = {"max_packages": 2}
        self.host.add_release("acme/acme-archive-001", "x+o+empty")
        found = self.host.repos["acme/acme-archive-001"]["releases"]
        self.assertEqual(self.r.packages_in(found), 1)
        self.assertEqual(self.r.current_archive(3), "acme-archive-001")

    def test_an_empty_release_in_the_chosen_archive_is_taken(self):
        empty = self.host.add_release("acme/acme-archive-001", self.TAG)
        archive, _, _ = self.upload()
        self.assertEqual(archive, "acme-archive-001")
        self.assertEqual(self.host.assets("acme-archive-001")[self.TAG], ["0.1.0.zip"])
        self.assertEqual([r["id"] for r in self.host.repos["acme/acme-archive-001"]["releases"]
                          if r["tag_name"] == self.TAG], [empty["id"]], "the same release, no second one")
        self.assertEqual([p for m, p in self.host.log if m == "POST" and p.endswith("/releases")], [])

    def test_a_delete_refused_leaves_the_empty_release_and_goes_on(self):
        self.r.CONFIG["archives"] = {"max_packages": 1}
        self.host.repo("acme/acme-archive-002", files=())
        self.host.add_release("acme/acme-archive-001", self.TAG)
        self.host.fail("DELETE", r"/releases/\d+$", 403)
        archive, _, _ = self.upload()
        self.assertEqual(archive, "acme-archive-002")
        self.assertIn(self.TAG, self.tags(1), "the delete was refused: it stays, the next upload tries again")
        self.assertEqual(self.r.ERRORS, [])
        self.assertEqual(self.host.assets("acme-archive-002"), {self.TAG: ["0.1.0.zip"]})

    # v0.3.12: an archived archive answers 500 to a new release; the bot read it again for 60 seconds, then failed.

    def test_an_archived_archive_takes_nothing_more(self):
        self.host.repos["acme/acme-archive-001"]["archived"] = True
        self.host.repo("acme/acme-archive-002", files=())
        archive, _, _ = self.upload()
        self.assertEqual(archive, "acme-archive-002")
        self.assertEqual(self.host.assets("acme-archive-002"), {self.TAG: ["0.1.0.zip"]})
        self.assertEqual(self.r.time.slept, [])

    def test_the_archive_of_a_package_archived_it_goes_on_in_the_next(self):
        self.host.add_release("acme/acme-archive-001", self.TAG, ["0.0.1.zip"])
        self.host.repos["acme/acme-archive-001"]["archived"] = True
        self.host.repo("acme/acme-archive-002", files=())
        archive, _, _ = self.r.upload("x/a/b", "0.1.0", {**self.PKG, "archive": "acme-archive-001"})
        self.assertEqual(archive, "acme-archive-002")

    def test_archived_while_the_run_goes_no_long_wait(self):
        # The list said not archived; the 500 of the release is read: archived, so the next archive, at once.
        self.host.repo("acme/acme-archive-002", files=())
        self.r.CONFIG["archives"] = {"max_packages": 5}
        self.host.on("POST", r"archive-001/releases$",
                     lambda m, p, b: self.host.repos["acme/acme-archive-001"].update(archived=True))
        archive, _, _ = self.upload()
        self.assertEqual(archive, "acme-archive-002")
        self.assertEqual(self.r.time.slept, [], "no reading again for 60 seconds")

    def test_archived_and_no_next_the_version_waits(self):
        self.host.repos["acme/acme-archive-001"]["archived"] = True
        self.host.can_create = False
        with self.assertRaises(self.r.ArchiveWait):
            self.upload()
        self.assertEqual([i["title"] for i in self.host.issues.values()], ["needs acme-archive-002"])
        self.assertIn("archived", next(iter(self.host.issues.values()))["body"])

    def test_max_packages_counts_only_releases_with_a_zip(self):
        self.r.CONFIG["archives"] = {"max_packages": 2}
        self.host.add_release("acme/acme-archive-001", "x+o+full", ["1.0.0.zip"])
        self.host.repo("acme/acme-archive-002", files=())
        self.assertEqual(self.r.current_archive(3), "acme-archive-002", "two packages with a zip: full")
