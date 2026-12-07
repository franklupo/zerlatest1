<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Corsinvest Srl -->

# How it works

## The flow

```
your repository          tag packages/cli/v0.1.0
      |
      |  an issue "register <name>" / "version <name>", or the round of the tags every 30 minutes
      v
this repository (main)   packages/<name>/package.toml, versions.toml      <- the registry, in git
      |
      |  the bot packs the folder at the tag, checks it, uploads the zip
      v
<name>-archive-001, ...  one release per package, one zip per version      <- the archives (store = "archives")
  or this repository     the same releases in the registry itself          <- store = "registry"
      |
      |  the bot writes the index; every night, the downloads
      v
branch pages             config.json, search.json, index/, downloads/, readme/, policies/, the site
      |
      v
maola deps add maola/pkg/cli          the site; the commands of [use] of zerla.toml; a client (docs/format.md)
```

## The workflows

They are in `.github/workflows/`, the folder GitHub reads; Forgejo and Gitea read it too when they have no folder of
their own. They run on `ubuntu-latest` (on Forgejo and Gitea, register the runner with that label) and take the host
and the repository from the workflow (`github.server_url`, `github.repository`), so the same files run everywhere.
The token is the secret `ZERLA_BOT_TOKEN`, or, without it, the token of the workflow (`github.token`): on GitHub
with `store = "registry"` that is enough, and `permissions:` gives it `contents: write` and `issues: write`
(`update.yml` also `pull-requests: write`).

### The API of the host

The bot speaks the API of the host of the registry. On `github.com`, on `<name>.ghe.com`, and on a GitHub Enterprise
Server named by `api = "github"` in `[registry]`, it is the REST API of GitHub (`api.github.com`, or `/api/v3`),
version `2022-11-28`; anywhere else the API of Forgejo and Gitea (`/api/v1`). What differs:

| What | Forgejo, Gitea | GitHub |
|---|---|---|
| a list | `limit` and `page`, until a page is short | `per_page=100`, then the next page the `Link` header names |
| the zip | a form to `/releases/<id>/assets` | the bytes to the `upload_url` of the release (`uploads.github.com`) |
| a zip read back | `/attachments/<uuid>` | `/releases/assets/<id>` as `application/octet-stream`; the redirect to its storage goes without the token |
| a second zip of one name | taken, then the newer deleted after the upload | refused with 422 `already_exists`: the run reads the other zip, the same files are taken |
| the issues | `type=issues`, `created_by` | the pull requests are dropped from the list, `creator` |
| a label | by id, color `#rrggbb` | by name, color `rrggbb`; a label made meanwhile (422) is read again |
| a reopen | the timeline type `reopen` | the timeline event `reopened` |
| who writes to a repository | the collaborators, else the owner or a team that writes to it | the permission of the collaborator; when GitHub does not show it (the bot does not write to the repository), the owner only |
| the account of the bot | `GET /user` | `GET /user`; with the token of the workflow, `github-actions[bot]` |
| the site of the registry repository | `website` | `homepage` |
| the archives | of the organization | of the organization, or of a user account (`/user/repos`, with the token of that user) |
| a rate limit | not waited | 403 or 429 with `Retry-After`, or `x-ratelimit-remaining` 0 and `x-ratelimit-reset`: the call waits what the host says, at most 300 seconds and 3 times, a write too (GitHub refused it before doing anything); a longer wait fails the call, and the next round tries again |

| Workflow | When | What |
|---|---|---|
| `request.yml` | an issue is opened or reopened, or gets the label `approved` | `register <name>` or `version <name>`: publishes, answers on the issue what this run decided, closes it unless it refused or failed something new; then the site, when `main` changed and no newer request waits to run. Any other issue is for the maintainers: the bot says nothing |
| `scan.yml` | every 30 minutes, a push that changes `zerla.toml`, `archives.toml`, `site/`, `tools/` or `policies/`, or by hand | the round of the tags: first the check of `zerla.toml` (its problems fail the round and are in the issue `config error` for the maintainers, configuration.md, "Checking it"), the requests approved by a maintainer ([access]), then the README of the registry and the website of its repository (below, "The README of the registry"), then every new tag of a registered package becomes a version, at most 10 a package a round, one commit a package; then the site again |
| `stats.yml` | every night at 02:17 UTC, or by hand | the downloads of the day on the branch `stats`, then the index |
| `check.yml` | a push or a pull request that changes `zerla.toml` | `python3 tools/registry.py check zerla.toml`: every problem of the file, with its key and its value, before a round reads it; in Zerla, which has no `zerla.toml`, it ends at once |
| `tests.yml` | a push or a pull request that changes `tools/`, `tests/`, `.github/`, `docs/` or `README.md` | the tests of the bot (`tests/README.md`) on the repository of Zerla; the data commits of a registry never start it, and in a registry, which has a `zerla.toml`, it ends at once and does nothing |

A job fails only when the bot or the host failed: a refusal is an answer, and its job ends well.

On Forgejo and Gitea a schedule is not a clock. The host registers the schedules of the workflows again at every
push to the default branch, with the next time counted from that push, and starts the due ones once a minute. The
commits of the bot are pushes to `main`: a request that pushes in the minute after `:00` or `:30`, before the host
looks, moves the round to the next half hour, and a push can cancel a round that is running (seen: no round at 23:30
with commits of requests at 23:30:06 and 23:30:31; a round cancelled two seconds after it started, by a push). The
group `pages` of `scan.yml` was not the cause there: requests have no group, and nothing of that group was
running. Nothing is lost: the next request writes the site and reads its package, the next round reads every tag.
On GitHub a schedule may start late under load, never because of a push.

### Runs in parallel

On Forgejo a `concurrency:` group without `cancel-in-progress` does not queue runs (seen on the test host, December
2026, before v0.3.12): runs of `scan.yml` and `stats.yml`, both in the group `pages`, ran at the same time, and a run
that joined the group could cancel one that was running. Under load the rounds cancelled each other, and for 40
minutes no round reached its end. Now `scan.yml` has `cancel-in-progress: false` in the group `pages`: a round that
runs goes to its end, and at most one more waits; a newer waiting round takes the place of an older one, which loses
nothing, since every round reads every tag. `stats.yml` has a group of its own, `stats`, with the same rule: a round
waiting in `pages` would otherwise take the place of the downloads of the night; a round and the downloads may run
together, and both write `pages` safely (below). `request.yml` has no group: a request is never dropped nor waits for
a round, and a round never waits for a request. The bot does not count on the groups: every branch it writes is safe
when runs write it together.

| Branch | When two runs write it together |
|---|---|
| `main` | the commit goes on top of `main`, 5 tries. A `register` is rebased and checked again (the same name, a name that starts the other, the same folder). The versions of a package and a change of its `package.toml` are written again over `main` as it is now, entry by entry, never by a rebase that conflicts; the same change made by the other run leaves nothing to commit. A change of `archives.toml` that does not reach `main` is made again by the next round |
| `pages` | pushed only over the commit the run read; the run that loses reads it again and stops when it is written from a `main` that holds its own, 3 tries |
| `stats` | the run that loses reads the downloads and the branch again and writes its totals over it, 5 tries; a total is the larger of the two, so it never goes down; the same totals leave nothing to write, and the run ends well |
| `zerla-<tag>` (`update.yml`) | the same merge pushed again; a pull request already opened by the other run is taken, and the run ends well |

A round cancelled anyway (a host that ignores `cancel-in-progress`, a push, by hand) loses nothing: the next one reads
every tag, and reconciles every request at its start.

## What a registry holds

| Where | What |
|---|---|
| `zerla.toml` | the configuration: the only file to write |
| `README.md` | the README of the registry: written by the round from `zerla.toml` while it is the one of Zerla, then the registry's own (below) |
| `packages/<name>/package.toml` | the name, its repository (renamed, the bot writes the new address: it follows the id), the id the host gives it, its folder, its owner (the owner of the repository: the round writes it when it differs), the archive of its zips |
| `packages/<name>/versions.toml` | every version: tag, commit, `hash`, the zip and its `sha256`, date, dependencies, whether its README shows; the tags refused, with their commit, reason and the dependency they wait for; the tags failed, with their reason and tries |
| `archives.toml` | the archives that take nothing more |
| `reserved.toml` | the names nobody registers, with a reason and a date: written by the maintainers, optional (below) |
| `tools/registry.py` | the bot (until `maola registry` exists) |
| `tools/manifest.py` | the manifest of a package, `[manifest]` of `zerla.toml`: read by the bot, the standard library only |
| `tools/config.py` | what each key of `zerla.toml` may be: the checks of the round and of `python tools/registry.py check` |
| `site/` | the page, which reads only the JSON of the index |
| `policies/` | security, usage and privacy of the registry: texts of Zerla to start from, the registry's own once edited |

| Branch | What | History |
|---|---|---|
| `main` | the registry and the bot | yes |
| `stats` | the downloads per day, the last 90 days | yes: a commit a night |
| `pages` | what the site and a client (`maola`) read, [format](format.md) | no: written again every time |

### The README of the registry

A registry made from Zerla starts with the README of Zerla, about Zerla. At the start of each round the bot reads
`README.md` of `main`: when it is missing, or its sha256 with LF line ends is one of `TEMPLATE_READMES` of
`tools/registry.py` (the README of every released version of Zerla, byte for byte), the bot writes the README of the
registry from `zerla.toml` and pushes it to `main` as its own commit: the title of `[site]` (or `name`), the
`tagline`, "A registry of packages for" the `language` of `[registry]` (Maola by default), the link to `pages`, how
to publish (the site and `docs/publish.md`, naming the `file` of `[manifest]`), how to use it (the commands of
`[use]`, `<name>` and `<version>` for the package, and the `[registries]` of `maola` when a command is of `maola`),
`Run by` the owner of `[site]` when it has a name, and `Made with Zerla
<version>` linking `[update] from` (`https://github.com/maola-lang/zerla` by default). Every version is listed, not
only the one the registry runs: the first merge of Zerla with `--allow-unrelated-histories` keeps the README the
registry was made from. Any other README is the owner's: the bot never writes it again, the generated one too, so a
change of `zerla.toml` later does not reach it. A push that `main` refuses leaves it to the next round. A version of
Zerla that changes its `README.md` adds the hash to the list (`tests/test_readme.py` checks it).

`update.yml` never brings the README of Zerla back: `.gitattributes` has `README.md merge=ours`, and `update` adds the
line when it is missing and sets the driver (`merge.ours.driver true`) before it merges. A README the registry never
changed is not in conflict, and takes the README of the new version, which the next round replaces.

The same round sets the website of the repository (`website` on Forgejo and Gitea, `homepage` on GitHub, with
`PATCH /repos/<owner>/<registry>`) to `pages` when it differs, and its description to the `tagline` when it is empty.
A 403 or a 404 (a token that may not change the repository, as the token of a workflow on GitHub) is said in the log,
and the round goes on; any other failure is an error of the round, after its work.

### Reserved names

`reserved.toml`, at the root next to `archives.toml`, lists the names that cannot be registered: a package the
maintainers removed (policies/usage.md), or a name kept for another reason. The maintainers write it by hand; the bot
reads it at every `register`, and a registry with no `reserved.toml` reserves nothing. A `register` of a reserved name,
of a name that starts with it, or of the start of it, is refused with `<reserved name> is reserved: <reason>`. A
reserved name already registered stays registered: to remove a package, a maintainer removes its folder of
`packages/` and reserves its name in the same commit.

```toml
# The names nobody registers: removed by the maintainers, or kept.
[names."acme.example/evil"]
reason = "removed for malicious code"
date = 2026-12-04

[names."forge.acme.example/mario/db"]
reason = "removed at the request of its owner"
date = 2026-11-20
```

`reason` is said in the refusal; `date` is for the maintainers. A file that TOML cannot read fails the `register`, and
the maintainers see it: it never lets a name through.

## What a zip holds

The files git tracks in the folder of the package at the commit of the tag, with their paths from that folder: no
folder named `_test_`, and no folder with its own manifest (`maola.toml`, or `file` of `[manifest]`), at any depth,
nor anything inside it. Such a folder is another package, as in Cargo, with its own name and tags. The rules of the paths are in docs/publish.md, "What is
packed"; a refusal lists every problem of the files at once.

## The archives

Where the zips go is `store` of `[archives]` in `zerla.toml`. With `"registry"`, the default on GitHub, they are
releases of the registry repository itself: one repository, never full nor closed, no archive to make and no issue
for the maintainers; the limits of `[archives]` and `archives.toml` do not apply, and a release of a package holds at
most 1000 zips (a 1001st version is an error of the job: the registry moves to `"archives"`). A release of a package
is never marked `Latest` (`make_latest = false`), and the downloads count only the releases of packages. With
`"archives"`, the default on Forgejo and Gitea, they are the repositories `<name>-archive-NNN`, as below. The rest
of this section holds for both.

A release per package, its name with `+` for `/` (`maola+pkg+cli`), a file per version (`0.1.0.zip`). A new package
goes to the last open archive; a package keeps its archive until that archive closes, then goes on in the last one.
An archive closes when its zips would pass `max_size_mb`, when a maintainer writes it in `archives.toml`, or when it is
archived on the host (read-only: its `archived` in the list of the repositories, or read again when the host refuses
a release, Forgejo with a 500): it takes nothing more, at once, with no reading again, and its packages go on in the
last archive, or wait for the next one as for a full archive. When the
host refuses a zip, the job fails and a maintainer reads why. `maola.lock` keeps the hash of a version, never its
address, so the zips can move and no project breaks.

The next archive is made before it is needed: when the open archive (the newest that holds releases) passes 80% of
`max_packages` or of `max_size_mb`, the bot creates `<name>-archive-NNN`, its number after the highest. An empty
archive after the open one is a spare: a new package goes there once the open one takes no more. The permission to
create repositories is optional. When the host refuses it (401, 403), the bot opens one issue for the maintainers,
`needs <name>-archive-NNN`, labelled `archive needed` and marked in its body; it mentions `maintainers` of
`[registry]`, is updated with a comment when what it says changes (said once, also by two runs together), and the round closes it once the repository
exists (docs/setup.md, "The archives by hand"). Any other error of the host on a create is an error of the job, as
before. A repository with the name of an archive is used only when it holds a README at most (`LICENSE` and
`.gitignore` too), on branch `main`, or only releases of Zerla; anything else under that name is named in the issue
and never written to, and the bot asks for the next number.

When the open archive is full and the next one does not exist, a version that needs it waits: nothing is written for
its tag, it counts no try and fails no job. Its request gets the label `waiting` and one answer, `waiting: this
request will go on by itself, nothing to do`: the author learns nothing of archives. The round after the repository
appears publishes it, closes the request with `published`, and takes the label off.

Runs of the same new package create its release together: the host takes one and answers the others with an error
(Forgejo a 500, GitHub a 422). Every run that gets an error reads the release again by its tag, with pauses of 1, 2,
4, 8 and 16 seconds, 60 seconds at most in all, and goes on with it; only a release still missing fails the run. A
tag names one release on every host (Forgejo and Gitea keep one release per tag, GitHub refuses a second), so two
releases of one package never exist; two zips of one version in it are handled after the upload: the older stays.
On GitHub a second zip of one name is refused with 422: the run reads the zip of the other, takes it when it holds
the same files, and fails when it does not; a zip the other left half uploaded is deleted, and the next round
uploads it again.

A release with no zip is never left behind. When the upload of a zip fails (the host timed out, or refused it), the
run deletes the release it made itself for it, unless a zip reached it meanwhile. Before it makes a release, a run
looks for a release of the package in every archive: an empty one in the archive chosen is taken, an empty one in any
other archive is deleted. An empty release does not count toward `max_packages`: an archive holds as many packages as
it has releases with a zip.

## The downloads

The host counts them (`download_count` of every zip); `stats.yml` writes the difference with the night before. The
site never asks the host: it reads files already on `pages`. Two runs that push `stats` together: the one rejected
reads the downloads and the branch again and writes its totals over it, as a second run of the day does, 5 times at
most. A total is the larger of the branch and the read, so it never goes down and a download is never counted twice;
when the other run wrote the same totals, nothing is left to write and the run ends well, with a note in its log.

## The site

`site/` is a single page that reads only the JSON of `pages`: `config.json`, `search.json`, `index/<name>.json`,
`downloads/<name>.json`, `readme/<name>.md`, `policies/<name>.md`. It never asks the host, so it is a static site anywhere.
`readme/<name>.json` says which version `readme/<name>.md` is of: an index that finds the README of an older version
reads the one of the latest. The commit of `pages` names the commit of `main` it is written from, and a run that
started from an older `main` does not write over it.
The install box of a package shows the commands of `[use] commands` of `zerla.toml`, which `config.json` carries
raw in `use`: the page fills `{name}` and `{version}` with the package and the version shown, `{pages}` and
`{registry}` with `pages` and `name` of the registry, in one pass. The site writes no command of its own.
The owner of a package on the page is the owner of its repository. `used_by` of a package lists the packages whose
latest version depends on it: the highest stable version not yanked, else the highest not yanked, by SemVer
precedence; an older version of them does not count. A name registered with no version yet is not in `search.json`
(its `registered` lists it): `index/<name>.json` has no versions, and its page says it is registered, with no
version yet.
The README of a version not on `pages` is read by the page from the host: on GitHub from `raw.githubusercontent.com`
at the commit, which allows other origins; on Forgejo and Gitea through `/forge/` of the pages host (docs/setup.md).
Its script is `site/app.js`, a file and not a script inside the page, so a Content-Security-Policy of `script-src 'self'`
holds (docs/setup.md).

## A request

The workflow gives the bot only the number of the issue. The bot reads its title, body and author from the API,
as they are when the run starts: an edit made before the run is what it reads, and a NUL byte is dropped (in the
environment of the job it would stop the job before the bot starts).

A `version <name>` request, or the scan after a `register`, reads the new tags, the tags that moved, and every
refused and failed tag of its package again. It answers what changed: refused for the first time or for another
reason, failed, and `published` for every version of its package that `main` owes it (below, "The answers come from
`main`"), whoever published it. With nothing of these it says nothing new, lists the refusals that stand, and closes.
It stays open only when this run refused or failed something; a version published later, by a request or the round,
closes it, and the bot says `published` once on each request. A `register` closes this way only when the bot took it (its
answer says `registered <name>:`): a `register` the bot refused stays as it is, and of two registers of one name
opened together, the one that lost the name is answered by its own run, `<name> is already registered by #<number>`,
and closed: never by the `published` of the other. Any `register` refused this way is closed. The commit of a register names its issue, `Register <name> (#<number>)`:
the refusal reads it from `main`. A `register` that took its name, reopened, reads its tags as a `version` request. Right before an answer the bot reads the issue again: closed by another run meanwhile, it
says nothing; the same text is never said twice. Two runs that answer in the same second both look before either
posts: after its post each reads the comments again, and the one whose comment has the same text as an older comment
of the bot deletes its own, so the oldest stays. What the bot has said is read only from its own comments: a line
`published ...` or `error: ...` written by anyone else is never taken for an answer of the bot. An error of the host while it closes another issue is written in
the log, and the request goes on.

### The answers come from `main`

What a request is told is read from `main` and from the comments of the bot on the issue, never from what one run
saw: the `published` lines of a request are the versions of its package that are on `main` now and were not on `main`
when the issue was opened (the last commit of `main` before its `created_at`), minus the `published` lines the bot
already wrote on that issue. A request labelled `waiting` is owed the tags refused since then too. So a run that read
`main` after another run published (its clone held the versions already), a run that was cancelled before it
answered, and a round that published the versions of an open request all end the same way: the request is told once.

Every round reconciles: at its start and again at its end, every open request, and every closed request still
labelled `waiting` (closed by its author while it waited), gets what `main` owes it. A request is closed once
everything it asked is answered, published or, waiting, refused; a closed one is told, stays closed, and loses the
label. A request reconciles the other open requests of its package, and of the packages that waited for it, at its end.
A run, or a round, that read more than 10 new tags of a package publishes the lowest 10 and says `<N> more tags of
<name> wait for the next round of the tags` on every request of that package it tells: its own, and the ones it
reconciles. The requests of one burst read the same.

### What a cancelled run leaves, and who repairs it

| Cancelled | Left | Repaired by |
|---|---|---|
| a request, before its commit | nothing on `main`; the request has no answer | the next round publishes the tags, and its reconciliation answers the request `published`; a request with nothing to publish stays open until a version is published or its author reopens it |
| a `register`, after its commit `Register <name> (#<number>)` and before its answer | the name on `main`, no answer (seen: #348) | the first round 15 minutes after the commit: it reads the tags, as the run would have. It answers `registered <name>: <repository> <directory>` with what `main` owes, and closes it unless a tag is refused; a tag not on `main` yet leaves it open, labelled `waiting`, with `waiting: this request will go on by itself, nothing to do`, and the round that publishes the tag tells it. Tags it cannot read now: the next round repairs it |
| a request, after its commit and before its answer | its versions on `main`, no answer | the next round: the versions are owed, the request is told and closed |
| a round, half way | the packages it committed; the requests not told | the next round, at its start |
| any run, after a release was made and before its zip went up | an empty release | the run deletes it when the upload fails; else the next upload of the package deletes it ("The archives") |

A `register` answers `registered <name>: <repository> <directory>`, then its tags. A refusal of the manifest lists
every problem, each with the file and the path of its field. A request whose registered folder is no longer on the default branch says so: the tags of another
folder are not read, a maintainer moves the package (docs/publish.md).

The round reads a refused tag again only when it moves to another commit, or, refused because a dependency was not
published yet, once that dependency is: `app 1.0.0` and `lib 1.0.0` tagged together, `app` read first, are both
published in the same run. A failed tag is read again by every round. A tag whose repository cannot be read (the
fetch, the tag, its files) 3 times at the same commit becomes a refusal; a failure of the host or of the registry
(the API, an upload, a full archive) never does, and waits for the next round. A version that waits for a new
archive is not a failure: its request is labelled `waiting` ("The archives"). A package whose repository cannot be
read now (deleted, or moved to another owner) is not refused either: its request answers why, gets the label
`waiting`, and the round that reads the repository again closes it with what it published or refused (a refused one:
the author fixes the tag and reopens the request). The first word of the title is read in any case: `VERSION <name>`
is a request.

A tag moved after its version was published is ignored, since a version never changes; the answer of a request says
so.

Runs of the same package that commit together never lose a publish. When `main` moved while a run pushed, the run
takes `versions.toml` of the package as it is on `main` now and writes what it decided over it, entry by entry, not
by lines of text, then commits again:

- a version already on `main` stays as it is: a version never changes;
- a published version wins over a `[refused]` or `[failed]` entry of its tag, of this run or another: that entry goes;
- a version published by this run also removes a `[refused]` entry of another tag at its commit: the same files are
  published (a package whose folder moved, published as `json/v0.1.0` where `v0.1.0` was refused);
- a refusal or a failure of this run is written only for a tag whose version is not on `main`; a failure is not
  written over a refusal of the same commit, nor over a failure of the same commit with more tries.

So a `[failed]` line of a run that failed (the host answered 500 to its upload) never drops the publish of a run of
the same version that pushes after it. Each request gets one answer: the run that published says `published`; a run
that failed a version that is on `main` by the time it answers says `published` too, never `failed` and then
`published`, and its job ends well. A run that answers before the other publishes says `failed`; the publish closes
its request later with `published`, as for any version published after a failure.

A request writes the site only when `main` changed since `pages` was written, and no newer request is still to run:
that one writes it at its end, so a burst of issues writes the site once. The round writes it every 30 minutes in any
case. The push of `pages` replaces it only if it is still the commit the run read: two runs that write it together,
the second reads it again and stops quietly when it is written from a `main` that holds its own, else writes over it,
at most 3 times. A host that does not answer in time while the site is written is not a failure: a read of the API
is asked twice, and then the next request or round writes the site. Every read of the host (a GET of the API, the bytes
of a zip) that times out or gets a 5xx is asked once more, after a pause of 5 seconds; a write is never sent twice.
A round whose check of the archives times out twice writes a note in its log and goes on: the next round checks them
again, and the job does not fail for it. A README on `pages` stays only for a package
still registered, with a version. A request of a user who has 5 open requests (`register` and `version`, those waiting for an approval too) older than it, by number, is closed with
`too many open requests`: in a burst the newest are closed, whatever the order the runs take. Close the ones no
longer needed, then reopen it. A reopened request runs again as a new one, once per reopen: its answer is said again
even when it is the one of before (the same text is never said twice since the reopen).
A run never closes a request reopened after it started (or after the reopen that started it): right before it
closes, it reads the timeline of the issue, and a newer reopen leaves the issue open, with its answer said. The run of
that reopen answers what `main` owes then and closes it; an older run, queued while a tag was pushed and the issue
reopened, would otherwise close it without the new version, and the run of the reopen would find it closed and stop.
The round follows the same rule.

### The approval of the maintainers

With `[access]` of `zerla.toml` (configuration.md), a `register`, or a version, of an owner not in `allow` waits for
a maintainer. The `register` runs its checks first and writes nothing; a version is not read nor packed. The request
gets the label `waiting`, one answer that lists what waits (`waits for approval: <name> <version> (commit <12>)` for a
version) and ends with `waiting for the approval of the maintainers: ...`, and one comment, not fenced, that mentions
`maintainers` of `[registry]`. A run again (a reopen, a label, the round) says nothing it said before.

The label `approved` starts `request.yml` (its `if` drops every other label). The run reads the timeline of the issue:
the last time the label was put, and by whom; then the permission of that account on the registry repository, from
the host. Triage or write counts, the label of anyone else is taken off, and a permission the host does not show
counts at a later run, the label kept. The approval covers the `register`, and the versions the bot listed on the issue
in comments made before the label was put, each at its commit: those are published, as by a request of an owner in
`allow`; a version listed later waits for the label to be put again. Every round runs each open request that waits
and has the label, so a run that failed or was cancelled is repaired. A maintainer refuses by closing the request.
The round publishes no version that waits by itself: it is listed only on a request. Requests that wait count toward
the 5 open requests of a user.

A name under a domain is proven from the internet only: a domain ending in `.internal`, `.local`, `.localhost`,
`.lan` or `.home.arpa`, or with an address that is not public (private, loopback, link-local), is refused, unless
`[owners]` of `zerla.toml` lists it. The bot connects to the address it checked, and follows no redirect of
`/.well-known/maola`. Two versions that differ only in case, or in `.` and `-` (`1.0.0-RC1` and `1.0.0-rc1`), are one version on the
page: the second is refused.

| A tag | Is |
|---|---|
| `v` and a strict SemVer 2.0 version (`v1.2.0`, `v1.0.0-RC1`) | read |
| `v` and a digit, not SemVer (`v01.0.0`, `v1.0.0+build.1`, `v0.4.0-.a`) | refused, with the reason |
| any other (`vendor`, `latest`) | not a version: ignored |
| on a blob or a tree | refused: the tag points to a blob, not a commit |
