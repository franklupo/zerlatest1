# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# SemVer at its edges: the order of pre-releases, leading zeros, build metadata, rc.1 and rc-1 on one page, the
# latest of 0.0.x versions, numbers too long for Python; an address that urllib cannot split.
import random, unittest

from support.bot import BotTest


ORDER = ["0.0.0", "0.0.1-0", "0.0.1", "0.1.0", "1.0.0-0", "1.0.0-1", "1.0.0-2", "1.0.0-10", "1.0.0-1a",
         "1.0.0-RC1", "1.0.0-a", "1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.1.0", "1.0.0-alpha.beta",
         "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0-rc-1", "1.0.0-rc1", "1.0.0", "1.0.1", "1.2.0",
         "1.10.0", "2.0.0", "10.0.0", "18446744073709551616.0.0"]


class Order(BotTest):
    def setUp(self):
        super().setUp()
        self.r, _ = self.registry()

    def test_the_order_of_semver(self):
        shuffled = ORDER[:]
        random.Random(7).shuffle(shuffled)
        self.assertEqual(sorted(shuffled, key=self.r.version_key), ORDER)

    def test_an_old_invalid_version_sorts_below_every_valid_one(self):
        for old in ("01.0.0", "1.0", "1.0.0+b", "1.0.0-01"):
            with self.subTest(old):
                self.assertLess(self.r.version_key(old), self.r.version_key("0.0.0"))

    def test_prerelease(self):
        self.assertTrue(self.r.prerelease("1.0.0-0"))
        self.assertFalse(self.r.prerelease("1.0.0"))
        self.assertFalse(self.r.prerelease("1.0"))

    def test_latest_of_0_0_x_and_yanked(self):
        latest = lambda **v: self.r.latest_version({k.replace("_", "."): x for k, x in v.items()})
        self.assertEqual(latest(**{"0_0_1": {}, "0_0_2": {}, "0_0_10": {}}), "0.0.10")
        self.assertEqual(self.r.latest_version({"0.0.1": {}, "0.0.2": {}, "0.0.3-rc.1": {}}), "0.0.2")
        self.assertEqual(self.r.latest_version({"0.0.1": {}, "0.0.2": {"yanked": True}, "0.0.3-rc.1": {}}), "0.0.1")
        self.assertEqual(self.r.latest_version({"0.0.1-a": {}, "0.0.1-b": {}}), "0.0.1-b")
        self.assertEqual(self.r.latest_version({"0.0.1": {"yanked": True}, "0.0.2-a": {}}), "0.0.2-a")
        self.assertEqual(self.r.latest_version({"0.0.1": {"yanked": True}, "0.0.2": {"yanked": True}}), "0.0.2")
        self.assertEqual(self.r.latest_version({"01.0.0": {}, "0.0.1": {}}), "0.0.1", "an old invalid version")


class Problems(BotTest):
    def setUp(self):
        super().setUp()
        self.r, _ = self.registry()

    def test_valid(self):
        for v in ORDER + ["1.0.0-0.3.7", "1.0.0-x.7.z.92", "1.0.0-x-y-z.--", "1.0.0--", "1.0.0-0a"]:
            with self.subTest(v):
                self.assertIsNone(self.r.semver_problem(v))

    def test_leading_zeros_and_empty_parts(self):
        for v in ("01.0.0", "1.00.0", "1.0.00", "1.0.0-01", "1.0.0-alpha.01", "1.0.0-", "1.0.0-a..b", "1.0.0-.a",
                  "1.0.0-a.", "1.0", "1", "1.0.0.0", "1.0.0 ", "1.0.0-a_b", "1.0.0-é", "1.0.0-a b", "١.0.0",
                  "1.0.0\n"):
            with self.subTest(v):
                self.assertIn("is not a SemVer 2.0 version", self.r.semver_problem(v))

    def test_build_metadata_says_the_tag_to_use(self):
        self.assertIn("Tag v1.0.0 without it", self.r.semver_problem("1.0.0+build.5"))
        self.assertIn("Tag v1.0.0-rc.1 without it", self.r.semver_problem("1.0.0-rc.1+sha.abc"))
        self.assertIn("is not a SemVer 2.0 version", self.r.semver_problem("1.0.0+"))
        self.assertIn("is not a SemVer 2.0 version", self.r.semver_problem("1.0.0+a+b"))
        self.assertIn("is not a SemVer 2.0 version", self.r.semver_problem("01.0.0+b"))

    def test_one_page_for_rc_1_and_rc_dash_1(self):
        # Two versions that differ only by a character other than a letter or digit share their id on the page.
        self.assertEqual(self.r.page_id("1.0.0-rc.1"), self.r.page_id("1.0.0-rc-1"))
        self.assertEqual(self.r.page_id("1.0.0-RC.1"), self.r.page_id("1.0.0-rc.1"))
        self.assertNotEqual(self.r.page_id("1.0.0-rc1"), self.r.page_id("1.0.0-rc.1"))


class HugeNumbers(BotTest):
    def setUp(self):
        super().setUp()
        self.r, _ = self.registry()

    def test_twenty_digits_order(self):
        self.assertLess(self.r.version_key("99999999999999999999.0.0"), self.r.version_key("100000000000000000000.0.0"))

    # A number compares by its length and its text, never through int(), which refuses more than 4300 digits: one
    # such tag would stop the round of every package. Such a version is refused (more than 20 digits), it still sorts.
    def test_a_number_of_5000_digits_never_raises(self):
        huge = "9" * 5000 + ".0.0"
        self.assertLess(self.r.version_key("1.0.0"), self.r.version_key(huge))
        self.assertIn("has a number of more than 20 digits", self.r.semver_problem(huge))
        self.assertIn("has a number of more than 20 digits", self.r.semver_problem("1.0.0-rc." + "1" * 21))
        self.assertIsNone(self.r.semver_problem("18446744073709551615.0.0"))


class Addresses(BotTest):
    def setUp(self):
        super().setUp()
        self.r, _ = self.registry()

    def problems(self, homepage):
        found, _ = self.r.check_manifest({"package": {"name": "x.dev/a", "version": "1.0.0", "homepage": homepage}})
        return [str(p) for p in found]

    def test_odd_addresses_refused(self):
        for url in ("https://", "https:///x", "https://u@h.example", "https://:p@h.example", "ftp://h.example",
                    "https://h.example/\x7f", "javascript://h.example", "https://h.example\tx"):
            with self.subTest(url):
                self.assertIn("`package.homepage` in maola.toml is not an https:// address", self.problems(url))

    def test_odd_but_valid_addresses_pass(self):
        for url in ("https://h.example:8443/a?b=c#d", "https://h-1.example/x", "https://xn--caf-dma.example"):
            with self.subTest(url):
                self.assertEqual(self.problems(url), [])

    # urlsplit raises ValueError ("Invalid IPv6 URL") for a bracket not closed: the address is refused as the others,
    # never a failure of the host that publish tries again every round.
    def test_an_unclosed_bracket_is_refused(self):
        for url in ("https://[", "https://[::1", "https://h.example]"):
            with self.subTest(url):
                self.assertIn("`package.homepage` in maola.toml is not an https:// address", self.problems(url))

    def test_an_unclosed_bracket_is_listed_with_the_other_problems(self):
        found, _ = self.r.check_manifest({"package": {"name": "x.dev/a", "version": "1.0.0", "homepage": "https://[",
                                                      "documentation": "ftp://h.example"}})
        self.assertEqual([str(p) for p in found], ["`package.homepage` in maola.toml is not an https:// address",
                                                   "`package.documentation` in maola.toml is not an https:// address"])
