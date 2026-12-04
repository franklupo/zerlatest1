# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# Two runs of the bot on one bare origin and one host, interleaved at their pushes: the second run starts (from main as
# it is then) right before or right after a push of the first, and the first goes on. Every interleaving ends in a
# state that holds the same invariants: one entry per version, no [failed] or [refused] line for a published tag, one
# answer text per issue, the zips of the archives exactly the versions on main. Real git; a fake host.
import contextlib, io, json, os, subprocess, tomllib, unittest, zipfile

from support import slow
from support.bot import BotTest, FakeHost, ago, at, load, package
from support.gitkit import sh

NAME = "x/acme/pkg"
TAGS = {"v0.1.0": "1" * 40}
# The points of the first run where the second runs: before or after its push number n (0 is the first push). Past
# the last push of the first run the second runs after it. An interleaving runs forty to sixty git commands, three to
# five seconds on Windows: by default each pair is tried at both sides of the first push (before it, the second run
# commits first and the push of the first is refused; after it, the second starts from what the first pushed while
# the first has still to answer). ZERLA_CONCURRENCY_ALL=1 adds both sides of the second push.
EVERY = [("before", 0), ("after", 0), ("before", 1), ("after", 1)]
POINTS = EVERY if os.environ.get("ZERLA_CONCURRENCY_ALL") else EVERY[:2]


def at_push(bot, point, other):
    # other() runs once, at `point` of the pushes of `bot`: every git of the bot goes through its subprocess.run.
    when, index = point
    state = {"pushes": 0, "ran": False, "error": None}

    def fire():
        state["ran"] = True
        try:
            other()
        except Exception as error:  # an error of the other run is not one of this run: it is raised at the end
            state["error"] = error

    class Wire:
        def __getattr__(self, name):
            return getattr(subprocess, name)

        def run(self, args, *a, **k):
            push = list(args[:2]) == ["git", "push"]
            here = push and state["pushes"] == index and not state["ran"]
            state["pushes"] += push
            if here and when == "before":
                fire()
            out = subprocess.run(args, *a, **k)
            if here and when == "after":
                fire()
            return out
    bot.subprocess = Wire()
    return state


def fresh(bot):
    # A run starts from main as it is now: the workflow checks it out at the start of the job.
    bot.git("fetch", "-q", "origin", "main")
    bot.git("reset", "-q", "--hard", "origin/main")


def interleave(first, first_bot, second, second_bot, point):
    # first() runs; second() runs from a fresh main at `point` of the pushes of the first, or after it. The output of
    # the bot is kept out of the log of the tests.
    def later():
        fresh(second_bot)
        second()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        state = at_push(first_bot, point, later)
        first()
        if not state["ran"]:
            later()
    first_bot.subprocess = subprocess
    if state["error"]:
        raise state["error"]


def files_of(version, name=NAME):
    return {"maola.toml": f'[package]\nname = "{name}"\nversion = "{version}"\n'.encode()}


def zipped(files, top):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(files):
            z.writestr(zipfile.ZipInfo(f"{top}/{path}", date_time=(1980, 1, 1, 0, 0, 0)), files[path])
    return buffer.getvalue()


def tags_of(bot, tags=TAGS, refuse=()):
    # The tags of the repository, read without git: the zip of a version is the same bytes in every run. A tag of
    # `refuse` is refused by check(); the upload is the real one, on the fake host.
    bot.remote_tags = lambda p: dict(tags)

    def read_tag(checkout, package, directory, name, tag, version):
        files = files_of(version, name)
        return tags[tag], "2026-12-04", zipped(files, f"pkg-{version}"), bot.content_hash(files), files
    bot.read_tag = read_tag

    def check(name, version, manifest, data):
        if f"v{version}" in refuse:
            raise bot.Refused("bad manifest")
    bot.check = check
    bot.refresh_pages = lambda n: None


def round_of(bot):
    # The round of the tags as `registry.py scan` runs it, without the site.
    bot.close_published()
    result = bot.scan()
    if result["published"]:
        bot.commit_main("Versions: " + ", ".join(result["published"]))
    bot.close_published(result["published"], refused=result["refused"])


class Invariants(BotTest):
    def setUp(self):
        super().setUp()
        self.environment = dict(os.environ)

    def clean(self):
        # Each interleaving in a world of its own: the address of the registry routed to its origin only.
        os.environ.clear()
        os.environ.update(self.environment)

    def main_state(self, name):
        path = "/".join(["packages", *name.split("/"), "versions.toml"])
        found = subprocess.run(["git", "show", f"main:{path}"], cwd=self.origin, capture_output=True)
        return tomllib.loads(found.stdout.decode()) if found.returncode == 0 else {}

    def assert_world(self, names=(NAME,), requests=()):
        expected = set()
        for name in names:
            state = self.main_state(name)
            versions = state.get("versions", {})
            tags = [entry.get("tag") for entry in versions.values()]
            self.assertEqual(len(tags), len(set(tags)), f"{name}: one entry per version, one version per tag")
            for table in ("refused", "failed"):
                self.assertEqual(set(state.get(table, {})) & set(tags), set(),
                                 f"{name}: no [{table}] line for a published tag")
            expected |= {(name, version) for version in versions}
        found = []
        for archive in self.host.archive_repos():
            for release, assets in self.host.assets(archive).items():
                self.assertTrue(assets, f"{archive}: the release {release} is empty")
                found += [(release.replace("+", "/"), a[:-len(".zip")]) for a in assets]
        self.assertEqual(sorted(found), sorted(expected), "the zips of the archives are the versions on main")
        for number in requests:
            bodies = self.host.bodies(number)
            self.assertTrue(bodies, f"issue {number} has an answer")
            self.assertEqual(len(bodies), len(set(bodies)), f"issue {number}: every text said once")


@slow
class Publishes(Invariants):
    # Two requests of the same package, a version in its repository: each run decides something of it.
    @staticmethod
    def build(A):
        A.write_package(NAME, package(NAME, "http://x:3000/acme/pkg"))
        at(120, lambda: A.commit_main(f"Register {NAME} (#1)"))

    def world(self):
        self.clean()
        self.origin, clone = self.prepared(self.build)
        A = load(clone)
        B = self.twin(A)
        self.host = FakeHost()
        self.host.repo("acme/pkg", rid=1)
        self.host.install(A, B)
        for number in (2, 3):
            self.host.issue(f"version {NAME}", number=number, created_at=ago(30))
        return A, B

    def both(self, setup, check):
        for point in POINTS:
            with self.subTest(point=point):
                A, B = self.world()
                setup(A, B)
                interleave(lambda: A.request("2"), A, lambda: B.request("3"), B, point)
                self.assert_world(requests=(2, 3))
                check(A, B)

    def test_publish_publish_the_same_version(self):
        def setup(A, B):
            tags_of(A)
            tags_of(B)

        def check(A, B):
            published = [A.fenced(f"published {NAME} 0.1.0")]
            self.assertEqual((self.host.bodies(2), self.host.bodies(3)), (published, published))
            self.assertEqual((self.host.state(2), self.host.state(3)), ("closed", "closed"))
            self.assertEqual(A.ERRORS + B.ERRORS, [])
        self.both(setup, check)

    def scans(self, setup, check):
        # The same version read by two runs of the package (scan_package, as a request reads it), each committing.
        for point in POINTS:
            with self.subTest(point=point):
                A, B = self.world()
                tags_of(A)
                tags_of(B)
                setup(A, B)
                ra, rb = A.new_result(), B.new_result()
                # B first, from main as it was: A publishes at a push of B, and B goes on from what it read.
                interleave(lambda: B.scan_package(NAME, True, rb), B, lambda: A.scan_package(NAME, True, ra), A, point)
                self.assert_world()
                self.assertIn("0.1.0", self.main_state(NAME)["versions"])
                self.assertEqual(ra["published"], [f"{NAME} 0.1.0"])
                self.assertEqual(A.ERRORS, [])
                check(B, rb, point)

    def test_publish_failed(self):
        def setup(A, B):
            def boom(name, version, package):
                raise RuntimeError("POST /repos/acme/acme-archive-001/releases: 500 b''")
            B.upload = boom

        def check(B, rb, point):
            if point == ("before", 0):  # A publishes before B pushes its failure: the failure gives way to it
                self.assertEqual((rb["published"], rb["failed"], B.ERRORS), ([f"{NAME} 0.1.0"], [], []))
        self.scans(setup, check)

    def test_publish_refuse(self):
        # B refuses the same tag (a dependency it did not see yet, a check of another version of the bot).
        def setup(A, B):
            tags_of(B, refuse=("v0.1.0",))

        def check(B, rb, point):
            self.assertEqual(B.ERRORS, [])
        self.scans(setup, check)

    def test_scan_request(self):
        # The round and a request read the same new tag.
        for point in POINTS:
            with self.subTest(point=point):
                A, B = self.world()
                tags_of(A)
                tags_of(B)
                self.host.issues[2]["state"] = "closed"
                interleave(lambda: round_of(A), A, lambda: B.request("3"), B, point)
                self.assert_world(requests=(3,))
                self.assertEqual(self.host.bodies(3), [A.fenced(f"published {NAME} 0.1.0")])
                self.assertEqual(self.host.state(3), "closed")
                self.assertEqual(A.ERRORS + B.ERRORS, [])


@slow
class Registers(Invariants):
    # Two requests that register, one name, or a register and a version request of its name.
    def world(self):
        self.clean()
        self.origin, (A, B) = self.bots(2)
        self.host = FakeHost()
        self.host.repo("acme/pkg", rid=1)
        self.host.repo("acme/other", rid=2)
        self.host.install(A, B)
        for bot in (A, B):
            bot.can_write = lambda user, address: True
            tags_of(bot)
        return A, B

    def test_register_register(self):
        for point in POINTS:
            with self.subTest(point=point):
                A, B = self.world()
                self.host.issue(f"register {NAME}", "repository: http://x:3000/acme/pkg", user="acme", number=5)
                self.host.issue(f"register {NAME}", "repository: http://x:3000/acme/other", user="acme", number=6)
                interleave(lambda: A.request("5"), A, lambda: B.request("6"), B, point)
                self.assert_world(requests=(5, 6))
                main = tomllib.loads(sh("git", "show", f"main:packages/{NAME}/package.toml", cwd=self.origin))
                winner = 5 if main["repository"].endswith("/pkg") else 6
                loser = 11 - winner
                self.assertTrue(self.host.bodies(winner)[0].startswith(A.fenced(f"registered {NAME}: ")[:-4]))
                self.assertEqual(self.host.bodies(loser), [A.fenced(f"error: {NAME} is already registered by #{winner}")])
                self.assertEqual(self.host.state(loser), "closed")
                tags = sh("git", "ls-tree", "-r", "--name-only", "main", "--", "packages", cwd=self.origin).splitlines()
                self.assertEqual(sorted(tags), [f"packages/{NAME}/package.toml", f"packages/{NAME}/versions.toml"])

    def test_register_version(self):
        for point in POINTS:
            with self.subTest(point=point):
                A, B = self.world()
                self.host.issue(f"register {NAME}", "repository: http://x:3000/acme/pkg", user="acme", number=5,
                                created_at=ago(30))
                self.host.issue(f"version {NAME}", user="acme", number=6, created_at=ago(30))
                interleave(lambda: A.request("5"), A, lambda: B.request("6"), B, point)
                self.assert_world(requests=(5, 6))
                published = A.fenced(f"published {NAME} 0.1.0")
                self.assertEqual(self.host.bodies(5),
                                 [A.fenced(f"registered {NAME}: http://x:3000/acme/pkg\npublished {NAME} 0.1.0")])
                self.assertEqual(self.host.bodies(6)[-1], published, "the version request ends published")
                self.assertEqual((self.host.state(5), self.host.state(6)), ("closed", "closed"))
                self.assertEqual(A.ERRORS + B.ERRORS, [])


@slow
class Branches(Invariants):
    # The branches stats and pages written by two runs together.
    def world(self):
        self.clean()
        self.origin, (A, B) = self.bots(2)
        self.route_registry(self.origin)
        os.environ["STATS_DATE"] = "2026-12-04"
        self.host = FakeHost().install(A, B)
        return A, B

    def stats(self, path):
        return json.loads(sh("git", "show", f"stats:{path}", cwd=self.origin))

    # Two runs of the stats, the second pushing before the first (test_stats.py: the same totals, one commit).
    # BUG: stats() reads the downloads once, before its loop. A run rejected at its push reads the branch again and
    # writes the totals it read at its start over the newer ones of the run that pushed first: the totals go down
    # (7 then 5), and the next run counts the 2 downloads between them a second time.
    @unittest.expectedFailure
    def test_stats_stats_totals_never_go_down(self):
        A, B = self.world()
        A.downloads = lambda: {("x/a", "1.0.0"): 5}  # read first, pushed last
        B.downloads = lambda: {("x/a", "1.0.0"): 7}
        interleave(A.stats, A, B.stats, B, ("before", 0))
        self.assertEqual(self.stats("x/a.json")["totals"], {"1.0.0": 7})

    def test_pages_pages(self):
        # A writes the site of main as it read it; B registers a package, so main moves, then writes the site.
        for point in POINTS:
            with self.subTest(point=point):
                A, B = self.world()
                for bot in (A, B):
                    os.makedirs(os.path.join(bot.ROOT, "site"), exist_ok=True)
                    with open(os.path.join(bot.ROOT, "site", "index.html"), "w", newline="\n") as f:
                        f.write("<!DOCTYPE html>\n")
                    bot.downloads = lambda: {}
                    bot.owner_of = lambda login: {"login": login, "url": "http://x:3000/" + login, "avatar": ""}

                def b_run():
                    B.write_package("x/acme/two", package("x/acme/two", "http://x:3000/acme/two", rid=2))
                    B.commit_main("Register x/acme/two (#7)")
                    B.index()
                interleave(A.index, A, b_run, B, point)
                head = sh("git", "rev-parse", "main", cwd=self.origin)
                message = sh("git", "log", "-1", "--format=%s", "pages", cwd=self.origin)
                self.assertEqual(message, f"The index of main {head}", "pages is written from the newest main")
                search = json.loads(sh("git", "show", "pages:search.json", cwd=self.origin))
                self.assertEqual(search["registered"], ["x/acme/two"])
                self.assertEqual(A.ERRORS + B.ERRORS, [])
