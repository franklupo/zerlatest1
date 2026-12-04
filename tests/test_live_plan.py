# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The runner of live/ without a host: every scenario reads and plans, a token never shows in what it prints.
import contextlib, importlib.util, io, os, unittest

from support import scratch

RUNNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "live", "run.py")


def runner():
    spec = importlib.util.spec_from_file_location("zerla_live_run", RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Plan(unittest.TestCase):
    def test_every_scenario_plans(self):
        live = runner()
        names = sorted(f[:-5] for f in os.listdir(live.SCENARIOS) if f.endswith(".toml"))
        self.assertTrue(names)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(live.main(["--dry-run"]), 0)
        for name in names:
            self.assertIn(f"\n{name}: ", out.getvalue())
        self.assertNotIn("{", out.getvalue().replace("{}", ""), "every placeholder filled")

    def test_a_token_is_read_from_its_file_and_hidden(self):
        live = runner()
        path = os.path.join(scratch(), "anna.token")
        with open(path, "w") as f:
            f.write("s3cr3t-token\n")
        tokens = live.read_tokens(f"anna={path}")
        self.assertEqual(tokens, {"anna": "s3cr3t-token"})
        forge = live.Forge("https://forge.example", "acme/reg", tokens)
        self.assertEqual(forge.hide("git push: Authorization s3cr3t-token refused"), "git push: Authorization *** refused")
        out = io.StringIO()
        os.environ["ZERLA_TOKEN_FILES"] = f"anna={path}"
        try:
            with contextlib.redirect_stdout(out):
                live.main(["--dry-run"])
        finally:
            del os.environ["ZERLA_TOKEN_FILES"]
        self.assertIn("users with a token file: anna", out.getvalue())
        self.assertNotIn("s3cr3t", out.getvalue())

    def test_a_step_that_does_not_exist_is_refused(self):
        live = runner()
        with self.assertRaises(SystemExit):
            live.check_scenario("x.toml", {"about": "x", "step": [{"do": "push"}]})
