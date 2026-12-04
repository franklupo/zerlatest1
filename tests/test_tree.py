# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The files of a version: every problem of the tree listed, nested packages left out, paths quoted as text.
from support.bot import BotTest
from support.gitkit import commit_of


class Tree(BotTest):
    def setUp(self):
        super().setUp()
        self.r, _ = self.registry()

    def refusal(self, files, directory=""):
        d, c = commit_of(files)
        with self.assertRaises(self.r.Refused) as caught:
            self.r.pack(d, c, directory, "top")
        return str(caught.exception)

    def test_every_problem_from_the_folder(self):
        t = self.refusal({"pkg/maola.toml": b"x", "pkg/a:b.txt": b"1", "pkg/sub/con.txt": b"2", "pkg/Doc.md": b"3",
                          "pkg/doc.md": b"4", "pkg/link": ("link", b"maola.toml"), "pkg/end.": b"5",
                          "pkg/_test_/a:b": b"t", "pkg/mod": ("submodule", "a" * 40), "other/x:y": b"o"}, "pkg")
        for part in ("`a:b.txt` has a character", "`sub/con.txt` has a name Windows keeps",
                     "`doc.md` and `Doc.md` are the same", "`link` is a submodule or a link",
                     "`mod` is a submodule or a link", "`end.` has a name that ends"):
            self.assertIn(part, t)
        self.assertNotIn("pkg/", t, "paths from the folder")
        self.assertNotIn("_test_", t)
        self.assertNotIn("x:y", t, "other folders out")

    def test_more_than_listed_are_counted(self):
        t = self.refusal({f"f{i}:x": b"1" for i in range(13)} | {"maola.toml": b"x"})
        self.assertEqual(t.count("has a character"), 10)
        self.assertTrue(t.endswith("; and 3 more"), t[-40:])

    def test_size_and_path_together(self):
        self.r.MAX_ARCHIVE = 1
        t = self.refusal({"maola.toml": b"x" * 20, "a|b": b"1"})
        self.assertIn("`a|b`", t)
        self.assertIn("unpacked", t)

    def test_a_good_tree_packs(self):
        d, c = commit_of({"maola.toml": b"x", "src/a.maola": b"y"})
        _, _, files = self.r.pack(d, c, "", "top")
        self.assertEqual(sorted(files), ["maola.toml", "src/a.maola"])

    def test_nested_packages_left_out(self):
        d, c = commit_of({"pkg/maola.toml": b"x", "pkg/src/a.maola": b"a", "pkg/sub/maola.toml": b"s",
                          "pkg/sub/a:b": b"bad", "pkg/sub/deep/x.maola": b"x", "pkg/tools/gen/maola.toml": b"g",
                          "pkg/tools/gen/z.maola": b"z", "pkg/tools/readme.md": b"r",
                          "pkg/maola.toml.bak/maola.tomlx": b"k", "other/maola.toml": b"o"})
        _, _, files = self.r.pack(d, c, "pkg", "top")
        self.assertEqual(sorted(files), ["maola.toml", "maola.toml.bak/maola.tomlx", "src/a.maola", "tools/readme.md"])

    def test_the_whole_repository_leaves_packages_out(self):
        d, c = commit_of({"maola.toml": b"x", "packages/a/maola.toml": b"a", "packages/a/f": b"f", "README.md": b"r"})
        _, _, files = self.r.pack(d, c, "", "top")
        self.assertEqual(sorted(files), ["README.md", "maola.toml"])

    def test_the_nested_package_packs_its_own(self):
        d, c = commit_of({"pkg/maola.toml": b"x", "pkg/sub/maola.toml": b"s", "pkg/sub/f": b"f"})
        _, _, files = self.r.pack(d, c, "pkg/sub", "top")
        self.assertEqual(sorted(files), ["f", "maola.toml"])

    def test_a_path_not_utf8_is_text(self):
        t = self.refusal({"maola.toml": b"x", b"caf\xe9.txt": b"1"})
        self.assertNotIn("b'", t)
        self.assertIn("is not a UTF-8 path", t)

    def test_control_character_in_backticks(self):
        why = self.r.bad_path("a\x07b/c\nd.txt")
        self.assertEqual(why, "`a�b/c�d.txt` has a control character, U+0007")
        self.assertNotIn("\\x", why)
        self.assertNotIn("'", why)
        self.assertIsNone(self.r.bad_path("ok/a.txt"))
