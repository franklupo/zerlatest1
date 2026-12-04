# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The answers on the issues: said once, read from main, only the comments of the bot count, a request waits with a
# label, twins of two runs deleted. A fake host; real git where main is read.
from support.bot import BotTest, FakeHost, ago, at, load, package

N1, N2, N3, N4 = "x/acme/one", "x/acme/two", "x/acme/three", "x/acme/four"


class Said(BotTest):
    def setUp(self):
        super().setUp()
        self.r, self.root = self.registry()
        self.host = FakeHost().install(self.r)

    def test_closed_meanwhile_nothing_said(self):
        n = self.host.issue("version x/a/b", state="closed")
        self.assertIs(self.r.comment(n, "published x/a/b 1.0.0", close=True), False)
        self.assertEqual(self.host.bodies(n), [])

    def test_the_same_text_is_not_said_again(self):
        n = self.host.issue("version x/a/b", comments=[("bot", self.r.fenced("published x/a/b 1.0.0"))])
        self.r.comment(n, "published x/a/b 1.0.0", close=True)
        self.assertEqual(len(self.host.bodies(n)), 1)
        self.assertEqual(self.host.state(n), "closed")

    def test_close_published_takes_only_what_it_should(self):
        h, f = self.host, self.r.fenced
        h.issue("register x/a/b", "luigi", number=10, comments=[("bot", f("error: x/a/b is a name of the account a, "
                                                                          "the repository is of luigi"))])
        h.issue("version x/a/b", user="anna", number=11, comments=[("bot", f("refused x/a/b 1.0.0: bad"))])
        h.issue("version x/a/b", user="anna", number=12, comments=[("bot", f("refused x/a/b 1.0.0: bad"))])
        h.issue("register x/a/b", user="a", number=13,
                comments=[("bot", f("registered x/a/b: http://x:3000/a/r\nrefused x/a/b 1.0.0: bad"))])
        h.issue("version x/a/b", user="a", number=14)  # the request of this run
        h.issue("version x/a/other", user="a", number=15)
        h.fail("PATCH", r"/issues/11$", 500)
        self.r.close_published(["x/a/b 1.1.0"], skip=14)
        self.assertEqual(h.state(10), "open")
        self.assertEqual(len(h.bodies(10)), 1, "a refused register of another account: untouched")
        self.assertEqual(h.state(12), "closed")
        self.assertEqual(h.state(13), "closed", "version and accepted register: closed")
        self.assertEqual(h.state(11), "open", "500 on one issue: the others go on")
        self.assertEqual((h.state(14), h.state(15)), ("open", "open"), "skip and other names untouched")

    def test_quoted_text_never_carries_a_hidden_character(self):
        # A name in the title with a zero width space was echoed in "not a name of the registry" (v0.3.12).
        n = self.host.issue("version x.dev/a​/b‮")
        self.r.request(str(n))
        body = self.host.bodies(n)[0]
        self.assertIn("`x.dev/a?/b?` is not a name of the registry", body)
        self.assertFalse(any(c in body for c in "​‮"))
        m = self.host.issue("register x.dev/a/b", "repository: http://x:3000/a/r⁦\ndirectory: p\u0007k")
        self.r.comment(m, "error: `http://x:3000/a/r⁦` and `p\u0007k`\nsecond\tline", close=False)
        self.assertEqual(self.host.bodies(m), [self.r.fenced("error: `http://x:3000/a/r?` and `p?k`\nsecond?line")])

    def test_the_answer_of_a_register(self):
        n = self.host.issue("register x/a/b")
        self.r.answer(n, "x/a/b", self.r.new_result(), {"repository": "http://x:3000/a/r", "directory": "pk"})
        self.assertEqual(self.host.bodies(n),
                         [self.r.fenced("registered x/a/b: http://x:3000/a/r pk\nno new tag pk/v<version> to read yet")])
        m = self.host.issue("register x/a/c")
        res = self.r.new_result()
        res["published"] = ["x/a/c 1.0.0"]
        self.r.answer(m, "x/a/c", res, {"repository": "http://x:3000/a/c", "directory": ""})
        self.assertEqual(self.host.bodies(m), [self.r.fenced("registered x/a/c: http://x:3000/a/c\npublished x/a/c 1.0.0")])
        self.assertEqual(self.host.state(m), "closed")

    def test_waiting_has_no_line_no_new_tag(self):
        n = self.host.issue("register x/a/b")
        res = self.r.new_result()
        res["waiting"].append("x/a/b 1.0.0")
        self.r.answer(n, "x/a/b", res, {"repository": "http://x:3000/a/b", "directory": "pk"})
        self.assertEqual(self.host.bodies(n), [self.r.fenced("registered x/a/b: http://x:3000/a/b pk\n" + self.r.WAITING)])
        m = self.host.issue("register x/a/b")
        self.r.answer(m, "x/a/b", self.r.new_result(), {"repository": "http://x:3000/a/b", "directory": ""})
        self.assertIn("no new tag v<version> to read yet", self.host.bodies(m)[0], "without waiting the line stays")

    def test_the_folder_is_gone(self):
        def api(method, path, body=None, **k):
            if path.startswith("/repositories/"):
                return {"full_name": "anna/pkgs", "default_branch": "main"}
            if "/contents/core" in path:
                return [{"name": "maola.toml"}]
            return None
        self.r.api = api
        self.assertEqual(self.r.folder_gone({"repository_id": 4}, "fmt"),
                         "the folder fmt is not in http://x:3000/anna/pkgs on its branch main any more: tags of another "
                         "folder are not read; ask the maintainers to move the package")
        self.assertIsNone(self.r.folder_gone({"repository_id": 4}, "core"))
        self.assertIsNone(self.r.folder_gone({"repository_id": 4}, ""))
        self.r.same_repository = lambda n, p: None
        self.r.remote_tags = lambda p: {}
        self.r.write_package("x/anna/afmt", package("x/anna/afmt", "http://x:3000/anna/pkgs", rid=4, directory="fmt",
                                                    owner="anna"))
        res = self.r.scan("x/anna/afmt")
        self.assertTrue(res["notes"] and "the folder fmt is not in" in res["notes"][0], "a request: a note")
        res = self.r.new_result()
        self.r.scan_package("x/anna/afmt", False, res)
        self.assertEqual(res["notes"], [], "the round: no note")

    def test_a_refusal_ends_the_job_well(self):
        n = self.host.issue("register nope", number=5)
        self.r.request("5")
        self.assertIn("error:", self.host.bodies(n)[0])
        self.assertEqual(self.r.ERRORS, [])

    def test_only_the_comments_of_the_bot_count(self):
        h, fake = self.host, self.r.fenced("published x/a/b 1.0.0")
        one = h.issue("version x/a/b", comments=[("mallory", fake), ("mallory", "published x/a/b 1.0.0")])
        two = h.issue("register x/a/b", comments=[("mallory", "error: fake"),
                                                  ("bot", self.r.fenced("registered x/a/b: http://x:3000/a/b\n"
                                                                        "refused x/a/b 0.9.0: bad"))])
        self.r.close_published(["x/a/b 1.0.0"])
        self.assertEqual(h.bodies(one), [fake], "a fake line by another user stops nothing")
        self.assertEqual(h.bodies(two)[-1], fake)
        self.assertEqual((h.state(one), h.state(two)), ("closed", "closed"))
        three = h.issue("version x/a/c", comments=[("mallory", self.r.fenced("x/a/c: nothing new"))])
        self.r.comment(three, "x/a/c: nothing new", close=True)
        self.assertEqual(h.bodies(three), [self.r.fenced("x/a/c: nothing new")])
        self.r.comment(three, "x/a/c: nothing new", close=False)
        self.assertEqual(len(h.bodies(three)), 1, "the text of the bot: never twice")


class ReadFromTheApi(BotTest):
    # The title, body and author of the issue come from the API, a NUL dropped (v0.3.8).
    def test_title_body_and_user_from_the_api(self):
        r, _ = self.registry()
        host = FakeHost().install(r)
        n = host.issue("register x.dev/\x00a", "repository: http://x:3000/mario/a\x00\r\ndirectory: d\x00ir\n",
                       user="mario", number=7)
        seen = {}

        def register(name, official, fields, user, *a, **k):
            seen.update(name=name, fields=fields, user=user)
            raise r.Refused("stop here")
        r.register = register
        r.request("7")
        self.assertEqual(seen, {"name": "x.dev/a", "fields": {"repository": "http://x:3000/mario/a", "directory": "dir"},
                                "user": "mario"})
        self.assertEqual(host.bodies(n), [r.fenced("error: stop here")])
        host.issues[n].update(title="version x.dev/b", body="")
        r.registered = lambda: []
        r.request("7")
        self.assertIn("x.dev/b is not registered", host.bodies(n)[-1], "the current title")


class OpenRequests(BotTest):
    # At most 5 older open requests of a user; a reopened request is said again (v0.3.8).
    def test_a_burst_closes_the_newest(self):
        r, _ = self.registry()
        host = FakeHost().install(r)
        r.registered = lambda: []
        for n in [10, 11, 12] + list(range(20, 32)):
            host.issue(f"version x.dev/p{n}", user="luigi", number=n)
        for n in reversed(range(20, 32)):  # the runs in any order
            r.request(str(n))
        too_many = sorted(n for n in host.issues if any("too many open requests" in b for b in host.bodies(n)))
        self.assertEqual(too_many, list(range(22, 32)), "the newest closed, 20 and 21 kept")
        t = host.bodies(25)[0]
        self.assertIn("luigi has 8 open requests older than this one, the most is 5", t)
        self.assertIn("reopen this one", t)
        # some of the older ones closed meanwhile: still only the older count
        for n, i in host.issues.items():
            i["state"] = "open" if n in (10, 11, 12, 20, 21, 25) else "closed"
            i["comments"] = []
        r.request("25")
        self.assertIn("too many", host.bodies(25)[-1], "5 older open: closed")
        host.issues[12]["state"] = "closed"
        host.issues[25]["state"] = "open"
        r.request("25")
        self.assertNotIn("too many", host.bodies(25)[-1], "4 older open: it runs")

    def test_a_reopened_request_says_its_answer_again(self):
        r, _ = self.registry()
        host = FakeHost().install(r)
        n = host.issue("version x.dev/a", number=5)
        host.comment(n, r.fenced("x.dev/a: nothing new"), created_at="2026-12-04T09:00:00Z")
        host.issues[n]["timeline"] += [{"type": "close", "created_at": "2026-12-04T09:00:01Z"},
                                       {"type": "reopen", "created_at": "2026-12-04T09:05:00Z"}]
        r.comment(n, "x.dev/a: nothing new", close=True)
        self.assertEqual(len(host.bodies(n)), 1, "not reopened: the same text is not said twice")
        host.issues[n]["state"] = "open"
        r.REOPENED["5"] = r.reopened_at(5)
        r.comment(n, "x.dev/a: nothing new", close=True)
        self.assertEqual(len(host.bodies(n)), 2, "reopened: the answer is said again")
        host.issues[n]["state"] = "open"
        r.comment(n, "x.dev/a: nothing new", close=True)
        self.assertEqual(len(host.bodies(n)), 2, "after the reopen, still never twice")
        host.fail("GET", r"/timeline", 404)
        self.assertEqual(r.reopened_at(5), r.STARTED, "no timeline: the start of the run")


class Waiting(BotTest):
    # The word in any case; a request that waits for an unreadable repository, labelled, closed by the round (v0.3.8).
    def test_request_words_and_waiting(self):
        r, _ = self.registry()
        host = FakeHost().install(r)
        r.refresh_pages = lambda n: None
        r.registered = lambda: []
        host.issue("VERSION x/a/b", number=1)
        r.request("1")
        self.assertEqual(host.bodies(1), [r.fenced("error: x/a/b is not registered: open `register x/a/b` first")])
        host.issue("Version x/a/b extra", number=2)
        r.request("2")
        self.assertEqual(host.bodies(2), [r.fenced("error: the title is `register <name>` or `version <name>`")])
        host.issue("versions x/a/b", number=3)
        r.request("3")
        self.assertEqual(host.bodies(3), [], "another word: for the maintainers")
        self.assertEqual([i["number"] for i in r.open_requests()], [1], "open_requests takes VERSION too")
        # the repository cannot be read: an answer with why, the label, open
        res = r.new_result()
        res["unreadable"].append("x/a/b: http://x:3000/a/b does not exist: its tags wait for it")
        host.issue("version x/a/b", number=4)
        r.answer(4, "x/a/b", res)
        self.assertEqual(host.bodies(4), [r.fenced("x/a/b: http://x:3000/a/b does not exist: its tags wait for it\n"
                                                   + r.REPOSITORY_WAITING)])
        self.assertEqual((host.state(4), host.label_names(4)), ("open", ["waiting"]))
        r.answer(4, "x/a/b", res)
        self.assertEqual(len(host.bodies(4)), 1, "said once")
        # the round refuses a version: the waiting request closes with the refusal, a plain open one does not
        host.issue("version x/a/b", number=5, comments=[("bot", r.fenced("refused x/a/b 0.9.0: old"))])
        r.close_published([], refused=["x/a/b 1.0.0: bad"])
        self.assertEqual(host.state(4), "closed")
        self.assertEqual(host.bodies(4)[-1], r.fenced("refused x/a/b 1.0.0: bad"))
        self.assertEqual(host.label_names(4), [])
        self.assertEqual((host.state(5), len(host.bodies(5))), ("open", 1), "without the label: its own refusals stand")
        # published by the round: closes the waiting one too
        host.issue("version x/a/b", number=6, labels=["waiting"])
        r.close_published(["x/a/b 1.0.1"])
        self.assertEqual((host.state(6), host.bodies(6)), ("closed", [r.fenced("published x/a/b 1.0.1")]))

    def test_scan_says_unreadable_not_refused(self):
        r, _ = self.registry()
        FakeHost().install(r)
        r.write_package("x/a/b", package("x/a/b", "http://x:3000/a/b", rid=7, owner="a"))
        res = r.scan("x/a/b")
        self.assertTrue(res["unreadable"] and "does not exist any more" in res["unreadable"][0], res)
        self.assertEqual(res["refused"], [])


class Twins(BotTest):
    # Two runs post the same answer in the same second: the newer is deleted (v0.3.9).
    def setUp(self):
        super().setUp()
        self.r, _ = self.registry()
        self.host = FakeHost().install(self.r)

    def other_run_posts_first(self, n, body):
        def hook(method, path, _):
            if not self.host.bodies(n):
                self.host.comment(n, body)
        self.host.on("POST", rf"/issues/{n}/comments$", hook)

    def deleted(self):
        return [p for m, p in self.host.log if m == "DELETE" and "/issues/comments/" in p]

    def test_the_newer_is_deleted(self):
        n = self.host.issue("version x/a/b")
        body = self.r.fenced("published x/a/b 0.1.0")
        self.other_run_posts_first(n, body)
        self.r.comment(n, "published x/a/b 0.1.0", close=True)
        self.assertEqual(self.host.bodies(n), [body])
        self.assertEqual(len(self.deleted()), 1)
        self.assertEqual(self.host.state(n), "closed")
        self.assertLess(self.host.issues[n]["comments"][0]["id"], int(self.deleted()[0].rsplit("/", 1)[1]),
                        "the lower id stays")

    def test_alone_kept(self):
        n = self.host.issue("version x/a/b")
        self.r.comment(n, "published x/a/b 0.1.0", close=False)
        self.assertEqual(len(self.host.bodies(n)), 1)
        self.assertEqual(self.deleted(), [])

    def test_the_same_text_of_another_user_does_not_count(self):
        body = self.r.fenced("published x/a/b 0.1.0")
        n = self.host.issue("version x/a/b", comments=[("eve", body)])
        self.r.comment(n, "published x/a/b 0.1.0", close=False)
        self.assertEqual(self.host.bodies(n), [body])

    def test_last_the_twin_right_before_is_the_one_kept(self):
        n = self.host.issue("needs x", comments=[("bot", "updated: needs x"), ("bot", "other")])
        calls = []

        def hook(method, path, _):
            calls.append(1)
            if len(calls) == 1:
                self.host.comment(n, "updated: needs x")  # the other run, first
        self.host.on("POST", rf"/issues/{n}/comments$", hook)
        self.r.comment(n, "updated: needs x", close=False, fence=False, last=True)
        self.assertEqual(self.host.bodies(n), ["updated: needs x", "other", "updated: needs x"])
        self.assertEqual(len(self.deleted()), 1)

    def test_a_delete_refused_the_run_goes_on(self):
        n = self.host.issue("version x/a/b")
        self.other_run_posts_first(n, self.r.fenced("published x/a/b 0.1.0"))
        self.host.fail("DELETE", r"/issues/comments/", 403)
        self.r.comment(n, "published x/a/b 0.1.0", close=True)
        self.assertEqual(self.host.state(n), "closed")
        self.assertEqual(self.r.ERRORS, [])


class FromMain(BotTest):
    # The answers come from the state of main, not from what one run saw (v0.3.9). Real git.
    @staticmethod
    def build(A):
        P = {"repository_id": 1, "directory": "pk", "owner": "acme"}
        for n in (N1, N4):
            A.write_package(n, {"name": n, "repository": f"http://x:3000/acme/{n[7:]}", **P})
        V = {"tag": "pk/v0.1.0", "commit": "c1"}
        A.write_versions(N1, {"0.1.0": V})
        at(7200, lambda: A.commit_main("Register one, 0.1.0 published long ago"))
        A.write_package(N2, {"name": N2, "repository": "http://x:3000/acme/two", **P})
        at(3600, lambda: A.commit_main(f"Register {N2} (#21)"))
        # 0.2.0 of one, 0.1.0 of two, a refusal of four: now, after the issues were opened
        A.write_versions(N1, {"0.1.0": V, "0.2.0": {"tag": "pk/v0.2.0", "commit": "c2"}})
        A.write_versions(N2, {"0.1.0": V})
        A.write_versions(N4, {}, refused={"pk/v0.3.0": {"commit": "c3", "reason": "bad manifest"}})
        A.commit_main("Versions: one 0.2.0, two 0.1.0, four refused 0.3.0")
        # three: its register commit is recent, its run may still be answering
        A.write_package(N3, {"name": N3, "repository": "http://x:3000/acme/three", **P})
        A.commit_main(f"Register {N3} (#22)")

    def setUp(self):
        super().setUp()
        self.origin, clone = self.prepared(self.build)
        self.A = load(clone)
        self.V = {"tag": "pk/v0.1.0", "commit": "c1"}
        # B clones after all of it: its own scan finds nothing new (#377-#381, #399)
        self.host = FakeHost()
        self.B = self.twin(self.A, self.host)
        self.B.refresh_pages = lambda n: None
        self.B.scan = lambda name: self.B.new_result()
        self.B.remote_tags = lambda p: {}  # no tag beyond what main holds: the repair reads them (v0.3.12)

    def test_a_request_is_told_what_main_owes_it(self):
        h, B, f = self.host, self.B, self.B.fenced
        h.issue(f"version {N1}", created_at=ago(120), number=9)
        B.request("9")
        self.assertEqual((h.bodies(9), h.state(9)), ([f(f"published {N1} 0.2.0")], "closed"))
        h.issue(f"version {N1}", created_at=ago(120), number=10, comments=[("bot", f(f"published {N1} 0.2.0"))])
        B.request("10")
        self.assertEqual(h.bodies(10)[-1], f(f"{N1}: nothing new"), "announced already: not again")
        h.issue(f"version {N1}", created_at=ago(120), number=11, comments=[("eve", f(f"published {N1} 0.2.0"))])
        B.request("11")
        self.assertEqual(h.bodies(11), [f(f"published {N1} 0.2.0")], "a line of another user is no announcement")
        h.issue(f"version {N1}", created_at=ago(-60), number=12)
        B.request("12")
        self.assertEqual(h.bodies(12), [f(f"{N1}: nothing new")], "opened after: nothing is owed")

    def test_the_round_reconciles_every_request(self):
        h, B, f = self.host, self.B, self.B.fenced
        h.issue(f"version {N1}", created_at=ago(120), number=20)
        h.issue(f"register {N2}", created_at=ago(3700), number=21)  # its run was cancelled after the commit (#348)
        h.issue(f"register {N3}", created_at=ago(60), number=22)  # its commit is recent: its run answers
        h.issue(f"version {N1}", created_at=ago(120), number=23, state="closed", labels=["waiting"])  # (#369)
        h.issue(f"version {N4}", created_at=ago(120), number=24, labels=["waiting"])
        h.issue(f"version {N4}", created_at=ago(120), number=25)  # not waiting: a refusal of the round is not its answer
        h.issue(f"register {N1}", created_at=ago(120), number=26)  # no Register commit of #26: untouched
        h.issue(f"version {N1}", created_at=ago(120), number=27, state="closed")  # closed, no label: left alone
        B.close_published()
        self.assertEqual((h.bodies(20), h.state(20)), ([f(f"published {N1} 0.2.0")], "closed"))
        self.assertEqual((h.bodies(21), h.state(21)),
                         ([f(f"registered {N2}: http://x:3000/acme/two pk\npublished {N2} 0.1.0")], "closed"), "repaired")
        self.assertEqual((h.bodies(22), h.state(22)), ([], "open"))
        self.assertEqual((h.bodies(23), h.state(23), h.label_names(23)),
                         ([f(f"published {N1} 0.2.0")], "closed", []), "told, label off, still closed")
        self.assertEqual((h.bodies(24), h.state(24), h.label_names(24)),
                         ([f(f"refused {N4} 0.3.0: bad manifest")], "closed", []))
        self.assertEqual((h.bodies(25), h.state(25)), ([], "open"))
        self.assertEqual((h.bodies(26), h.state(26)), ([], "open"))
        self.assertEqual(h.bodies(27), [])
        posts = [p for m, p in h.log if m == "POST" and p.endswith("/comments")]
        for n in (20, 21, 24):
            h.issues[n]["state"] = "open"  # reopened by hand: the round says nothing twice
        B.close_published()
        self.assertEqual([p for m, p in h.log if m == "POST" and p.endswith("/comments")], posts)

    def test_a_register_repaired_with_a_refusal_stays_open(self):
        self.A.write_versions(N2, {"0.1.0": self.V}, refused={"pk/v0.2.0": {"commit": "c9", "reason": "no"}})
        self.A.commit_main("refused two 0.2.0")
        self.host.issue(f"register {N2}", created_at=ago(3700), number=21)
        self.B.close_published(names={N2})
        self.assertEqual(self.host.bodies(21), [self.B.fenced(f"registered {N2}: http://x:3000/acme/two pk\n"
                                                              f"published {N2} 0.1.0\nrefused {N2} 0.2.0: no")])
        self.assertEqual(self.host.state(21), "open")

    def test_owed_counts_what_was_said_before_a_reopen(self):
        h, B, f = self.host, self.B, self.B.fenced
        n = h.issue(f"version {N1}", created_at=ago(120), number=30)
        h.comment(n, f(f"published {N1} 0.2.0"), created_at=ago(90))
        h.issues[n]["timeline"] += [{"type": "close", "created_at": ago(80)}, {"type": "reopen", "created_at": ago(30)}]
        self.assertEqual(B.owed(N1, B.moment(ago(120)), B.said_lines(n)), ([], []), "announced before the reopen")
        B.close_published()
        self.assertEqual(h.bodies(n), [f(f"published {N1} 0.2.0")], "the round says nothing again")
        B.REOPENED[str(n)] = B.reopened_at(n)
        B.request(str(n))
        self.assertEqual(h.bodies(n), [f(f"published {N1} 0.2.0"), f(f"{N1}: nothing new")],
                         "the run of the reopen answers, without the version said before")
        self.assertEqual(h.state(n), "closed")

    def test_reopened_after_the_run_started_is_not_closed(self):
        # A run that started before a reopen answers what it saw, and leaves the issue open: the run of the reopen
        # answers the rest, and would stop on a closed issue (v0.3.12).
        h, B, f = self.host, self.B, self.B.fenced
        n = h.issue(f"version {N1}", created_at=ago(120), number=40)
        h.issues[n]["timeline"] += [{"type": "close", "created_at": ago(-1)}, {"type": "reopen", "created_at": ago(-2)}]
        B.request(str(n))
        self.assertEqual((h.bodies(n), h.state(n)), ([f(f"published {N1} 0.2.0")], "open"))
        m = h.issue(f"version {N1}", created_at=ago(120), number=41)
        h.issues[m]["timeline"] += [{"type": "reopen", "created_at": ago(-2)}]
        B.close_published(names={N1})
        self.assertEqual((h.bodies(m), h.state(m)), ([f(f"published {N1} 0.2.0")], "open"), "the round too")
        # the run of that reopen closes it
        C = self.twin(self.B, self.host)
        C.scan = lambda name: C.new_result()
        C.refresh_pages = lambda number: None
        C.REOPENED[str(n)] = C.reopened_at(n)
        C.request(str(n))
        self.assertEqual(h.state(n), "closed")

    def test_more_tags_said_to_every_request_told(self):
        # A burst of requests of one package: the run that read the tags said "N more tags", the requests it closed
        # for it did not (v0.3.12). Every request this run tells about the package gets the note.
        h, B, f = self.host, self.B, self.B.fenced
        B.remote_tags = lambda p: {f"pk/v1.{i}.0": f"c{i}" for i in range(12)}
        B.publish = lambda *a: None
        B.commit_package = lambda *a: None
        B.same_repository = lambda name, package: None
        res = B.new_result()
        B.scan_package(N1, False, res)
        note = next(n for n in res["notes"] if "more tags" in n)
        h.issue(f"version {N1}", created_at=ago(120), number=50)
        B.close_published(names={N1})
        self.assertEqual(h.bodies(50), [f(f"published {N1} 0.2.0\n{note}")])

    def test_closed_while_waiting_told_once(self):
        h, B, f = self.host, self.B, self.B.fenced
        h.issue(f"version {N4}", created_at=ago(120), number=31, state="closed", labels=["waiting"])
        h.issue(f"version {N3}", created_at=ago(120), number=32, state="closed", labels=["waiting"])
        B.close_published()
        self.assertEqual((h.bodies(31), h.state(31), h.label_names(31)),
                         ([f(f"refused {N4} 0.3.0: bad manifest")], "closed", []), "told, stays closed, label off")
        self.assertEqual((h.bodies(32), h.label_names(32)), ([], ["waiting"]), "nothing owed: it waits on")
        B.close_published()
        self.assertEqual(len(h.bodies(31)), 1, "without the label it is not read again")

    def test_a_register_is_repaired_only_after_repair_after(self):
        h, B, f = self.host, self.B, self.B.fenced
        h.issue(f"register {N3}", created_at=ago(60), number=22)
        B.time.offset = B.REPAIR_AFTER - 60
        B.close_published(names={N3})
        self.assertEqual((h.bodies(22), h.state(22)), ([], "open"), "its run may still answer")
        B.time.offset = B.REPAIR_AFTER + 60
        B.close_published(names={N3})
        self.assertEqual((h.bodies(22), h.state(22)),
                         ([f(f"registered {N3}: http://x:3000/acme/three pk\nno new tag pk/v<version> to read yet")],
                          "closed"))


    # A register repaired by the round reads the tags as its run would have: a tag not published yet leaves the request
    # waiting, so the round that publishes it tells it (v0.3.12; c/v0.1.0 was closed with "no new tag ... yet").
    def test_a_repaired_register_with_tags_to_read_waits(self):
        h, A, B, f = self.host, self.A, self.B, self.B.fenced
        h.issue(f"register {N3}", created_at=ago(60), number=22)
        B.remote_tags = lambda p: {"pk/v0.1.0": "c1", "v9.9.9": "c0", "pk/vendor": "c0"}
        B.time.offset = B.REPAIR_AFTER + 60
        B.close_published(names={N3})
        self.assertEqual((h.bodies(22), h.state(22), h.label_names(22)),
                         ([f(f"registered {N3}: http://x:3000/acme/three pk\n{B.WAITING}")], "open", ["waiting"]))
        A.write_versions(N3, {"0.1.0": self.V})
        A.commit_main("Versions of three: 0.1.0")
        B.close_published(names={N3})
        self.assertEqual((h.bodies(22)[1:], h.state(22), h.label_names(22)),
                         ([f(f"published {N3} 0.1.0")], "closed", []), "the publish is told, label off")

    def test_tags_that_cannot_be_read_leave_it_for_the_next_round(self):
        h, B = self.host, self.B
        h.issue(f"register {N3}", created_at=ago(60), number=22)

        def unreadable(p):
            raise RuntimeError("ls-remote failed")
        B.remote_tags = unreadable
        B.time.offset = B.REPAIR_AFTER + 60
        B.close_published(names={N3})
        self.assertEqual((h.bodies(22), h.state(22)), ([], "open"))


class StoppedAfterItsCommit(BotTest):
    # A run cancelled between its commit and its answer: the round tells the request what main holds. Real git.
    NAME = "x/acme/pkg"

    def setUp(self):
        super().setUp()
        self.origin, (self.A,) = self.bots(1)
        self.host = FakeHost()
        self.host.repo("acme/pkg", rid=1)
        self.host.install(self.A)
        A = self.A
        A.refresh_pages = lambda n: None
        A.can_write = lambda user, address: True
        A.remote_tags = lambda p: {"v0.1.0": "c1"}
        A.read_tag = lambda co, p, d, n, tag, v: ("c1", "2026-12-04", b"zip", "h", {"maola.toml": b""})
        A.read_manifest = lambda files: {"package": {}}
        A.check = lambda *a: None
        A.upload = lambda name, version, package: ("acme-archive-001", f"http://x:3000/z/{version}.zip", b"zip")

        def stopped(*a, **k):
            raise KeyboardInterrupt("the job is cancelled")
        A.answer = stopped

    def round(self):
        B = self.twin(self.A, self.host)
        B.remote_tags = self.A.remote_tags
        B.git("fetch", "-q", "origin", "main")
        B.git("reset", "-q", "--hard", "origin/main")
        return B

    def test_a_version_request_is_answered_by_the_round(self):
        NAME, A, h = self.NAME, self.A, self.host
        A.write_package(NAME, package(NAME, "http://x:3000/acme/pkg"))
        self.at(120, lambda: A.commit_main(f"Register {NAME} (#1)"))
        n = h.issue(f"version {NAME}", created_at=ago(60), number=9)
        with self.assertRaises(KeyboardInterrupt):
            A.request("9")
        self.assertEqual(h.bodies(n), [])
        B = self.round()
        B.close_published()
        self.assertEqual((h.bodies(n), h.state(n)), ([B.fenced(f"published {NAME} 0.1.0")], "closed"))
        h.issues[n]["state"] = "open"
        B.close_published()
        self.assertEqual(len(h.bodies(n)), 1, "said once")

    def test_a_register_is_answered_by_the_round_after_repair_after(self):
        NAME, A, h = self.NAME, self.A, self.host
        n = h.issue(f"register {NAME}", "repository: http://x:3000/acme/pkg", user="acme", created_at=ago(60), number=5)
        with self.assertRaises(KeyboardInterrupt):
            A.request("5")
        B = self.round()
        B.close_published()
        self.assertEqual(h.bodies(n), [], "its run may still answer")
        B.time.offset = B.REPAIR_AFTER + 60
        B.close_published()
        self.assertEqual((h.bodies(n), h.state(n)),
                         ([B.fenced(f"registered {NAME}: http://x:3000/acme/pkg\npublished {NAME} 0.1.0")], "closed"))


class NothingNewWhileAnotherPublished(BotTest):
    # A request whose clone already held what another run published answers "published" (v0.3.8, v0.3.9).
    NAME = "x/acme/pkg"

    def test_published_since_the_issue_was_opened(self):
        NAME = self.NAME
        origin, (A,) = self.bots(1)
        A.write_package(NAME, package(NAME, "http://x:3000/acme/pkg"))
        A.write_versions(NAME, {"0.0.1": {"tag": "v0.0.1", "commit": "c0"}})
        self.at(120, lambda: A.commit_main("Register"))
        B = self.twin(A)
        host = FakeHost().install(B)
        n = host.issue(f"version {NAME}", created_at=ago(60), number=9)
        answers = []
        B.open_requests = lambda user=None: []
        B.refresh_pages = lambda n: None
        B.close_published = lambda *a, **k: None
        B.answer = lambda number, name, result, registered_as=None: answers.append(dict(result))

        def scan_while_a_publishes(name):
            # the other run reads the same tags first and pushes its publish; this one finds them published
            A.write_versions(NAME, {"0.0.1": {"tag": "v0.0.1", "commit": "c0"},
                                    "0.10.0": {"tag": "v0.10.0", "commit": "c2"}, "0.2.0": {"tag": "v0.2.0", "commit": "c1"}})
            A.commit_main("Versions of x/acme/pkg: 0.2.0, 0.10.0")
            return B.new_result()
        B.scan = scan_while_a_publishes
        B.request("9")
        self.assertEqual(answers[0]["published"], [f"{NAME} 0.2.0", f"{NAME} 0.10.0"], "published, in order")
        # nothing published since the issue was opened: still nothing new
        answers.clear()
        host.issues[n]["created_at"] = ago(-5)
        B.git("reset", "-q", "--hard", "origin/main")
        B.scan = lambda name: B.new_result()
        B.request("9")
        self.assertEqual(answers[0]["published"], [], "nothing new stays nothing new")
        # a refusal of this run: the versions published on main since the issue was opened are said with it
        answers.clear()
        A.write_versions(NAME, {"0.0.1": {}, "0.2.0": {}, "0.10.0": {}, "0.3.0": {"tag": "v0.3.0"}})
        self.at(-10, lambda: A.commit_main("more"))
        res = B.new_result()
        res["refused"].append(f"{NAME} 0.4.0: bad")
        B.scan = lambda name: res
        B.request("9")
        self.assertEqual(answers[0]["published"], [f"{NAME} 0.3.0"])
        self.assertEqual(answers[0]["refused"], [f"{NAME} 0.4.0: bad"])

