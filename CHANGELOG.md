<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Corsinvest Srl -->

# Changelog

## v0.3.16

- `python tools/registry.py check [path]` checks `zerla.toml` alone, every table and key (`[registry]`, `[manifest]`, `[packages]`, `[owners]`, `[archives]`, `[site]`, `[use]`, `[update]`, `[access]`): it prints every problem with its key and its value and ends with 1 on any; no network, no token, no workflow. The checks are in `tools/config.py` (docs/configuration.md, "Checking it").
- `check.yml` runs the check on every pull request and push that changes `zerla.toml`, in a registry only, on GitHub, Forgejo and Gitea alike, with the token of the workflow.
- The round checks `zerla.toml` first. Every problem is an error of the round, as before, and the bot opens one issue for the maintainers, `zerla.toml has errors`, labelled `config error`, with the problems and a mention of `maintainers`; it updates it when the problems change, and closes it once the file is right. A `zerla.toml` the bot cannot run with (not TOML, `[registry]` without a right `name` or `pages`, an unknown `api` or `store`) no longer stops the bot at its import: the round opens the issue, and every command fails with the problems.
- `[access]` of `zerla.toml`: `register` (`open`, `approval`, `members`), `versions` (`open`, `approval`) and `allow`, the owners that never wait (`"acme.example"`, `"github.com/anna"`). The defaults, open and open, change nothing. A request that waits is labelled `waiting`, answered once (`waiting for the approval of the maintainers`), and mentions the maintainers once; `members` refuses a `register` of an owner not in `allow`. A wrong `[access]` is an error of the round, and everything waits (docs/configuration.md, "`[access]`").
- Who approves: whoever has triage or write on the registry repository. The label `approved` counts only when the account that put it, read from the timeline of the issue (GitHub `labeled` and its `actor`, Forgejo and Gitea the label event and its user), has that permission, read from the host; the label of anyone else is taken off, and a permission the host does not show counts at a later run. `maintainers` of `[registry]` grants nothing. A maintainer refuses by closing the request.
- An approval covers the `register` and the versions the bot listed on the issue before the label was put (`waits for approval: <name> <version> (commit <12>)`), each at its commit; a tag pushed after it, or moved, waits for the label again. No try is counted while a version waits, and the round publishes no version that waits by itself. `request.yml` runs on `labeled`, for `approved` only, and every round runs again the open requests that wait and have the label. Requests that wait count toward the 5 open requests of a user.

## v0.3.15

- Zerla is not tied to the manifest of Maola. `[manifest]` of `zerla.toml` names the file that makes a folder a package (`file`, also the boundary of a nested package), its `format` (`toml` or `json`, by default from the extension) and, in `[manifest.fields]`, the dotted path of each field the bot reads: `name`, `version`, `maola_version`, `description`, `license`, `keywords`, `authors`, `company`, `homepage`, `documentation`, `issues`, `repository`, `publish`, `dependencies`, `dev_dependencies`, `c_dependencies`, `targets`, `tools`, `dev_tools`, `patch`. Without `[manifest]`, `maola.toml` as before: an existing registry changes nothing. Only a mapping, read with the standard library (`tools/manifest.py`), no code of the registry (docs/configuration.md, "`[manifest]`").
- The checks are the same for every file (types, SPDX, https addresses, invisible characters, NFC), and an answer names the file and the path of the field in it: `` `repository.url` in package.json is not an https:// address ``. A path not in a manifest is a field it does not have; a value on the path that is not a table is a refusal.
- `repository` of the manifest (`package.repository` in `maola.toml`) is read: an https address, kept with the version in `versions.toml` and in `index/<name>.json`. A `maola.toml` whose `repository` is not an https address is now refused.
- A wrong `[manifest]` is an error of the round that names the key; no version is published until it is fixed, the tags wait and nothing is refused.
- `language` of `[registry]`, `{ name, url }`, Maola by default: the README of the registry says "A registry of packages for" it, and the site names it (the default heading, the footer, the version of the language a package needs). `config.json` carries `language` and `manifest` (`file`, `format`, `fields`); the page shows only the fields the manifest has, names its file, and the line for `[dependencies]` only for `maola.toml`.
- `examples/`: the `zerla.toml` of a registry of Maola (the default written out), of Cargo crates and of npm packages, each tested with a register and a publish on the fake host.
- docs/format.md: the public JSON of a registry, every key of `config.json`, `search.json`, `index/<name>.json`, `downloads/` and `readme/`, how a client resolves a name, downloads a zip and checks its sha256 and its hash.

## v0.3.14

- The commands that add a package are written in `[use] commands` of `zerla.toml`, one to ten, each a `label` and a `run` with the placeholders `{name}`, `{version}`, `{pages}` and `{registry}`: a registry is not tied to the command of Maola. Without `[use]`, `maola deps add {name}`, as before. A wrong `[use]` (another shape, an empty text, more lines, another `{...}`, a control or invisible character) is an error of the round that names the key and the value, and the default takes its place (docs/configuration.md, "`[use]`").
- `config.json` carries the commands, with their placeholders, in `use`, and `pages` in `registry`. The page of a package shows each command filled with the name and the version shown, each with its copy button, where it showed `maola deps add`; the site writes no command of its own.
- The README of a registry lists the commands in "Use it", `<name>` and `<version>` for the package, `pages` and the name of the registry filled in; the `[registries]` of `maola` only when a command starts with `maola ` (docs/how-it-works.md, "The README of the registry").
- `tests.yml` also runs for a change of `site/`: `tests/test_use.py` checks that the site writes no command of its own (tests/README.md).

## v0.3.13

- The round writes the `README.md` of the registry from `zerla.toml`: the title of `[site]` (or `name`), the `tagline`, the link to `pages`, how to publish (the site and `docs/publish.md`), how to use it from Maola (`[registries]` and `maola deps add`), the owner of `[site]` when set, and `Made with Zerla <version>` linking `[update] from`. It does so only while `README.md` is missing or still the README of a released version of Zerla, byte for byte with LF line ends (`TEMPLATE_READMES` of `tools/registry.py`, the sha256 of each); a README the owner changed, the generated one too, is never written again. A registry made from the template kept the README of Zerla, with no link to its own site (docs/how-it-works.md, "The README of the registry").
- `update.yml` never brings the README of Zerla back over the README of the registry: `README.md merge=ours` of `.gitattributes`, which `update` adds when it is missing (docs/update.md).
- The round sets the website of the registry repository (`website` on Forgejo and Gitea, `homepage` on GitHub) to `pages` when it differs, and its description to the `tagline` when it is empty. A 403 or a 404 is said in the log and the round goes on: the token of a workflow on GitHub may not change the repository, and the website is written by hand there (docs/setup.md).
- `tests.yml` also runs for a change of `README.md`: `tests/test_readme.py` checks that its hash is listed (tests/README.md).

## v0.3.12

- The bot speaks the REST API of GitHub, chosen from the host of the registry: `github.com` and `<name>.ghe.com`, or a GitHub Enterprise Server with `api = "github"` in `[registry]` of `zerla.toml`. Forgejo and Gitea keep `/api/v1` and every call as before. On GitHub: the headers of its API (`Bearer`, `application/vnd.github+json`, `X-GitHub-Api-Version: 2022-11-28`), lists by `per_page` and the `Link` header, the zips to the `upload_url` of a release as bytes and read back by the id of the asset, a 422 `already_exists` for a zip, a release or a label taken by another run read again, the pull requests left out of the issues, labels by name, a reopen from the event `reopened`, the permission of a collaborator instead of teams, a registry of a user account (`/user/repos`), and `github-actions[bot]` as the bot when the token is the one of the workflow (docs/how-it-works.md, "The API of the host").
- A rate limit of GitHub (403 or 429 with `Retry-After`, or `x-ratelimit-remaining` 0 and `x-ratelimit-reset`) is waited, at most 300 seconds and 3 times a call, then the call fails with the time still to wait and the next round goes on.
- `store` in `[archives]` of `zerla.toml`: `"registry"` keeps the zips in the releases of the registry repository, so on GitHub the token of the workflow is enough and no archive repository nor issue for the maintainers is made; `"archives"` is the way of before, `<name>-archive-NNN`. The default is `"registry"` on GitHub and `"archives"` on Forgejo and Gitea, so a registry there changes nothing (docs/configuration.md).
- The workflows take `${{ secrets.ZERLA_BOT_TOKEN || github.token }}` and ask for `contents: write` and `issues: write` (`update.yml` also `pull-requests: write`): a registry on GitHub with `store = "registry"` runs with no secret. docs/setup.md says the fine-grained token of `store = "archives"`, its exact permissions, Pages from the branch `pages`, and a user account or an organization.
- On GitHub the page reads the README of a version from `raw.githubusercontent.com`, its link goes to `/tree/<commit>/`.
- A `register` repaired by the round (its run cancelled after its commit) reads the tags of its package, as its run would have: a tag not published yet leaves the request open with the label `waiting`, and the round that publishes it tells it. It was closed with `no new tag c/v<version> to read yet` while `c/v0.1.0` existed, and never told of the publish (docs/how-it-works.md).
- A run, or a round, does not close a request reopened after it started: right before the close it reads the timeline of the issue, and leaves it open to the run of the reopen. An older queued run answered without the version just tagged and closed the issue, and the run of the reopen found it closed and stopped (docs/how-it-works.md, "A request").
- No answer quotes a control or invisible character of the text of the author, from the title or the body of the request too: it shows `?`, as for the values of `maola.toml`. A U+200B inside a name in the title was echoed in `is not a name of the registry` (docs/publish.md).
- A refusal for control or invisible characters names every distinct one of the field, at most 5 then `and N more`, not the first only: one fix removes them all (docs/publish.md).
- The note `<N> more tags of <name> wait for the next round of the tags` is said on every request of the package the run tells, also the ones it reconciles and closes, not on its own request only: the requests of one burst read the same (docs/how-it-works.md).
- An archive archived on the host takes nothing more, as a full one: its `archived` is read from the list of the repositories, and again when the host refuses a release (Forgejo answers 500, not 403). Its packages go on in the last archive, or wait for the next one and the issue for the maintainers says it is archived. The bot no longer reads the release again for 60 seconds and fails (docs/how-it-works.md, "The archives").
- An address of `maola.toml` whose host is not ASCII is refused with the punycode to write (`bücher.example`, `xn--bcher-kva.example`; a U+FF0E dot), and an address whose host is an IP address, IPv4 or IPv6 (`https://127.0.0.1/`, `https://[::1]:8443/x`), is refused (docs/publish.md).
- Every string of `maola.toml` (the description, the keywords, the names of the authors and of `company`, the others too) is read in Unicode NFC before the checks and in what is stored; a combining mark is not refused (docs/publish.md).
- `tests.yml` runs only for a push or a pull request that changes `tools/`, `tests/`, `.github/` or `docs/`, what the tests read: the data commits of a registry no longer start it at each one and fill the queue of the runner. In a registry it still ends at once (tests/README.md).
- `scan.yml` has `cancel-in-progress: false` in the group `pages`: a running round goes to its end, and at most one more waits. Under load the rounds cancelled each other, and for 40 minutes no round reached its end. `stats.yml` moves to a group of its own, `stats`, so a waiting round never takes the place of the downloads of the night; requests keep no group (docs/how-it-works.md, "Runs in parallel").
- `tests/test_github.py` and the GitHub flavour of the fake host; `tests/live/run.py` runs its scenarios on `github.com` too (tests/README.md).

## v0.3.11

- The secret of the bot is `ZERLA_BOT_TOKEN`, the token of the bot of Zerla, no longer `REGISTRY_TOKEN`. A registry adds the secret with the new name before it takes this version, and removes the old one after (docs/setup.md).

## v0.3.10

- A tag belongs to the package whose folder is its longest prefix: the package at the root reads only `v<version>`, a package in a folder only `<folder>/v<version>`. `v2/v1.0.0` (a tag of the folder `v2`) is no longer refused as a version of the root, nor `a/v1/v1.0.0` as a version of `a` (docs/publish.md).
- A number of a version compares by its length and its text, never through `int()`: a tag with a number of more than 4300 digits no longer stops the round of every package. A version with a number of more than 20 digits (MAJOR, MINOR, PATCH or a numeric pre-release identifier) is refused, with its reason (docs/publish.md).
- An address of `maola.toml` that cannot be parsed (a bracket not closed, `https://[`) is refused as the other bad addresses, listed with the other problems of the manifest, no longer a failure of the host tried again every round.
- `stats` reads the downloads again at each try, and a total is the larger of the branch and the read: a run rejected at its push no longer writes older totals over newer ones, and no download is counted twice (docs/how-it-works.md).
- `.github/workflows/tests.yml` runs the tests of the bot on each push and pull request of Zerla, with `python3` and git only; in a registry, which has a `zerla.toml`, it ends at once (tests/README.md).

## v0.3.9

- A request is told what `main` owes it, not what its run saw: the versions of its package published on `main` since the issue was opened and not yet said by the bot on it. Every round reconciles every open request, and every closed request still labelled `waiting` (told, label off), at its start and at its end; a `register` whose commit `Register <name> (#<number>)` is on `main` with no answer of the bot for 15 minutes gets the answer of its cancelled run. A request no longer says `nothing new` when its clone already held the versions another run published for it, and no request stays open with no answer after a cancelled run (docs/how-it-works.md, "The answers come from `main`").
- Two runs that post the same answer in the same second (#355, #421, #429) keep one: after its post a run reads the comments of the bot again, and deletes its own when an older comment of the bot has the same text. The oldest stays, whatever the order of the runs.
- No empty release is left in an archive: a run deletes the release it made when the upload of its zip fails, unless a zip reached it, and before it makes a release it takes an empty release of the package in the archive chosen and deletes one in any other archive (da_b6 left one in archive 006 and was published in 007). An empty release does not count toward `max_packages`.
- A control or invisible character in any string of `maola.toml` is refused, with the field and the character as U+XXXX, listed with the other problems of the manifest: controls (tab too), the format characters of Unicode (Cf: the bidi controls U+202A-202E, U+2066-2069, U+200E, U+200F, U+061C, the zero width space U+200B, U+FEFF and the others) and the line and paragraph separators. The joiners U+200C and U+200D (Persian, Indic scripts, emoji sequences) pass everywhere, and a newline only in `description` (a CRLF kept as LF), in the fields of `[package]`, keywords, authors, `company`, URLs, `license`, the names, versions and licenses of `[c-dependencies]`, the dependencies and `[tools]`. An answer never quotes such a character: it shows `?` (docs/publish.md).
- The token of the bot is in no command line: the workflows and the bot give it to git through the environment, `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_<n>` and `GIT_CONFIG_VALUE_<n>` with `http.<host>/.extraHeader` for the host of the registry only, never as an address with credentials (`git clone`, `ls-remote`, `fetch`, `push` of `main`, `stats` and `pages`, the branch of `update`). The address of `origin` holds no token, and an error of git still shows `***` for it (docs/setup.md).
- A read of the host that times out (the 60 seconds of the bot, or a socket timeout inside urllib) or gets a 5xx is asked once more after a pause of 5 seconds, the bytes of a zip too; a write is never sent twice. A timeout of the check of the archives in a round is a note in the log, not an error of the job: the round goes on and the next one checks again (runs 530 and 591 failed on it).
- Small: a path with a control character is quoted with backticks like the other paths, the character shown as U+FFFD and named (`U+0007`), never as a Python `'ab'`. A `register` refused as `<name> is already registered by #<number>` is closed. A version published by a run removes a `[refused]` entry of another tag at the same commit, not only of its own tag (jsonx kept `[refused."v0.1.0"]` at the commit published as `json/v0.1.0`).

## v0.3.8

- A `register` of a repository of a user, not of an organization, no longer fails the bot: Forgejo and Gitea answer 405 to its teams, read as no teams, and only its owner may register it; another account gets the refusal `<user> is not the owner of <repository> nor in a team that writes to it`.
- `request.yml` passes only the number of the issue: the bot reads its title, body and author from the API, as they are when the run starts, and drops a NUL byte. A body with a NUL byte no longer stops the job before the bot starts, and a title or body edited before the run is the one read, not the one of the opening event.
- The limit of 5 open requests counts only the open requests of the user older than this one (a lower number): in a burst the newest are closed, the same whatever the order of the runs, and no longer every one. `request.yml` runs on `reopened` too: a reopened request runs again as a new one, once per reopen, and its answer is said again even when it is the one of before. The refusal says `reopen this one`.
- The checks of the files of a version (paths, links, submodules, two paths that are one file, the weight unpacked) list every problem in one refusal, the first 10 then how many more, not the first only; every path is from the folder of the package, a link or a submodule too.
- `license` of `maola.toml` must be an SPDX expression, as docs/publish.md said: ids of a short copy of the SPDX License List kept in the bot (`SPDX_IDS`, `SPDX_EXCEPTIONS`), `AND`, `OR`, `WITH`, `+`, parentheses, and `LicenseRef-<name>` for any other license. `homepage`, `documentation`, `issues` and `company.url` must be `https://` addresses; `http://` only for the host of the registry when it is served over `http://`. These problems are listed with every other problem of the manifest.
- The zip of a version leaves out every subfolder that has its own `maola.toml`, at any depth, with everything inside it, as Cargo does: it is another package. A package at the root of a repository no longer carries the packages of its subfolders. The zips published before stay as they are.
- The bot reads only its own comments to know what it said: the dedup of an answer, and the closing of the open requests of a published package. A `published ...` or `error: ...` line written by another user no longer silences an answer or keeps a request open.
- The `updated:` comment on the issue for the maintainers goes through the dedup of the answers: two runs that update the issue together say it once (the issue got the same text twice). The same note is said again only after another comment of the bot.
- Two registers of one name opened together: the one that loses answers `<name> is already registered by #<number>`, read from the commit of the winner, now `Register <name> (#<number>)`. The `published` of the winner no longer closes it in silence: a register is closed by a version only when the bot took it (its answer says `registered <name>:`). A register that took its name, reopened, reads its tags as a version request instead of refusing itself.
- A request that finds nothing new reads `main` again before it says so: the versions of its package published since the run started, by another run that read the same tags first, are answered `published`, not `nothing new`.
- Two runs of `stats.yml` together no longer fail the one that pushes second: it reads the branch `stats` again and writes its totals over it, 5 times at most; when the other wrote the same totals, it ends well with a note. The round writes a change of `package.toml` (the id, a rename, the owner) over `main` as it is now when `main` moved, instead of a rebase that conflicts: a round next to another round or a request no longer fails, and the same change made by the other leaves nothing to commit.
- A `register` whose version waits for an archive no longer says `no new tag ... to read yet` next to `waiting`. An error of the host is quoted as text, decoded as UTF-8, never as `b'...'`; a path that is not UTF-8 is quoted the same way.
- The first word of a request is read in any case: `VERSION <name>` is a `version` request, no longer an issue for the maintainers. A request whose repository cannot be read (deleted, moved to another owner) answers why, with `waiting: this request goes on by itself once the repository can be read` and the label `waiting`, instead of a refusal that stayed open forever; the round closes it once it publishes or refuses a version of the package.
- Forgejo runs the runs of one `concurrency:` group in parallel, and may cancel a running one: docs/how-it-works.md, "Runs in parallel", says so and lists how each branch the bot writes stays right under parallel runs. `update.yml` run twice together no longer fails on the pull request the other run opened.

## v0.3.7

- The permission to create repositories (Create repositories and `write:organization` on Forgejo and Gitea, Administration on GitHub) is optional. When the open archive passes 80% of `max_packages` or `max_size_mb` of `[archives]`, the bot creates the next archive before it is needed. When the host refuses (401, 403), the bot opens one issue for the maintainers, `needs <name>-archive-NNN`, with the label `archive needed`: why, the error of the host, and how to create it by hand (docs/setup.md, "The archives by hand"). It updates that issue, with a comment, instead of opening another, and the round closes it once the repository exists. Any other error of the host on a create stays an error of the job.
- When the open archive is full and the next one does not exist, a version that needs it waits: no try counted, no error of the job, nothing written for its tag. Its request gets the label `waiting` and one answer, `waiting: this request will go on by itself, nothing to do`, with nothing about archives. The round after the repository appears publishes it, closes the request and takes the label off.
- A repository made by hand under the name of an archive is used only when it holds a README at most (`LICENSE` and `.gitignore` too), on branch `main`, or only releases of Zerla. Anything else under that name is named in the issue for the maintainers and never written to; the bot asks for the next number.
- `maintainers` in `[registry]` of `zerla.toml`, default `[]`: user names of the host, mentioned in the issue for the maintainers and in every update of it, so the host mails them. An entry with `@` or a space is an error of the job.

## v0.3.6

- Runs of the same new package that create its release together no longer fail: on any error of the host (Forgejo answers 500 to all but one) the release is read again by its tag, with pauses that double, 60 seconds at most, and the run goes on with it. Only a release still missing fails the run. A tag names one release on every host, so there is no second release to clean up.
- A `[failed]` line never beats a publish. When `main` moved while a run pushed, `versions.toml` of the package is taken from `main` and what the run decided is written over it, entry by entry, with no rebase: a published version wins over a `[refused]` or `[failed]` entry of its tag, and a refusal or failure is written only for a version not on `main`. Before, a failure that reached `main` first made the rebase of the publish conflict, and the publish was dropped with its zip uploaded. A run that failed a version that is on `main` when it answers says `published`, never `failed` then `published` (docs/how-it-works.md, "A request").
- `reserved.toml` at the root of a registry, written by the maintainers: names nobody registers, each with a `reason` and a `date`. A `register` of a reserved name, of a name that starts with it or of the start of it, is refused, `<name> is reserved: <reason>`. No file reserves nothing; the format is in docs/how-it-works.md. policies/usage.md: the name of a removed package goes to `reserved.toml`, and only its owner may ask to free it.

## v0.3.5

- A `register` of a name that exists is refused, `already registered`, whoever asks, its owner too: a register never binds a name to another folder or repository. To move a package, its owner opens an issue for the maintainers; a maintainer who changes `directory` or `repository` by hand removes `[refused]` and `[failed]` of its `versions.toml` in the same commit (docs/publish.md, "Move a package").
- One folder of one repository is one package: a `register` of a folder that is already a name is refused, `this folder is already the package <name>`. Two registers opened together are checked again after the rebase, for the same name, a name that starts the other, and the same folder.
- Two runs that upload the same version together keep one asset: the assets are listed again after the upload, and the newer one is deleted; with other files, the newer run fails and the next read compares the files.
- Right before an answer the bot reads the issue again: closed meanwhile by another run, it says nothing, and the same text is never said twice on one issue. A version published closes the open requests of its package, but never a `register` the bot refused (the name of another account, a name taken). An error of the host while it closes another issue is written in the log: it no longer fails the request nor answers on it.
- A `register` answers `registered <name>: <repository> <directory>`, then what happened to its tags. A refusal of `maola.toml` lists every problem, not the first only. A request whose registered folder is no longer on the default branch says so: the tags of another folder are not read.
- A request that ends with refusals only ends well: a job fails only when the bot or the host failed.
- `pages` is pushed only over the commit the run read: a run that loses the race stops quietly when `pages` is written from a `main` that holds its own, else tries again, 3 times. A read of the API is asked once more after a timeout or a 5xx; a timeout while the site is written leaves it to the next request or round.
- On Forgejo and Gitea, a push to `main` in the minute after `:00` or `:30` moves the scheduled round to the next half hour: the commits of the bot are pushes. docs/how-it-works.md says why, and what catches up.
- `readme/` on `pages` keeps only the READMEs of registered packages with a version.
- `used_by` lists the packages whose latest version depends on the package: the highest stable version not yanked, else the highest not yanked. An older version of them does not count.
- The owner of a package is the owner of its repository: on the page, in the `package.toml` of a new register, and, for a package registered before, written by the next round in one commit per package.
- A name registered with no version yet has `index/<name>.json`, with no versions, and a page that says it is registered with no version yet; it stays out of the search (`registered` of `search.json` lists it).

## v0.3.4

- A failure counts a try only when the repository of the author cannot be read at a tag (the fetch, the tag, its files): 3 at the same commit and the tag is refused. A failure of the host or of the registry (the API, an upload, a full archive, a write) is never a refusal: it stays failed, and every round tries it again. A write that fails after the upload is a failure of that tag, not "nothing new".
- A request reads every refused and failed tag of its package again, and answers only what changed: published, a refusal that is new or has another reason, failed. A refusal with the same reason at the same commit is listed once, with nothing new.
- A refusal because a dependency is not published yet keeps that dependency (`waits_for` in `versions.toml`): once it is published, the round reads the tag again, in the same run. `app` and `lib` tagged together are both published, whatever the order.
- A read from the network has one deadline of 60 seconds over the connection, the headers, every redirect and the bytes. `/.well-known/maola` follows no redirect.
- `readme/<name>.json` on pages says the version of `readme/<name>.md`: an index that finds an older README reads the one of the latest version. The commit of pages names the commit of main it is written from, and a run from an older main does not write over it.
- Two requests of the same version: the one that pushes second says published, once; a request already answered is not answered again. A push that fails five times leaves no commit behind for the next one.
- A version that differs from a published one only in case, or in `.` and `-` (`1.0.0-rc1` after `1.0.0-RC1`), is refused.
- `maola.toml`: description at most 300 characters, license 100, maola_version 50, homepage, documentation and issues 300; at most 10 keywords of 32, 20 authors of 200. The names of `[dev-dependencies]` and `[c-dependencies]` are checked, and their versions have no space.
- The proof of a domain: a name under `.internal`, `.local`, `.localhost`, `.lan` or `.home.arpa`, or a domain with an address that is not public, is refused unless `[owners]` lists it. The bot connects to the address it checked.
- A README shows images only from the site, the host of the registry and the host of the repository of the package; any other image is a link, `image: <address>`. Change the Content-Security-Policy of your nginx block (docs/setup.md): `img-src 'self' data: <the host of the registry>`, on GitHub `https://raw.githubusercontent.com https://avatars.githubusercontent.com`.
- A request writes the site only when main changed since pages was written and no newer request waits to run: a burst of issues writes it once. A user with more than 5 open requests gets the next one closed. An issue that is not `register` or `version` gets no answer of the bot: it is for the maintainers.
- `docs/publish.md`, the guide for authors, linked from the README and the Publish page. The Publish page says what the bot does today; the install line is `maola deps add <name> <version>`.
- Without `security_contact`, the Security page says to open an issue titled `security`, with no details, and ask for a private channel.

## v0.3.3

- The manifest: every value the bot copies from `maola.toml` has the type it expects, or the version is refused with the field (`package.keywords` is not a list of strings). `package`, `[dependencies]`, `[build]` and `[tools]` of the wrong shape are a refusal, not a failure. No `maola.toml`, or no `[package]`, says which is missing. A command of `[tools]` takes only a-z, 0-9 and -.
- `versions.toml` and `package.toml` are written whole or not at all: a value TOML cannot hold (a float, a date) stops before the file is touched. A `versions.toml` that cannot be read stops its package, not the round nor the site.
- Strict SemVer 2.0: `v01.0.0` and `v0.4.0-.a` are refused, with the reason; `v1.0.0-RC1` is taken; build metadata (`+build.1`) is refused, since a version is its tag. A version published before this rule sorts below every valid one: it is never the latest.
- A request reads the new tags, the tags that moved and the failed ones, and answers only what this run decided. With nothing new it says so, lists the refusals that stand, and closes. A refused tag is read again only when it moves. A tag that fails 3 times becomes a refusal, also on a request. A request never gets two answers, and a run that starts on a closed issue ends quietly.
- A tag on a blob or a tree is a refusal. A tag moved after its version was published stays ignored; a request says so.
- The README on the page is the one of the latest version by SemVer precedence, cleared when that version has none; one over 512 KB is not shown, the page links the repository.
- A size refusal reads in bytes: 10 MB and 8 KB never reads as 10 MB.
- A read from the network stops at a byte cap and after 60 seconds in all, not per packet. `/.well-known/maola` over 64 KB is a refusal.
- A round reads at most 10 new tags of a package, and writes one commit per package, not one per tag. A pack reads its files with one git process, and refuses more than 20,000 files.
- A path in a zip: no Windows device name (`con`, `aux.txt`), none of `< > : " | ? *`, no name that ends with a dot or a space, at most 200 characters; two names that are one file on Windows or macOS (case, Unicode form) are refused.
- `directory:` of `register` takes only names of A-Z, a-z, 0-9, `.`, `_` and `-`, and must be a folder of the repository. The README of an older version is read without the token.
- `register` checks the repository the host gives, not the address typed: an address that leads to another after a rename is refused, with the address to use. Each round finds the repository by its id: renamed under the same owner, `package.toml` takes the new address; moved to another owner, its tags wait for a maintainer.
- Two `register` of overlapping names opened together: the second answers that the name is taken.
- The answers of the bot are a fenced text block: a name or an error of the author never becomes a link or an @mention.
- The script of the page is `site/app.js`. Change the nginx block of your registry (docs/setup.md): a Content-Security-Policy and `Referrer-Policy: no-referrer` on the site, `proxy_set_header Cookie ""` and `Authorization ""` on the proxy of the READMEs. On GitHub Pages the headers cannot be set. Under this policy a README shows images from `https` only.
- The ids of a README never take the place of the ids of the page.

## v0.3.2

- The footer: the registry and its description, columns of links (Packages, Registry, Policies, Project), the owner and "Powered by" on the last line; three slats in place of the fade, and strawberries that hop along them into the Zerla (still with reduced motion).
- `policies/`: security, usage and privacy, texts to start from, on the site at `#policies/<name>`. `[site] contact` and `security_contact` in `zerla.toml`. A registry that edits them adds `policies/** merge=ours` to `.gitattributes` (docs/update.md).
- The fonts (Sora, Inter, JetBrains Mono) and the scripts (marked, DOMPurify, highlight.js) are files of the site, in `site/vendor/`: the page loads nothing from Google Fonts, jsDelivr or cdnjs. On Forgejo and Gitea, add `.js`, `.css`, `.woff2` and `.txt` to the types of the nginx block (docs/setup.md).
- The header keeps Publish and the theme: the link to the repository of the registry is in the footer only.
- The title of the tab on the Publish page reads `Publish · <title>`, not `&middot;`.

## v0.3.1

- `docs/setup.md`: the proxy `/forge/` passes only a Markdown file at a commit, as plain text in a sandbox. Change the nginx block of your registry: the old one served any file of the host as HTML on the origin of the site.
- `register` keeps the id of the repository; a tag of a repository with the same address and another id is refused. A package registered before gets its id at the next round.
- The token follows a redirect only on the host of the registry, never to an object storage.
- A zip takes only plain files with portable paths: no backslash, `:`, `..`, link, submodule, or two names that differ only in case. The files weigh at most 10 times `max_size_mb` unpacked, read before any byte is loaded.
- Who may register: the owner of the repository, or a member of a team that writes to it; a collaborator is seen only when the bot has Admin.
- A refused tag, or one failed 3 times, is kept in `versions.toml` with its commit and skipped until the tag moves; a `version` request reads it again.
- A dependency is a package of this registry with that version published; a stable version does not depend on a pre-release.
- A commit that conflicts with `main` is undone, and the next commit of the run starts clean.
- The README of the latest version only: a refused tag or an older version never replaces it.
- A zip taken again after a stopped run is compared by its files, not its bytes.
- A request that fails stays open and says why; a request that publishes nothing does not write the pages.
- The avatars of the owners are kept on `pages` in `owners.json`, asked again after 7 days.
- The site hides the column Check while no version has it.
- Every git command has a timeout; pre-releases sort as SemVer says (`rc.2` before `rc.10`); a new archive takes the number after the highest; a name under the host of the registry starts with the account as the host writes it, `-` and `.` included (`github.com/mario-rossi/pino`): host and account are unique together.

## v0.3.0

- The token of the bot goes only to its own host: a package lives in a repository of the host of the registry.
- `register` proves the domain of a name: `[owners]` of `zerla.toml`, `/.well-known/maola` or the TXT record `_maola.<domain>`. Add `[owners]` for the domains you already host.
- A package or a tag that fails no longer stops the round: the others go on, the job fails at the end with the errors.
- A commit for every version, put on top of `main` when it moved; a zip uploaded by a run that stopped is taken again.
- Every call to the network has a timeout of 60 seconds (per packet: in all from v0.3.3).
- The site: a link from a package goes out only as http(s), the scripts from a CDN carry their hash, a link that leaves the site opens in a new page, a new footer.
- GitHub is not supported yet: the bot speaks the API of Forgejo and Gitea.

## v0.2.1

- `docs/update.md`: the pull request of `update.yml` explained.

## v0.2.0

- `update.yml`: every Monday, or by hand, a pull request with the newest version of Zerla and what changes; a conflict is an issue.
- Every file with its license header, and `LICENSE`.
- `[site]`: `banner`, `banner_link`, `links`, `description`, `owner`.
- `runner/Dockerfile`: the image of the runner for Forgejo and Gitea, Alpine with bash, git and python3 (93 MB).

## v0.1.0

The first version: the registry in git (`packages/`), the bot (`tools/registry.py`) with the requests by issue and the
round of the tags, the archives in releases with their limits, the downloads per day on `stats`, the site on `pages`,
`zerla.toml` with `[registry]`, `[packages]`, `[archives]` and `[site]`.
