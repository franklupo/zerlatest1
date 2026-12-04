# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The token is never in a command line: git reads it from GIT_CONFIG_* (http.<host>/.extraHeader), for the host of the
# registry only (v0.3.9). Real git: the addresses of the host lead to bare repositories.
import base64, os, subprocess, tempfile

from support import REGISTRY_PY, slow
from support.bot import BotTest, load
from support.gitkit import ID, PackageRepo, bare_with_clones, run, scratch, sh

TOKEN = "SECRET-TOKEN-5"
HEADER = "Authorization: Basic " + base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()


class Token(BotTest):
    def setUp(self):
        super().setUp()
        self.origin, (self.c0,) = bare_with_clones(1)
        self.pkg = PackageRepo()
        for k in [k for k in os.environ if k.startswith("GIT_CONFIG_")]:
            del os.environ[k]
        # the addresses of the host lead to the bare repositories; the bot appends its header after them
        os.environ.update(GIT_CONFIG_COUNT="2",
                          GIT_CONFIG_KEY_0=f"url.{self.origin}.insteadOf", GIT_CONFIG_VALUE_0="http://x:3000/acme/reg.git",
                          GIT_CONFIG_KEY_1=f"url.{self.pkg.path}.insteadOf", GIT_CONFIG_VALUE_1="http://x:3000/acme/pkg")
        self.argv = []
        real_popen = subprocess.Popen
        argv = self.argv

        class Spy(real_popen):
            def __init__(self, args, *a, **k):
                argv.append(" ".join(map(str, args)) if isinstance(args, (list, tuple)) else str(args))
                super().__init__(args, *a, **k)
        subprocess.Popen = Spy
        self.addCleanup(setattr, subprocess, "Popen", real_popen)
        self.r = load(self.c0, token=TOKEN)

    def test_the_header_after_the_entries_already_there(self):
        self.assertEqual(os.environ["GIT_CONFIG_COUNT"], "3")
        self.assertEqual(os.environ["GIT_CONFIG_KEY_2"], "http.http://x:3000/.extraHeader")
        self.assertEqual(os.environ["GIT_CONFIG_VALUE_2"], HEADER)
        self.assertTrue(os.environ["GIT_CONFIG_KEY_0"].endswith(".insteadOf"), "the entries already there are kept")
        self.r.git_auth()
        self.assertEqual(os.environ["GIT_CONFIG_COUNT"], "3", "twice: the same entry, not a second")

    def test_git_sees_the_header_for_the_host_only(self):
        got = sh("git", "config", "--get-urlmatch", "http.extraHeader", "http://x:3000/acme/reg.git", cwd=self.c0)
        self.assertEqual(got, HEADER)
        other = subprocess.run(["git", "config", "--get-urlmatch", "http.extraHeader", "https://elsewhere.example/a/b.git"],
                               cwd=self.c0, capture_output=True, text=True, timeout=60).stdout.strip()
        self.assertEqual(other, "", "never for another host")

    @slow
    def test_no_command_line_holds_the_token(self):
        self.pkg.tag("v0.1.0", {"README.md": b"no maola.toml"})
        del self.argv[:]
        tags = self.r.remote_tags({"repository": "http://x:3000/acme/pkg"})
        self.assertIn("v0.1.0", tags)
        folder = self.r.branch("main")
        self.assertTrue(os.path.exists(os.path.join(folder, "zerla.toml")), "a branch is cloned")
        d = scratch("pages-")
        run(["git", "init", "-q", "-b", "pages", d], d)
        with open(os.path.join(d, "f"), "w") as f:
            f.write("x")
        run(["git", "add", "."], d)
        run(["git", *ID, "commit", "-q", "-m", "The index of main " + "0" * 40], d)
        self.r.push_pages(d, "0" * 40, "")
        self.assertEqual(sh("git", "show", "pages:f", cwd=self.origin), "x", "pages pushed")
        with tempfile.TemporaryDirectory() as checkout:
            found = self.r.read_tag(checkout, {"repository": "http://x:3000/acme/pkg"}, "", "x/a/b", "v0.1.0", "0.1.0")
        self.assertEqual(sorted(found[4]), ["README.md"], "the fetch went through")
        gits = [a for a in self.argv if a.startswith("git")]
        self.assertGreater(len(gits), 5)
        secret = base64.b64encode(TOKEN.encode()).decode()[:8]
        for a in self.argv:
            self.assertNotIn(TOKEN, a)
            self.assertNotIn("@x:3000", a)
            self.assertNotIn(secret, a)

    def test_no_address_with_the_token_in_the_bot(self):
        with open(REGISTRY_PY, encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("authed(", src)
        self.assertNotIn("x-access-token:{TOKEN}@", src)

    def test_errors_redact_the_token_and_the_header(self):
        error = subprocess.CalledProcessError(128, ["git", "push"], stderr=f"fatal: auth {TOKEN} {HEADER}".encode())
        text = self.r.failure(error)
        self.assertNotIn(TOKEN, text)
        self.assertNotIn(HEADER[21:], text)
        self.assertIn("***", text)

