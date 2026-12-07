<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Corsinvest Srl -->

# Publish a package

This is for the authors of packages. The code stays in your repository; the registry keeps a zip of each version
and its data. You publish with an issue and a git tag:

1. choose the name;
2. register it once, with an issue `register <name>`;
3. tag each version, `v1.2.0`;
4. the bot reads the new tags every 30 minutes; for now, open an issue `version <name>`;
5. it answers on the issue: published, or refused with the reason. After a refusal, fix it and ask again.

Later, a command, `maola publish`, will do the checks and open the issue for you.

This guide speaks of `maola.toml`, the manifest of a Maola package. A registry can read another file, `Cargo.toml` or
`package.json`, as `[manifest]` of its `zerla.toml` says (configuration.md): the same rules hold for the fields it
maps, and an answer names that file and the path of the field in it.

Below, `<host>` is the host of the registry (`forge.acme.example`), and `<registry>` its repository, where the
issues go.

## The name

A name is an owner, then one or more parts split by `/`.

| Owner | Name | Who may take it |
|---|---|---|
| an account of `<host>` | `<host>/<account>/<package>`: `forge.acme.example/mario/db` | the account, for a repository of that account |
| a domain | `<domain>/<package>`: `acme.example/db` | who proves the domain (below) |
| the official prefix | `maola/pkg/db/sqlite`, when `official` of the registry is `maola/pkg/` | only the owners of the registry, for a repository of its organization |

The exact rules:

- the account is written in lower case, as the host writes it otherwise: a-z and 0-9 first, then a-z, 0-9, `.` and
  `-` (`[a-z0-9][a-z0-9.-]*`);
- a domain is a-z, 0-9, `.` and `-`, and ends with a dot and letters (`[a-z0-9.-]+\.[a-z]+`);
- every part after the owner is a-z, 0-9 and `_` (`[a-z0-9_]+`): no capitals, no `-`;
- never `local/...`, and never a name that is the start of another one, or that another one starts with
  (`acme.example/db` and `acme.example/db/sqlite` cannot both be registered);
- never a name the registry reserves in `reserved.toml`, nor a name that starts with it or is the start of it: the
  name of a package the maintainers removed stays out of reach (docs/how-it-works.md, "Reserved names");
- the last part need not be the name of the repository: `acme.example/db` may live in `forge.acme.example/acme/database`.

A domain is proven in one of three ways, the first that applies:

1. the registry lists it in `[owners]` of its `zerla.toml`, with the accounts that own it;
2. `https://<domain>/.well-known/maola` lists a prefix of your repository, one per line (`forge.acme.example/acme/`);
   the bot follows no redirect;
3. the TXT record `_maola.<domain>` holds that prefix.

The second and the third read the internet only: a domain that ends in `.internal`, `.local`, `.localhost`, `.lan`
or `.home.arpa`, or whose address is not public, is proven only by the first.

## Register, once

Open an issue on `<registry>`, titled `register <name>`, with two lines in the body:

```
repository: https://forge.acme.example/acme/database
directory: packages/db
```

- `repository:` is the address of the repository as the host shows it now, on `<host>`. After a rename, use the new
  address: the old one, which the host still redirects, is refused.
- `directory:` is the folder of the package in the repository, on its default branch; leave it empty, or leave the
  line out, for the whole repository. Its names are A-Z, a-z, 0-9, `.`, `_` and `-`.
- Open it as the owner of the repository, or as a member of a team of its organization that writes to it. A
  collaborator of the repository is seen only when the bot has Admin on it.

The bot keeps the id of the repository: renamed under the same owner, the registry follows it; moved to another
owner, its tags wait for a maintainer. After the register, the bot reads the tags at once, as a `version` request.

A name is registered once. A second `register` of the same name is refused, also when its owner opens it: to move
the package to another folder or another repository, open an issue on `<registry>` that says the name, the new
`repository:` and `directory:`, and why; a maintainer moves it (below). One folder of one repository is one package:
a `register` of a folder that is already another name is refused.

## Every version is a tag

A version is a tag of the repository: `v1.2.0` for the whole repository, `<directory>/v1.2.0` for a folder
(`packages/db/v1.2.0`). `version` in the `maola.toml` of the folder, at that commit, says the same.

| A tag | Is |
|---|---|
| `v` and a strict SemVer 2.0 version (`v1.2.0`, `v1.0.0-rc.1`) | read |
| `v` and a digit, not SemVer (`v01.0.0`, `v1.0.0+build.1`, `v0.4.0-.a`) | refused, with the reason |
| any other (`vendor`, `latest`) | not a version: ignored |
| the tag of a folder inside (`v2/v1.0.0` for the root, `packages/db/v1/v1.0.0` for `packages/db`) | a tag of that folder: ignored |

Strict SemVer: numbers without leading zeros, a pre-release of 0-9, A-Z, a-z and `-`, no part empty, no build
metadata (a version is its tag), numbers of at most 20 digits (MAJOR, MINOR, PATCH and a numeric pre-release
identifier). Two versions that differ only in case, or in `.` and `-` (`1.0.0-RC1` and `1.0.0-rc1`), are one version
on the page: the second is refused.

## Ask for a version

The bot reads the new tags of every package every 30 minutes, at most 10 new tags of a package each time, the lowest
first. For now, open an issue on `<registry>` titled `version <name>`, with an empty body.

It answers on the issue, in one comment:

- `published <name> <version>`: the issue closes;
- `refused <name> <version>: <reason>`: the issue stays open;
- `failed <name> <version>: <reason>`: the bot or the host failed, not your package; the next round tries again;
- `<name>: nothing new`, with the refusals that stand: the issue closes;
- `waiting: this request will go on by itself, nothing to do`: the issue stays open with the label `waiting`, and a
  later round publishes the version and closes it with `published <name> <version>`;
- `<repository> does not exist ...` or `moved to another owner ...`, then `waiting: this request goes on by itself
  once the repository can be read`: the issue stays open with the label `waiting`; the round that reads the
  repository again closes it with what it published or refused;
- `waits for approval: <name> <version> (commit <12 characters>)`, then `waiting for the approval of the maintainers:
  this request goes on by itself once they approve it`: the registry asks its maintainers before it takes a new name
  or a new version of your account or domain (`[access]` of its `zerla.toml`). The issue stays open with the label
  `waiting`, and the maintainers are mentioned once; nothing to do. When one of them approves (the label `approved`),
  the request goes on by itself and closes with `registered` and `published`. A maintainer who refuses closes the
  issue. A tag pushed after the approval waits again, listed on the issue. In such a registry, open `version <name>`
  for each new version: the round does not publish it by itself.

The word of the title may be in any case: `VERSION <name>` is a `version` request.

A `register` answers first `registered <name>: <repository> <directory>`, then what happened to the tags, as a
`version` request does: `no new tag <directory>/v<version> to read yet` when there is none.

A refusal lists every problem of `maola.toml` at once (`; ` between them), not the first only. When the folder of
the package is no longer on the default branch of the repository (renamed or moved), the answer says so: the bot
reads only the tags of the registered folder, and the maintainers move the package (below).

A request reads again every tag of the package refused or failed before, and says only what changed: a refusal with
the same reason at the same commit is listed once, as standing. A user may have at most 5 open requests: a request with 5
older open requests of its author, waiting ones included, is closed at once. Close the ones you no longer need, then reopen it: a reopened
request runs again.

A version published by another request, or by the round, closes your open `version` request with
`published <name> <version>`, and your `register` too when the bot took it. Your request is told every version of
the package published since you opened it, whoever published it, once: a request closed by you while it had the
label `waiting` is told too, and loses the label. A `register` whose run stopped before it answered is answered by
the round, at most about 45 minutes later. A `register` the bot refused (a name of
another account, a name taken) is never closed by a version of that name. Of two registers of one name opened
together, the second gets `<name> is already registered by #<number of the first>`, and is closed. A `register` that took its name,
reopened, reads the tags as `version <name>` does. A request closed meanwhile gets no answer
of its own run, and the bot never says the same text twice on one issue.

## After a refusal

Fix it, then either move the tag to the new commit (`git tag -f v1.2.0 && git push -f origin v1.2.0`) or make a new
one, and open a new `version <name>` issue: the bot does not read comments.

A tag can move only while its version is not published. Once published, a version never changes: a tag moved after
that is ignored, and a request notes it. Publish a new version instead.

A refusal because a dependency is not published yet (`lib 1.0.0` tagged together with your `app 1.0.0`) clears by
itself: once `lib 1.0.0` is published, the bot reads `app 1.0.0` again, in the same run.

## What the registry reads in `maola.toml`

The `maola.toml` at the root of the folder of the package, at the commit of the tag.

| Field | Required | What |
|---|---|---|
| `[package] name` | yes | the registered name, exactly |
| `[package] version` | yes | the version of the tag |
| `[package] description` | no | at most 300 characters |
| `[package] license` | no | an SPDX expression (`MIT`, `MIT OR Apache-2.0`, `GPL-2.0-or-later WITH Classpath-exception-2.0`), at most 100 characters: below |
| `[package] keywords` | no | a list of strings: at most 10, each at most 32 characters |
| `[package] authors` | no | a list of names, or of tables with `name` (the email is never shown): at most 20, each at most 200 characters |
| `[package] homepage`, `documentation`, `issues` | no | `https://` addresses, at most 300 characters each |
| `[package] company` | no | `{ name, url }`: at most 200 and 300 characters; `url` an `https://` address |
| `[package] maola_version` | no | the oldest Maola that builds the version, at most 50 characters; shown on the page |
| `[package] publish` | no | `false` refuses every version |
| `[dependencies]` | no | each a version of this registry, `"acme.example/lib" = "1.2.0"` or `{ version = "1.2.0" }`; the minimum it needs |
| `[dev-dependencies]` | no | names of packages (or `local/...`), shown on the page; a version has no space |
| `[c-dependencies]` | no | the C libraries, `name = { version, license }`: shown, not checked; a name of A-Z, a-z, 0-9, `_`, `.`, `+` and `-` |
| `[tools]` | no | the commands the package suggests, `command = { package, type }`: a command of a-z, 0-9 and `-` |
| `[dev-tools]` | no | the tools of who develops the package: a table of tables |
| `[build] targets` | no | a list of strings; none means every target |
| `[patch]` | no | refused: a published package depends only on the registry |

A dependency of `[dependencies]` is a published version of this registry. A path with a version (`{ path =
"../lib", version = "1.2.0" }`) is taken for its version; a path without a version, or a `url`, is refused. A stable
version does not depend on a pre-release.

Every value has the type above, or the version is refused with the field.

Every string of `maola.toml` is read in Unicode NFC before it is checked and stored: `e` followed by the combining
acute U+0301 is `é`, the same text on the page however the editor wrote it. A combining mark is never refused.

No string of `maola.toml` (the fields of `[package]`, every keyword, author, `company`, the names, versions and
licenses of `[c-dependencies]`, the entries of the dependencies and of `[tools]`) holds a control or invisible
character: a control (tab too), a format character of Unicode (category Cf: the marks that turn text right to left,
U+202A to U+202E, U+2066 to U+2069, U+200E, U+200F and U+061C, the zero width space U+200B, U+FEFF), or a line or
paragraph separator (U+2028, U+2029). A page that shows such a value can read as another text. Two format characters
pass in every field, since text needs them: the zero width non-joiner U+200C and joiner U+200D, of Persian, of the
Indic scripts and of the sequences of emoji. `description` alone may have more lines: a newline passes there (a
`\r\n` is kept as `\n`), and in no other field. The refusal names the field and the character,
`` `package.description` in maola.toml has a control or invisible character, U+202E ``, every distinct character of
the field, at most 5 then how many more (`` has control or invisible characters, U+202E, U+200B ``), and is listed
with the other problems of the manifest. Write the value without it. No answer of the bot quotes such a character, whatever it
quotes (the title, a field of the request, `maola.toml`): it shows `?` in its place.

`license` is an SPDX expression: license ids joined by `AND` and `OR` (upper case), in parentheses, an id with `+`,
an id `WITH` an exception, or `LicenseRef-<name>` for a license with no id. The bot knows the ids of a short copy of
the SPDX License List, the licenses packages use (`SPDX_IDS` and `SPDX_EXCEPTIONS` of `tools/registry.py`: MIT,
Apache-2.0, the BSD, GPL, LGPL, AGPL, MPL, EPL and Creative Commons licenses, and more); an id not in it is refused,
and `LicenseRef-<name>` names any other license. Ids compare without case. An empty `license` is no license.

An address (`homepage`, `documentation`, `issues`, `company.url`) starts with `https://`, has a host, no user or
password, and no space. The host is a name in ASCII: an international name is written as punycode (`xn--bcher-kva.example`,
not `bücher.example`; the refusal says the form to write), and a dot of another width (U+FF0E) is refused. An IP
address is refused, IPv4 (`https://127.0.0.1/`, `127.1`) and IPv6 (`https://[::1]:8443/`): write the name of the site. `http://` is taken only for the host of the registry itself, when the registry is served
over `http://` (a registry for tests on one machine). An empty address is no address.

## What is packed

The zip of a version holds the files git tracks in the folder of the package at the commit of the tag, with their
paths from that folder. Nothing else: not the files git ignores, not the history.

- No folder named `_test_`, at any depth: tests stay in the repository.
- No folder with its own `maola.toml`, at any depth, nor anything inside it: it is another package, published by its
  own tags under its own name, as in Cargo. A package at the root of a repository never carries the packages of
  `packages/` with it. The zips published before keep the files they have: a version never changes.
- Only plain files: a link or a submodule is refused.
- At most 20,000 files, and a zip of at most `max_size_mb` of the registry (10 MB by default); the files weigh at
  most 10 times that unpacked.
- A path is UTF-8, at most 200 characters, with no control character (the refusal shows it as `�` and names
  it, U+0007), none of `< > : " | ? * \`, no part `.` or
  `..`, no name that ends with a dot or a space, no name Windows keeps for a device (`con`, `aux.txt`, `com1`).
- Two paths that are one file on Windows or macOS (`Doc/a.md` and `doc/a.md`, two Unicode forms of one name) are
  refused.

A refusal of the files lists every problem at once, each path from the folder of the package: the first 10, then how
many more.

`README.md` at the root of the folder is shown on the page of the package, for the latest version; one over 512 KB
is not shown, and the page links it in the repository. Its images show only from the host of the registry and of the
repository: others become links.

## Every refusal, and its fix

| The answer says | Fix |
|---|---|
| the title is `register <name>` or `version <name>` | the title is two words: `register` or `version` (any case), then the name |
| `<name>` is not a name of the registry | follow the rules of the name, above |
| `<name>` is not registered | open `register <name>` first |
| `<name>` is already registered (by #N); is the start of another name | choose another name; to move your package to another folder or repository, ask the maintainers (below) |
| `<name>` is reserved: `<reason>` | choose another name; the owner of a removed package may ask the maintainers to free it |
| only the owners in `allow` of [access] register names in this registry, and `<owner>` is not one | the registry is for its members: ask its maintainers to add your domain or account to `allow` |
| this folder is already the package `<name>` | the folder is published as `<name>`: use that name, or ask the maintainers to move it |
| the field `repository:` is missing; the repository is `<host>/<owner>/<repository>` | write `repository:` with the address on `<host>` |
| `<repository>` does not exist, or the bot cannot read it | check the address; a private repository needs the bot to read it |
| `<repository>` is now `<address>` | open the request again with the new address |
| `<name>` is an official name | official names are for the owners of the registry |
| `<user>` is not the owner of `<repository>` nor in a team that writes to it | open the request as the owner, or as a member of a team that writes |
| `<name>` is a name of the account `<x>`, the repository is of `<y>` | the account of the name and of the repository are the same |
| `<domain>` belongs to ... in this registry | the registry gives that domain to other accounts: ask its maintainers |
| `<domain>` does not list `<repository>` | write the prefix in `/.well-known/maola` or in the TXT record |
| `/.well-known/maola` is over 64 KB | list prefixes only, one per line |
| `<domain>` is a name inside a network; has an address not of the public internet | use a public domain, or ask the maintainers to list it in `[owners]` |
| the field `directory:` is a folder of the repository ...; is not a folder of | write the folder as it is on the default branch |
| `<version>` is not a SemVer 2.0 version; has build metadata; has a number of more than 20 digits | tag `v` and a strict SemVer version |
| `<version>` and the published `<other>` differ only in case | tag another version |
| the tag points to a blob / a tree, not a commit | tag a commit |
| the folder of the package has no `maola.toml`; `maola.toml` cannot be read; has no `[package]`, no `name` | write a valid `maola.toml` at the root of the folder |
| `maola.toml` names `<x>`, the registry has `<y>` | `name` is the registered name |
| the tag says `<a>`, `maola.toml` says `<b>` | `version` is the version of the tag |
| `<name>` says publish = false | remove `publish = false` |
| a package with `[patch]` is not published | remove `[patch]` |
| `<field>` in `maola.toml` is not ...; is over N characters; has N keywords / authors | fix the field, as in the table above |
| `<field>` in `maola.toml` has a control or invisible character, U+XXXX (or characters, each named) | remove the characters from the value |
| `package.license` in `maola.toml` is not an SPDX expression | write an SPDX expression of known ids, or `LicenseRef-<name>` |
| `<field>` in `maola.toml` is not an https:// address | write the address with `https://` |
| `<field>` in `maola.toml` has a host that is not ASCII; is an IP address | write the host as punycode (`xn--...`), or the name of the site |
| `<dep>` has no version; comes from a path without a version | write the minimum version it needs |
| `<dep>` is not a package of this registry; `<dep> <version>` is not published | publish the dependency first: the bot reads your tag again once it is |
| `<version>` is stable and depends on the pre-release | depend on a stable version, or publish a pre-release |
| `<x>` in `[dev-dependencies]` / `[c-dependencies]` is not a name ...; the version has a space | fix the name or the version |
| the command `<x>` of `[tools]` has other characters | a command of a-z, 0-9 and `-` |
| a path in the zip (control character, device name, too long, same file, link, submodule, not UTF-8) | rename or remove the file |
| more than 20,000 files; the files weigh ... unpacked; the archive of `<name>` is ... bytes | keep the package smaller: tests in `_test_`, data out of the folder |
| `<name> <version>` is already in the archive with other files | a version never changes: tag another version |
| the repository failed 3 times at this commit | the bot could not read the repository at the tag: check it can be cloned, then move the tag or open a new request |
| `<repository>` moved to another owner; does not exist any more | ask the maintainers to bind the name again |

## Move a package

A maintainer moves a package, on the issue of its owner: in `packages/<name>/package.toml`, `repository`,
`repository_id` (the id the host gives the repository, `GET /api/v1/repos/<owner>/<repository>`) and `directory`. The
tags of the old folder are not the tags of the new one: in the same commit, the maintainer removes the tables
`[refused]` and `[failed]` of `packages/<name>/versions.toml`, so a refusal of the old folder never stands for the new
one. `[versions]` stays: a published version never changes.

## Yank and deprecate

The bot has no request for these yet: a command will come. Today a maintainer of the registry does it, on request.
Open an issue on `<registry>` that says what and why, `yank <name> <version>` or `deprecate <name>`: the bot says
nothing on an issue that is not `register` or `version`, a maintainer reads it.

- A yanked version stays for the projects that have it in `maola.lock`, and a new project does not pick it:
  `yanked = true` under the version in `packages/<name>/versions.toml`.
- A deprecated package shows a notice on its page: in `packages/<name>/package.toml`,
  `deprecated = { versions = "*", reason = "legacy", message = "...", use = "<another name>" }`. `versions` is `*`,
  `< 2.0.0` or `<= 1.4.0`; `reason` is `legacy`, `bug` or `other`; `use` is optional.
