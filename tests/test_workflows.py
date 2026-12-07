# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The workflows and the commands of the bot: what request.yml passes, what scan runs and in which order, update run
# twice together.
import base64, os, re, shutil, subprocess

from support import REPO, REGISTRY_PY, slow
from support.bot import BotTest, load
from support.gitkit import ID, ZERLA_TOML, posix, run, scratch, sh

WORKFLOWS = os.path.join(REPO, ".github", "workflows")


def workflow(name):
    with open(os.path.join(WORKFLOWS, name + ".yml"), encoding="utf-8") as f:
        return f.read()


class Workflows(BotTest):
    def test_request_passes_only_the_number(self):
        wf = workflow("request")
        for key in ("ISSUE_BODY", "ISSUE_TITLE", "ISSUE_USER"):
            self.assertNotIn(key, wf)

    def test_reopened_runs_the_request(self):
        wf = workflow("request")
        self.assertIn("types: [opened, reopened", wf)
        self.assertIn("ISSUE_ACTION: ${{ github.event.action }}", wf)

    def test_the_label_approved_runs_the_request(self):
        # v0.3.16: [access], a maintainer approves a request that waits with the label `approved`; no other label runs.
        wf = workflow("request")
        self.assertIn("types: [opened, reopened, labeled]", wf)
        self.assertIn("if: github.event.action != 'labeled' || github.event.label.name == 'approved'", wf)

    def test_the_token_goes_by_the_environment(self):
        for name in ("request", "scan", "stats", "update"):
            with self.subTest(name):
                text = workflow(name)
                self.assertNotIn("ZERLA_BOT_TOKEN}@", text)
                self.assertIn("GIT_CONFIG_VALUE_0", text)
                self.assertIn("printf", text)

    def test_the_workflow_computes_the_header_of_the_bot(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("no bash")
        token = "SECRET-TOKEN-5"
        snippet = subprocess.run([bash, "-c", "printf 'x-access-token:%s' \"$T\" | base64 -w0"],
                                 env={**os.environ, "T": token}, capture_output=True, text=True, timeout=60).stdout
        header = "Authorization: Basic " + base64.b64encode(f"x-access-token:{token}".encode()).decode()
        self.assertEqual("Authorization: Basic " + snippet, header)

    def test_the_tests_run_only_for_what_they_test(self):
        # v0.3.12: the data commits of a registry started the tests at each one, and filled the queue of the runner.
        wf = workflow("tests")
        on = wf[wf.index("\non:"):wf.index("\npermissions:")]
        paths = '[tools/**, tests/**, .github/**, docs/**, site/**, examples/**, README.md]'
        self.assertEqual(on.count(f"paths: {paths}"), 2, on)
        self.assertIn("push:\n    paths:", on)
        self.assertIn("pull_request:\n    paths:", on)
        self.assertIn("[ ! -f zerla.toml ] || {", wf, "a registry still ends at once")
        # every file the suite reads from Zerla is under those paths
        read = {"tools", "tests", ".github", "docs", "site", "examples", "README.md"}
        for name in os.listdir(os.path.dirname(__file__)):
            if name.endswith(".py"):
                with open(os.path.join(os.path.dirname(__file__), name), encoding="utf-8") as f:
                    for folder in re.findall(r"os\.path\.join\(REPO, \"([^\"]+)\"", f.read()):
                        self.assertIn(folder, read, name)

    def test_a_running_round_is_never_cancelled(self):
        # v0.3.12: rounds cancelled each other in the group pages, and for 40 minutes no round reached its end. One
        # runs, one waits; the downloads have their own group, so a waiting round never drops a night of them.
        self.assertIn("concurrency:\n  group: pages\n  cancel-in-progress: false\n", workflow("scan"))
        self.assertIn("concurrency:\n  group: stats\n  cancel-in-progress: false\n", workflow("stats"))
        self.assertNotIn("\nconcurrency:", workflow("request"))

    def test_the_round_reconciles_at_its_start_and_at_its_end(self):
        with open(REGISTRY_PY, encoding="utf-8") as f:
            src = f.read()
        main = src[src.index('    elif command == "scan":'):src.index('    elif command == "stats":')]
        self.assertLess(main.index("close_published()"), main.index("scan("))
        self.assertLess(main.index("scan("), main.index("close_published(published"))

    def test_how_it_works_says_what_forgejo_does(self):
        with open(os.path.join(REPO, "docs", "how-it-works.md"), encoding="utf-8") as f:
            doc = f.read()
        self.assertIn("does not queue", doc)
        self.assertIn("cancel", doc)


class Update(BotTest):
    # update.yml run twice together: the pull request the other run opened ends this one well (v0.3.8).
    def setUp(self):
        super().setUp()
        self.source = scratch("zsrc-")
        run(["git", "init", "-q", "-b", "main", self.source], self.source)
        self.write("CHANGELOG.md", "# Changelog\n\n## v0.0.1\n\n- one\n")
        self.write("zerla.toml", ZERLA_TOML)
        run(["git", "add", "."], self.source)
        run(["git", *ID, "commit", "-q", "-m", "one"], self.source)
        run(["git", "tag", "v0.0.1"], self.source)
        self.write("CHANGELOG.md", "# Changelog\n\n## v0.0.2\n\n- two\n\n## v0.0.1\n\n- one\n")
        run(["git", *ID, "commit", "-q", "-am", "two"], self.source)
        run(["git", "tag", "v0.0.2"], self.source)
        self.origin = posix(os.path.join(scratch("zorigin-"), "origin.git"))
        run(["git", "clone", "-q", "--bare", self.source, self.origin], self.source)
        run(["git", "--git-dir", self.origin, "update-ref", "refs/heads/main", "v0.0.1"], self.source)
        self.route_registry(self.origin)
        self.work = os.path.join(scratch("zwork-"), "work")
        run(["git", "clone", "-q", "-b", "main", self.origin, self.work], self.source)

    def write(self, name, text):
        with open(os.path.join(self.source, name), "w", newline="\n") as f:
            f.write(text)

    @slow
    def test_two_runs_together(self):
        r = load(self.work)
        r.CONFIG["update"] = {"from": self.source}
        pulls = []

        def api(method, path, body=None, **k):
            if path.startswith("/repos/acme/reg/pulls?"):
                return list(pulls)
            if path == "/repos/acme/reg/pulls" and method == "POST":
                pulls.append({"head": {"ref": body["head"]}})  # the other run opened it first
                raise r.HostError("POST /repos/acme/reg/pulls: 409 pull request already exists", 409)
            raise AssertionError((method, path))
        r.api = api
        r.update()
        self.assertEqual(pulls, [{"head": {"ref": "zerla-v0.0.2"}}], "the pull request of the other run")
        self.assertNotEqual(sh("git", "--git-dir", self.origin, "rev-parse", "--verify", "-q", "refs/heads/zerla-v0.0.2",
                               cwd=self.work), "", "the branch is pushed")
        r2 = load(self.work)
        sh("git", "checkout", "-q", "main", cwd=self.work)
        sh("git", "branch", "-q", "-D", "zerla-v0.0.2", cwd=self.work)
        r2.CONFIG["update"] = {"from": self.source}

        def api_other(method, path, body=None, **k):
            if path.startswith("/repos/acme/reg/pulls?"):
                return []
            raise r2.HostError("POST /repos/acme/reg/pulls: 422 bad base", 422)
        r2.api = api_other
        with self.assertRaises(r2.HostError):
            r2.update()


class CheckWorkflow(BotTest):
    # check.yml (v0.3.16): the check of zerla.toml on a pull request or a push that changes it, in a registry only.
    def test_it_runs_the_check_when_zerla_toml_changes(self):
        wf = workflow("check")
        on = wf[wf.index("\non:"):wf.index("\npermissions:")]
        self.assertIn("push:\n    paths: [zerla.toml]", on)
        self.assertIn("pull_request:\n    paths: [zerla.toml]", on)
        self.assertIn('[ -f zerla.toml ] || {', wf, "Zerla itself has no zerla.toml: nothing to check")
        self.assertIn("python3 tools/registry.py check zerla.toml", wf)
        self.assertNotIn("secrets.", wf, "the check needs no secret")
        self.assertIn("contents: read", wf)
