# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# [use] commands of zerla.toml: the commands that add a package of the registry to a project, with placeholders.
# Read and checked by the bot; a bad value is an error of the round, and the site and the README keep the default.
import json, os

from support import REPO
from support.bot import BotTest, add_site
from support.gitkit import sh

DEFAULT = [{"label": "Maola", "run": "maola deps add {name}"}]


class UseCommands(BotTest):
    def setUp(self):
        super().setUp()
        self.r, _ = self.registry()

    def commands(self, value):
        self.r.ERRORS.clear()
        self.r.CONFIG["use"] = value
        return self.r.use_commands()

    def test_the_default(self):
        self.r.CONFIG.pop("use", None)
        self.assertEqual(self.r.use_commands(), DEFAULT)
        self.assertEqual(self.r.ERRORS, [])

    def test_good_commands(self):
        good = [{"label": "Maola", "run": "maola deps add {name}"},
                {"label": "Maola, one version", "run": "maola deps add {name}@{version}"},
                {"label": "Other", "run": "tool add {registry} {pages} {name}"}]
        self.assertEqual(self.commands({"commands": good}), good)
        self.assertEqual(self.r.ERRORS, [])
        ten = [{"label": f"L{i}", "run": "x {name}"} for i in range(10)]
        self.assertEqual(self.commands({"commands": ten}), ten)
        self.assertEqual(self.r.ERRORS, [])

    def test_bad_shapes(self):
        cases = [
            ("a list", "`commands` of [use] is a list of 1 to 10 tables with `label` and `run`, not 'a list'"),
            ([], "`commands` of [use] is a list of 1 to 10 tables with `label` and `run`, not []"),
            ([{"label": "a", "run": "b"}] * 11, "`commands` of [use] has 11 commands, at most 10"),
            (["maola deps add {name}"], "`commands` 1 of [use] is a table with `label` and `run`, not "
                                        "'maola deps add {name}'"),
            ([{"label": "a"}], "`run` of `commands` 1 of [use] is a non-empty text, not None"),
            ([{"label": " ", "run": "x"}], "`label` of `commands` 1 of [use] is a non-empty text, not ' '"),
            ([{"label": "a", "run": 3}], "`run` of `commands` 1 of [use] is a non-empty text, not 3"),
            ([{"label": "a", "run": "x", "url": "u"}], "`commands` 1 of [use] has a key other than `label` and "
                                                         "`run`: url"),
            ([{"label": "a", "run": "x\ny"}], "`run` of `commands` 1 of [use] is one line, not 'x\\ny'"),
            ([{"label": "a", "run": "add {name} {tag}"}], "`run` of `commands` 1 of [use] has {tag}: the "
                                                           "placeholders are {name}, {version}, {pages} and {registry}"),
            ([{"label": "a", "run": "add {name"}], "`run` of `commands` 1 of [use] has {name: the placeholders are "
                                                   "{name}, {version}, {pages} and {registry}"),
            ([{"label": "a", "run": "add }"}], "`run` of `commands` 1 of [use] has }: the placeholders are "
                                               "{name}, {version}, {pages} and {registry}"),
            ([{"label": "a‮", "run": "x"}], "`label` of `commands` 1 of [use] has a control or invisible "
                                                 "character, U+202E: write it without"),
            ([{"label": "a", "run": "x\ty"}], "`run` of `commands` 1 of [use] has a control or invisible "
                                              "character, U+0009: write it without"),
        ]
        for value, error in cases:
            with self.subTest(value=value):
                self.assertEqual(self.commands({"commands": value}), DEFAULT, "the default in its place")
                self.assertEqual(self.r.ERRORS, ["zerla.toml: " + error])

    def test_use_without_commands(self):
        self.assertEqual(self.commands({}), DEFAULT)
        self.assertEqual(self.r.ERRORS, ["zerla.toml: `commands` of [use] is a list of 1 to 10 tables with `label` "
                                         "and `run`, not None"])
        self.assertEqual(self.commands("x"), DEFAULT)
        self.assertEqual(self.r.ERRORS, ["zerla.toml: [use] is a table, not 'x'"])

    def test_every_bad_command_is_said_once(self):
        self.commands({"commands": [{"label": "", "run": "x"}, {"label": "a", "run": "{x}"}]})
        self.r.use_commands()
        self.assertEqual(self.r.ERRORS, [
            "zerla.toml: `label` of `commands` 1 of [use] is a non-empty text, not ''",
            "zerla.toml: `run` of `commands` 2 of [use] has {x}: the placeholders are {name}, {version}, {pages} "
            "and {registry}"])

    def test_fill(self):
        fill = self.r.fill_command
        self.assertEqual(fill("add {name}@{version} {pages} {registry}", {"name": "{version}", "version": "1.0.0",
                                                                        "pages": "P", "registry": "R"}),
                         "add {version}@1.0.0 P R")


class UseOnTheSite(BotTest):
    def test_config_json_carries_the_commands(self):
        origin, (r,) = self.bots(1)
        self.route_registry(origin)
        add_site(r.ROOT)
        r.downloads = lambda: {}
        good = [{"label": "Other", "run": "tool add {name}@{version} --from {pages}"}]
        r.CONFIG["use"] = {"commands": good}
        r.index()
        config = json.loads(sh("git", "show", "pages:config.json", cwd=origin))
        self.assertEqual(config["use"], {"commands": good})
        self.assertEqual(config["registry"]["pages"], "http://pages.test")
        self.assertEqual(r.ERRORS, [])

    def test_the_site_has_no_command_of_its_own(self):
        # The commands come from config.json: the site writes none.
        for name in ("app.js", "index.html"):
            with open(os.path.join(REPO, "site", name), encoding="utf-8") as f:
                self.assertFalse("deps add" in f.read(), name)
