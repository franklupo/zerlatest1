# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The bot, loaded as a module in a registry of its own: two loads are two runs, each with its clone, its globals and
# its clock, sharing an origin and a host when the test says so.
import datetime, importlib.util, itertools, os, ssl, time, unittest

from . import REGISTRY_PY, gitkit
from .host import FORGE, ORG, REGISTRY, FakeHost

_LOADS = itertools.count()


class FakeTime:
    # The time of one bot: sleep() returns at once and moves monotonic(); time() is the real time plus `offset`.
    def __init__(self):
        self.offset = 0.0
        self.slept = []
        self.clock = 0.0

    def time(self):
        return time.time() + self.offset

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.clock += seconds

    def monotonic(self):
        return self.clock


_CONTEXT = []


def _context(*args, **kwargs):
    # The bot builds two openers at its import, and each reads the certificates of the system again (a tenth of a
    # second on Windows): the tests reach no https host, so one context serves every load.
    if not _CONTEXT:
        _CONTEXT.append(_REAL_CONTEXT(*args, **kwargs))
    return _CONTEXT[0]


_REAL_CONTEXT = ssl._create_default_https_context


def load(root, token="SECRET-TOKEN", forge=FORGE, repository=f"{ORG}/{REGISTRY}"):
    # forge: the address of the host as the workflow gives it, https://github.com for a registry on GitHub.
    os.environ.update(FORGE_URL=forge, ZERLA_BOT_TOKEN=token, REGISTRY_REPOSITORY=repository)
    here = os.getcwd()
    os.chdir(root)
    ssl._create_default_https_context = _context
    try:
        spec = importlib.util.spec_from_file_location(f"zerla_registry_{next(_LOADS)}", REGISTRY_PY)
        bot = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bot)
    finally:
        ssl._create_default_https_context = _REAL_CONTEXT
        os.chdir(here)
    bot.TIMEOUT = 10
    bot.time = FakeTime()
    return bot


def iso(moment):
    return moment.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ago(seconds):
    # A moment `seconds` before now, as the host writes it (seconds < 0: in the future).
    return iso(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=seconds))


def git_date(seconds_ago):
    moment = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=seconds_ago)
    return moment.strftime("%Y-%m-%d %H:%M:%S +0000")


class BotTest(unittest.TestCase):
    # Every test leaves the environment and the folder as it found them: the bot writes GIT_CONFIG_* at its import.
    def setUp(self):
        environment, folder = dict(os.environ), os.getcwd()

        def restore():
            os.environ.clear()
            os.environ.update(environment)
            os.chdir(folder)
        self.addCleanup(restore)

    def registry(self, **where):
        # A bot in a registry with no origin: for what needs no push. where: forge and repository of load().
        root = gitkit.plain_repo()
        return load(root, **where), root

    def bots(self, n, host=None):
        # n bots, each in its clone of one bare origin; with a host, every bot reads it.
        origin, clones = gitkit.bare_with_clones(n)
        found = [load(c) for c in clones]
        if host is not None:
            host.install(*found)
        return origin, found

    def twin(self, bot, host=None):
        # Another run, in a clone of the same origin at the commit of `bot`: a copy, cheaper than a pull.
        found = load(gitkit.clone_like(bot.ROOT))
        if host is not None:
            host.install(found)
        return found

    @classmethod
    def prepared(cls, build):
        # build(bot) runs once for the class, on a bare origin and one clone; each test gets a copy of the result,
        # (origin, clone): the commits of a long setup are paid once.
        if "_world" not in cls.__dict__:
            environment = dict(os.environ)
            try:
                origin, (clone,) = gitkit.bare_with_clones(1)
                build(load(clone))
            finally:
                os.environ.clear()
                os.environ.update(environment)
            cls._world = (origin, clone)
        origin, (clone,) = gitkit.copy_world(*cls._world[:1], [cls._world[1]])
        return origin, clone

    def route_registry(self, origin):
        # The address of the registry (pages, stats, update) leads to the bare origin.
        gitkit.route(f"{FORGE}/{ORG}/{REGISTRY}.git", origin)

    @staticmethod
    def at(seconds_ago, work):
        return at(seconds_ago, work)


def at(seconds_ago, work):
    # work() with the commits of git dated `seconds_ago` seconds before now.
    date = git_date(seconds_ago)
    os.environ["GIT_COMMITTER_DATE"] = os.environ["GIT_AUTHOR_DATE"] = date
    try:
        return work()
    finally:
        os.environ.pop("GIT_COMMITTER_DATE")
        os.environ.pop("GIT_AUTHOR_DATE")


def package(name, repository=None, rid=1, directory="", owner="acme"):
    return {"name": name, "repository": repository or f"{FORGE}/{owner}/{name.split('/')[-1]}", "repository_id": rid,
            "directory": directory, "owner": owner}


def entry(**fields):
    # A [versions] entry with every field index() reads.
    return {"tag": "v", "commit": "c" * 40, "hash": "h", "archive": "u", "archive_sha256": "s", "size": 1,
            "maola_version": "", "date": "2026-12-01", "dependencies": [], "description": "", "license": "",
            "c_dependencies": [], "keywords": [], "targets": [], "readme": "none", **fields}


def add_site(root):
    # index() copies site/ of the registry: a page, enough for the tests.
    os.makedirs(os.path.join(root, "site"), exist_ok=True)
    with open(os.path.join(root, "site", "index.html"), "w", newline="\n") as f:
        f.write("<!DOCTYPE html>\n")


__all__ = ["BotTest", "at", "FakeHost", "FakeTime", "load", "ago", "iso", "git_date", "package", "entry", "add_site", "FORGE",
           "ORG", "REGISTRY"]
