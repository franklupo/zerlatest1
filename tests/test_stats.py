# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The downloads on the branch stats: two runs that push together end well (v0.3.8). Real git.
import json, os

from support import slow
from support.bot import BotTest
from support.gitkit import sh


class Stats(BotTest):
    def setUp(self):
        super().setUp()
        self.origin, (self.A, self.B) = self.bots(2)
        self.route_registry(self.origin)
        os.environ["STATS_DATE"] = "2026-12-04"

    @slow
    def test_two_runs_push_together(self):
        A, B = self.A, self.B
        counts = {("x/a", "1.0.0"): 5, ("x/b", "1.0.0"): 2}
        A.downloads = B.downloads = lambda: dict(counts)
        real_write = B.write_stats
        raced = []

        def write_after_a(work, by_package, today):
            if not raced:
                raced.append(1)
                A.stats()  # A pushes between the clone of B and its push
            return real_write(work, by_package, today)
        B.write_stats = write_after_a
        B.stats()
        log = sh("git", "log", "--format=%s", "stats", cwd=self.origin).splitlines()
        self.assertEqual(log, ["Downloads of 2026-12-04"], "the same totals: one commit, B ends well")
        # B with more downloads than A wrote: B writes over it
        counts[("x/a", "1.0.0")] = 9
        raced.clear()
        A.downloads = lambda: {("x/a", "1.0.0"): 7, ("x/b", "1.0.0"): 2}
        B.stats()
        data = json.loads(sh("git", "show", "stats:x/a.json", cwd=self.origin))
        self.assertEqual(data["totals"], {"1.0.0": 9})
        self.assertEqual(data["days"], [["2026-12-04", {"1.0.0": 4}]], "the day adds up")
