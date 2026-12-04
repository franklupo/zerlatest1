<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Corsinvest Srl -->

# The tests of the bot

The tests of `tools/registry.py`, with the standard library only (`unittest`), on Windows and Linux:

```
python -m unittest discover tests
```

Python 3.11 or newer and git on the `PATH`. Every folder a test makes goes under one temporary folder, removed at the
end; set `TEMP` (Windows) or `TMPDIR` to choose where.

`ZERLA_TESTS_FAST=1` skips the tests marked slow: the ones that run many git commands (the interleavings of two
runs, the round end to end, the branch `pages`). A git command costs about a tenth of a second on Windows.

## How a test sees the bot

- `support/bot.py` loads the bot as a module in a registry of its own: two loads are two runs, each with its clone,
  its globals and its clock (`FakeTime`: `sleep()` returns at once). `BotTest` restores the environment after each
  test, since the bot writes `GIT_CONFIG_*` when it is loaded.
- `support/host.py` is a fake Forgejo behind `fetch()` of the bot, so the real `api()` runs on it: issues, comments
  with ids, authors and times, labels, the timeline, repositories, releases and assets, contents, teams, pull
  requests. `fail()` makes a read or a write fail (a code or a timeout), `on()` lets another run act at that moment.
- `support/gitkit.py` builds real git repositories: the objects of a package are written by hand, so a tree may hold
  any path git can hold (a name Windows refuses, a path that is not UTF-8, a link, a submodule) without a checkout. The
  registry and its clones are copied from a template made once.

## The files

| File | What |
|---|---|
| `test_manifest.py` | `maola.toml`: every problem in one refusal, SPDX, https addresses, invisible characters |
| `test_tree.py` | the files of a version: bad paths, nested packages, two paths that are one file |
| `test_names.py` | a name registered once, one folder one package, reserved names, two registers together |
| `test_publish.py` | the upload: one asset per version, the release made by runs together |
| `test_merge.py` | runs that commit together: `[failed]` never beats a publish, `versions.toml` merged by entry |
| `test_answers.py` | the answers on the issues: once, from `main`, only the comments of the bot, `waiting`, twins |
| `test_archives.py` | the archives: made ahead, the issue for the maintainers, hand-made repositories, empty releases |
| `test_stats.py`, `test_pages.py` | the branches `stats` and `pages` |
| `test_workflows.py`, `test_token.py`, `test_api.py` | the workflows, the token in the environment, the reads of the host |

A test that shows a bug of the bot, not yet fixed, is marked `expectedFailure` with a comment that names the bug.
