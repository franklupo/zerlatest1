# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The upload of a version: one asset per version, the release of a new package made by runs together.
import io, zipfile

from support.bot import BotTest, FakeHost


def zipped(files, level=6):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED, compresslevel=level) as z:
        for p, d in files.items():
            z.writestr("top/" + p, d)
    return b.getvalue()


class OneAsset(BotTest):
    # Two runs upload the same version: the assets are listed again after the upload, the newer goes (v0.3.5).
    FILES = {"maola.toml": b"x", "a.maola": b"y" * 100}

    def setUp(self):
        super().setUp()
        self.r, _ = self.registry()
        self.host = FakeHost().install(self.r)
        self.host.repo("acme/arc")
        self.release = self.host.add_release("acme/arc", "x+acme+pkg")
        self.hash = self.r.content_hash(self.FILES)
        self.mine_bytes = zipped(self.FILES, 9)

    def asset(self, data):
        return self.host._asset(self.host.repos["acme/arc"], self.release, "1.0.0.zip", data)

    def deletes(self):
        return [p for m, p in self.host.log if m == "DELETE"]

    def test_alone_kept(self):
        mine = self.asset(self.mine_bytes)
        self.assertEqual(self.r.one_asset("arc", self.release, "1.0.0.zip", mine, self.hash, self.mine_bytes),
                         self.mine_bytes)
        self.assertEqual(self.deletes(), [])

    def test_an_older_one_with_the_same_files_is_taken(self):
        other_bytes = zipped(self.FILES, 1)
        self.asset(other_bytes)
        mine = self.asset(self.mine_bytes)
        got = self.r.one_asset("arc", self.release, "1.0.0.zip", mine, self.hash, self.mine_bytes)
        self.assertEqual(got, other_bytes)
        self.assertEqual(self.deletes(), [f"/repos/acme/arc/releases/{self.release['id']}/assets/{mine['id']}"])

    def test_mine_is_the_older_one(self):
        mine = self.asset(self.mine_bytes)
        self.asset(zipped(self.FILES, 1))
        got = self.r.one_asset("arc", self.release, "1.0.0.zip", mine, self.hash, self.mine_bytes)
        self.assertEqual(got, self.mine_bytes)
        self.assertEqual(self.deletes(), [])

    def test_an_older_one_with_other_files_fails_this_run(self):
        self.asset(zipped({"maola.toml": b"other"}))
        mine = self.asset(self.mine_bytes)
        with self.assertRaises(RuntimeError) as caught:
            self.r.one_asset("arc", self.release, "1.0.0.zip", mine, self.hash, self.mine_bytes)
        self.assertIn("other files", str(caught.exception))
        self.assertIn(f"/repos/acme/arc/releases/{self.release['id']}/assets/{mine['id']}", self.deletes())

    def test_upload_takes_the_asset_already_there(self):
        self.host.repo("acme/acme-archive-001")
        other_bytes = zipped(self.FILES, 1)
        self.host.add_release("acme/acme-archive-001", "x+acme+pkg", [{"name": "1.0.0.zip", "data": other_bytes}])
        result = self.r.upload("x/acme/pkg", "1.0.0", {"_data": self.mine_bytes, "_hash": self.hash})
        self.assertEqual(result[2], other_bytes)
        self.assertEqual([p for m, p in self.host.log if m == "POST"], [], "reused: no upload")


class NewRelease(BotTest):
    # Runs of the same new package create its release together: read again by its tag (v0.3.6).
    REL = {"id": 7, "tag_name": "x+a+b", "assets": []}

    def setUp(self):
        super().setUp()
        self.r, _ = self.registry()
        self.state = {}
        self.real_api = self.r.api
        self.r.api = self.api

    def api(self, method, path, body=None, **k):
        if method == "POST" and path.endswith("/releases"):
            raise RuntimeError(f"POST {path}: {self.state['code']} b'boom'")
        if method == "GET" and "/releases/tags/" in path:
            self.state["reads"] = self.state.get("reads", 0) + 1
            if self.state["reads"] >= self.state["after"]:
                return self.REL
            if self.state.get("read_error"):
                raise RuntimeError("GET: 502")
            return None
        return None

    def test_read_again_after_an_error(self):
        for code, after in ((500, 1), (409, 2), (422, 3)):
            with self.subTest(code=code):
                self.state.clear()
                self.r.time.slept.clear()
                self.r.time.clock = 0
                self.state.update(code=code, after=after)
                self.assertEqual(self.r.new_release("arc", "x/a/b"), self.REL)
                self.assertEqual(len(self.r.time.slept), after)

    def test_a_read_error_between(self):
        self.state.update(code=500, after=3, read_error=True)
        self.assertEqual(self.r.new_release("arc", "x/a/b"), self.REL)

    def test_never_there_fails_within_timeout(self):
        self.state.update(code=500, after=99)
        with self.assertRaises(RuntimeError) as caught:
            self.r.new_release("arc", "x/a/b")
        self.assertIn("cannot be created, nor read after", str(caught.exception))
        self.assertIn("500", str(caught.exception))
        self.assertLessEqual(sum(self.r.time.slept), self.r.TIMEOUT)

    def test_a_post_that_works_reads_nothing(self):
        reads = []
        self.r.api = lambda m, p, b=None, **k: {"id": 1} if m == "POST" else reads.append(p)
        self.assertEqual(self.r.new_release("arc", "x/a/b"), {"id": 1})
        self.assertEqual(reads, [])

    def test_upload_after_a_failed_post(self):
        # the host makes the release and answers 500: the run reads it, uploads one zip
        host = FakeHost().install(self.r)
        self.r.api = self.real_api  # back to the api() of the bot, on the fake host
        host.repo("acme/acme-archive-001")
        host.on("POST", r"/acme-archive-001/releases$",
                lambda m, p, b: host.add_release("acme/acme-archive-001", b["tag_name"]))
        host.fail("POST", r"/acme-archive-001/releases$", 500)
        files = {"maola.toml": b"x"}
        data = zipped(files)
        archive, _, kept = self.r.upload("x/a/b", "0.1.0", {"_data": data, "_hash": self.r.content_hash(files)})
        self.assertEqual(archive, "acme-archive-001")
        self.assertEqual(kept, data)
        self.assertEqual(host.assets("acme-archive-001"), {"x+a+b": ["0.1.0.zip"]})
