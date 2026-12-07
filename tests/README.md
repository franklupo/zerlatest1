<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Corsinvest Srl -->

# The tests of the bot

The tests of `tools/registry.py`, with the standard library only (`unittest`), on Windows and Linux. From the root of
the repository:

```
python -m unittest discover tests                        # every test
python -m unittest discover tests -p test_answers.py     # one file
python -m unittest discover tests -k test_register       # the tests whose name holds the text
```

A file runs through `discover`, not as `python -m unittest tests.test_x`: the tests import `support` from the folder
`tests/`. Python 3.11 or newer and git on the `PATH`. Every folder a test makes goes under one temporary folder,
removed at the end; set `TEMP` (Windows) or `TMPDIR` to choose where.

`.github/workflows/tests.yml` runs every test on each push and pull request of Zerla that changes `tools/`, `tests/`,
`.github/`, `docs/`, `site/`, `examples/` or `README.md` (what the tests read), on `ubuntu-latest` with
`python3` and git only: the repository fetched with plain git, then `python3 -m unittest discover tests`. In a
registry (it has a `zerla.toml`, and takes the workflows of Zerla through `update.yml`) its data commits never start
it, and a run (an update of the bot) ends at once and does nothing. A test that reads another folder of Zerla adds
it to `paths:` of both events.

## The environment

| Variable | What |
|---|---|
| `ZERLA_TESTS_FAST=1` | skips the tests marked slow (`support.slow`): the ones that run many git commands, the interleavings of two runs, the round end to end, the branch `pages`. A git command costs about a tenth of a second on Windows, a fetch or a push half a second |
| `ZERLA_CONCURRENCY_ALL=1` | `test_concurrency.py` tries each pair of runs at both sides of the second push too, not only of the first: about twice the time |
| `ZERLA_FUZZ_ITERATIONS=<n>` | `test_fuzz.py` runs n times its rounds (1 by default) |
| `ZERLA_FUZZ_SEED=<n>` | `test_fuzz.py` from another seed; a failure names the input, and the same seed gives it again |

## How a test sees the bot

- `support/bot.py` loads the bot as a module in a registry of its own: two loads are two runs, each with its clone,
  its globals and its clock (`FakeTime`: `sleep()` returns at once, `offset` moves `time()`). `BotTest` restores the
  environment after each test, since the bot writes `GIT_CONFIG_*` when it is loaded.
- `support/host.py` is a fake Forgejo behind `fetch()` of the bot, so the real `api()` runs on it: issues, comments
  with ids, authors and times, labels, the timeline, repositories, releases and assets, contents, teams, pull
  requests; a label put on or taken off is an event of the timeline with its author (`add_label()` for a person).
  `fail()` makes a read or a write fail (a code or a timeout, with the headers of the answer), `on()` lets
  another run act at that moment. `FakeHost(github=True)` is GitHub instead: the API at `api.github.com`, the uploads
  at `uploads.github.com`, lists by `per_page` and the `Link` header, the pull requests in the list of the issues, 422
  for a name already taken, labels by name, the permission of a collaborator instead of teams, the type of an account
  (`owner_kind="user"`), `app_token` for the token of a workflow; `load(root, forge="https://github.com")` loads the
  bot of a registry on GitHub.
- `support/gitkit.py` builds real git repositories: the objects of a package are written by hand, so a tree may hold
  any path git can hold (a name Windows refuses, a path that is not UTF-8, a link, a submodule) without a checkout. The
  registry and its clones are copied from a template made once.
- `test_concurrency.py` puts a second run at a push of the first: every git of the first goes through its
  `subprocess.run`, and at the push chosen the second run starts from `main` as it is then, runs to its end, and the
  first goes on.

## The files

| File | What |
|---|---|
| `test_manifest.py` | `maola.toml`: every problem in one refusal, SPDX, https addresses, invisible characters |
| `test_manifest_file.py` | `tools/manifest.py`: `[manifest]` of `zerla.toml`, its errors, a TOML or JSON file read in the shape of `maola.toml` |
| `test_manifest_config.py` | the bot with `[manifest]` and `[registry] language`: the file of a package and its nested packages, the answers that name its places, a wrong `[manifest]` that holds every version, `config.json`, the site |
| `test_examples.py` | `examples/`: the `zerla.toml` of a registry of Maola, of Cargo crates and of npm packages, each read with no error, and a package in its format registered and published on the fake host |
| `test_semver.py` | SemVer at its edges, odd addresses |
| `test_tree.py` | the files of a version: bad paths, nested packages, two paths that are one file |
| `test_collisions.py` | names, folders and files that collide; the tags of a folder read by another package |
| `test_names.py` | a name registered once, one folder one package, reserved names, two registers together |
| `test_publish.py` | the upload: one asset per version, the release made by runs together |
| `test_merge.py` | runs that commit together: `[failed]` never beats a publish, `versions.toml` merged by entry |
| `test_concurrency.py` | two runs interleaved at their pushes (publish, failure, refusal, round, register, stats, pages): one entry per version, no `[failed]` or `[refused]` line for a published tag, one answer text per issue, the zips the versions |
| `test_answers.py` | the answers on the issues: once, from `main`, only the comments of the bot, `waiting`, twins, a reopen, a run stopped after its commit |
| `test_archives.py` | the archives: made ahead, the issue for the maintainers, hand-made repositories, empty releases |
| `test_stats.py`, `test_pages.py` | the branches `stats` and `pages` |
| `test_fuzz.py` | random manifests, paths and trees from a fixed seed: only refusals, no path out of the zip, the same bytes |
| `test_workflows.py`, `test_token.py`, `test_api.py` | the workflows, the token in the environment, the reads of the host |
| `test_github.py` | the bot on GitHub: every path of the API it uses, `store = "registry"` and `"archives"`, a registry of a user account, the wait on a rate limit, the workflows without a secret; Forgejo as before |
| `test_readme.py` | the README of a registry: the template's replaced, the owner's never touched, kept by the merge of `update` |
| `test_use.py` | `[use] commands` of `zerla.toml`: the checks and their errors, the default, `config.json`, no command written in the site |
| `test_config.py` | `python tools/registry.py check`: every problem of `zerla.toml` with its key and value, the examples right; the issue `config error` of the round, opened, updated, closed; a file the bot cannot run with |
| `test_access.py` | `[access]` of `zerla.toml`: a register and versions that wait, `members`, `allow`, the label `approved` of an account with triage or write only (both hosts, the teams of Forgejo), what an approval covers, the round |
| `test_live_plan.py` | the scenarios of `live/`, planned without a host |

A test that shows a bug of the bot, not yet fixed, is marked `expectedFailure` with a comment that names the bug.

## On a real host

`live/run.py` runs the scenarios of `live/scenarios/` on a real Forgejo, Gitea or GitHub, with a registry made from
this template and its workflows: it opens issues, pushes tags in a repository of a user, waits for the runs, then
checks the answers, `versions.toml` and the zips (in the archives, or in the releases of the registry with
`store = "registry"`). It is not part of `discover`, and writes on the host: a registry for tests, never the one of
the users.

```
python tests/live/run.py --dry-run              # the plan of every scenario, nothing read or written
python tests/live/run.py two_requests           # one scenario
```

| Variable | What |
|---|---|
| `ZERLA_FORGE_URL` | the host, `https://forge.example` or `https://github.com` |
| `ZERLA_API` | `github` or `forgejo`, only for a host whose address does not say it (GitHub Enterprise Server): `github.com` and `<name>.ghe.com` are GitHub, any other host Forgejo |
| `ZERLA_STORE` | `archives` or `registry`, where the zips are checked; by default `[archives] store` of `zerla.toml` on `main`, else `registry` on GitHub and `archives` elsewhere |
| `ZERLA_REGISTRY` | the registry, `<org>/<repository>` |
| `ZERLA_BOT` | the account of the bot: its comments are the answers |
| `ZERLA_TOKEN_FILES` | `user=path` pairs, separated by `;` on Windows and `:` elsewhere: the file of each user holds its token |
| `ZERLA_LIVE_TIMEOUT` | the seconds a wait lasts at most, 600 by default |

A token is read from its file and never printed; git gets it from `GIT_CONFIG_*` of its own environment, never in an
address or a command line. A scenario is a TOML file: `about`, then `[[step]]` tables run in order, each with `do`:
`repo`, `tag`, `issue` (`as` names it for the steps after), `comment`, `close`, `reopen`, `round` (dispatches
`scan.yml`), `wait` (until the bot answered, and the state), `answer` (lines it holds, lines it does not, each text
once), `versions` (`versions.toml` on `main`, no `[refused]` or `[failed]` line for a published tag), `assets` (one zip
per version). `{run}` is an id of the run, so the names of a scenario are new each time; `{host}`, `{forge}`,
`{registry}`, `{bot}` and `{user.<name>}` (the login of a user of `ZERLA_TOKEN_FILES`) are filled in every string.

On GitHub: a registry made from the template in an organization or a user account, its Actions on, its branch
`pages` served or not (the scenarios do not read the site). Each user of `ZERLA_TOKEN_FILES` has a token of its own
that creates repositories in its account, pushes to them, and opens issues on the registry: a classic token with
`repo` (a fine-grained token reaches the repositories of one owner only, so it fits when the registry is of the same
account). The user that dispatches `round` also writes to the registry (Actions). `admin` is not used on GitHub. `ZERLA_BOT` is `github-actions[bot]` when the registry runs with the token
of the workflow (`store = "registry"` without `ZERLA_BOT_TOKEN`), else the login of the account of the bot:

```
export ZERLA_FORGE_URL=https://github.com ZERLA_REGISTRY=acme/zerla-test ZERLA_BOT='github-actions[bot]'
export ZERLA_TOKEN_FILES=anna=/home/me/tokens/anna:bob=/home/me/tokens/bob
python tests/live/run.py register_publish
```
