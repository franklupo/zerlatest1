# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# What every test of the bot shares: the bot loaded in a registry of its own (bot), a fake host behind its reads
# (host), and real git repositories built without touching the disk of Windows (gitkit). Standard library only.
import atexit, os, shutil, stat, tempfile, unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REGISTRY_PY = os.path.join(REPO, "tools", "registry.py")

# Every folder a test makes, and every folder the bot makes with tempfile, goes under one folder of this run, removed
# at the end.
_ROOT = tempfile.mkdtemp(prefix="zerla-tests-")
tempfile.tempdir = _ROOT


# git without its maintenance after a commit, a fetch or a push: one process less each time, and a git process costs a
# tenth of a second on Windows. Every git of the tests and of the bot inherits it.
for _key, _value in (("maintenance.auto", "false"), ("receive.autogc", "false"), ("gc.auto", "0")):
    _count = int(os.environ.get("GIT_CONFIG_COUNT") or 0)
    os.environ[f"GIT_CONFIG_KEY_{_count}"] = _key
    os.environ[f"GIT_CONFIG_VALUE_{_count}"] = _value
    os.environ["GIT_CONFIG_COUNT"] = str(_count + 1)


def _writable(function, path, _):
    os.chmod(path, stat.S_IWRITE)  # git keeps its objects read-only, and Windows refuses to delete them
    function(path)


@atexit.register
def _clean():
    tempfile.tempdir = None
    shutil.rmtree(_ROOT, onerror=_writable)


def scratch(prefix="t-"):
    return tempfile.mkdtemp(prefix=prefix, dir=_ROOT)


# ZERLA_TESTS_FAST=1 skips the tests that run many git commands (the interleavings of runs, the round end to end).
FAST = bool(os.environ.get("ZERLA_TESTS_FAST"))


def slow(test):
    return unittest.skipIf(FAST, "a slow git test: ZERLA_TESTS_FAST is set")(test)
