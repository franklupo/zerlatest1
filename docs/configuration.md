<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Corsinvest Srl -->

# Configuration

`zerla.toml`, at the root of the registry, is the only file to write. Where the registry runs (the host, the
repository) comes from the workflow, never from here. A push that changes it writes the site again at once.

## Checking it

```shell
python tools/registry.py check            # zerla.toml of this folder
python tools/registry.py check path/to/zerla.toml
```

It reads only the file: no network, no token, no workflow. It prints every problem, one line each with the key and
the value (`` `store` of [archives] is "archives" or "registry", not 's3' ``), and ends with 1 on any, 0 and
`no problem` when the file is right. Every table and key of this page is checked: an unknown table or key, a wrong
type, a value out of its list, an address that is not one, a `logo` the registry does not have.

`check.yml` runs it on every pull request and push that changes `zerla.toml`, in a registry only (Zerla itself has no
`zerla.toml`, and there it ends at once), on GitHub, Forgejo and Gitea alike, with the token of the workflow. A
pull request whose check is red shows the problems before the change reaches `main`.

The round of the tags checks it too, first. Every problem is an error of the round (the job fails, as before), and
the bot opens one issue for the maintainers, `zerla.toml has errors`, labelled `config error`: the problems, and a
mention of each account of `maintainers`. It updates that issue, with a comment, when the problems change, and the
round after the fix closes it. A file the bot cannot run with (not TOML, `[registry]` without a right `name` or
`pages`, an unknown `api` or `store`) stops every command; the round still opens the issue first.

## `[registry]`

| Key | Default | What it changes |
|---|---|---|
| `name` | required | the name in the header and in `config.json`; the archives are `<name>-archive-001`, `002`, ... |
| `pages` | required | the address where the branch `pages` is served: `maola` reads `<pages>/config.json` |
| `official` | `""` | a prefix only the owner of the registry publishes (`maola/pkg/` for Maola); `""` for none |
| `api` | from the host | the API of the host: `"github"` or `"forgejo"` (`"gitea"` the same). Write it only for a GitHub Enterprise Server, whose address says nothing: `github.com` and `<name>.ghe.com` are GitHub, any other host Forgejo and Gitea |
| `language` | `{ name = "Maola", url = "https://github.com/maola-lang/maola" }` | the language of the packages, named by the README of the registry ("A registry of packages for ...") and the site (the default heading, the footer, the version of the language a package needs). A wrong one is an error of the round, and Maola takes its place |
| `maintainers` | `[]` | user names of the host, without `@`: the issues the bot opens for the maintainers (an archive to create by hand, `zerla.toml` wrong) mention each one, in their body and in every update, and a request that waits for an approval ([`[access]`](#access)) mentions them once, so the host mails them; empty, only who watches the repository is told. It grants nothing: who approves is read from the host. An entry with `@` or a space is an error of the job, and is not mentioned |

## `[manifest]`

The manifest of a package: the file that makes a folder a package, and where each value the bot reads is in it.
Without `[manifest]`, the `maola.toml` of Maola, as `examples/maola/zerla.toml` writes it out:

```toml
[manifest]
file = "maola.toml"
format = "toml"

[manifest.fields]
name = "package.name"
version = "package.version"
license = "package.license"
# ... every field of the table below
```

| Key | Default | What it changes |
|---|---|---|
| `file` | `"maola.toml"` | the file in the folder of a package: a version without it is refused. A folder inside the package with its own `file`, at any depth, is another package, left out of the zip. A name, no slash |
| `format` | from the extension of `file` | `"toml"` or `"json"` |
| `fields` | every field, at its place in `maola.toml` | each field the bot reads and its dotted path in the file. Written, only the fields it names are read, and `name` and `version` are required |

The fields and their place in `maola.toml`:

| Field | Path in `maola.toml` | What the bot does with it |
|---|---|---|
| `name` | `package.name` | the same as the name registered, or the version is refused |
| `version` | `package.version` | the same as the tag |
| `maola_version` | `package.maola_version` | the oldest version of the language that builds the package, shown |
| `description` | `package.description` | shown, at most 300 characters, the one field with more lines |
| `license` | `package.license` | an SPDX expression |
| `keywords` | `package.keywords` | at most 10, of 32 characters each |
| `authors` | `package.authors` | names, or tables with `name`; at most 20 |
| `company` | `package.company` | a table, `name` and `url` |
| `homepage`, `documentation`, `issues`, `repository` | `package.<field>` | https addresses, linked by the page; `repository` is kept with the version, the source stays the repository registered |
| `publish` | `package.publish` | `false`: never published |
| `dependencies`, `dev_dependencies` | `dependencies`, `dev-dependencies` | names of packages of this registry, each with the lowest version it needs: a dependency must be published |
| `c_dependencies` | `c-dependencies` | libraries in C the package carries, `version` and `license`, shown |
| `targets` | `build.targets` | the targets it declares, shown |
| `tools`, `dev_tools` | `tools`, `dev-tools` | the commands it gives (Maola) |
| `patch` | `patch` | there: never published |

A path that is not in a manifest is a field the manifest does not have: the same as a key missing from
`maola.toml`. A value on the path that is not a table (`repository = "x"` where the path is `repository.url`) is a
refusal that names the path. The checks are the same for every file: the types, SPDX, the https addresses, no control
or invisible character, every string in Unicode NFC; an answer names the file and the path of the field in it,
`` `repository.url` in package.json is not an https:// address ``.

A manifest of npm or Cargo lists dependencies of npm or crates.io, not packages of this registry: do not map
`dependencies` for them, or every version that has one is refused. `examples/cargo/zerla.toml` and
`examples/npm/zerla.toml` map only what those files mean the same way.

Only the mapping, no code: the bot reads the file with the standard library of Python (`tomllib`, `json`). A wrong
`[manifest]` (another key, a `file` with a slash, an unknown `format`, a field that does not exist, a path that is not
a dotted string of keys, `fields` without `name` or `version`) is an error of the round that names the key, and no
version is published until it is fixed: the tags wait, nothing is refused, and the round after the fix publishes
them.

## `[packages]`

| Key | Default | What it changes |
|---|---|---|
| `max_size_mb` | `10` | the most the zip of a version can weigh; a bigger one is refused |

## `[owners]`

Who may register a name under a domain. A name under the host of the registry is of an account
(`forge.acme.example/mario/db` of the account `mario`); a name under any other domain (`acme.example/db`) is proven
in one of three ways, the first that applies:

1. the domain is a key here: the repository must belong to one of the accounts or organizations listed;
2. `https://<domain>/.well-known/maola` lists a prefix of the repository, one per line (`forge.acme.example/acme/`);
3. the TXT record `_maola.<domain>` holds a prefix of the repository.

The second and the third read the internet only: a domain inside a network (`.internal`, `.local`, `.localhost`,
`.lan`, `.home.arpa`) or with an address that is not public is proven only by the first.

A company registry writes its own domains here, and nobody else takes them:

```toml
[owners]
"acme.example" = ["acme", "acme-labs"]
```

Names under `official` of `[registry]` need no proof: their repository is under the organization of the registry.

## `[archives]`

| Key | Default | What it changes |
|---|---|---|
| `store` | `"registry"` on GitHub, `"archives"` elsewhere | where the zips go: `"registry"`, the releases of the registry repository itself; `"archives"`, the repositories `<name>-archive-NNN` of the owner of the registry |
| `max_packages` | `10000` | after this many, a new package goes to a new archive; the packages already there stay. Not with `"registry"` |
| `max_size_mb` | `51200` | when the zips of an archive would pass this, the archive closes and the next one opens. Not with `"registry"` |

`"registry"` needs no repository but the registry: on GitHub the token of the workflow writes its releases, and no
`ZERLA_BOT_TOKEN` is needed ([setup](setup.md)). A release holds at most 1000 zips, so a package has at most 1000
versions there. `"archives"` spreads the zips over repositories that the bot creates, or a maintainer by hand, and
needs a token that writes to them (`ZERLA_BOT_TOKEN`). A registry that changes `store` keeps the versions published
before where they are: their addresses are in `versions.toml`; the new versions go to the new place, and the
downloads count only the new place.

The rest of this section is for `"archives"`. Past 80% of either limit, the bot creates the next archive before it is needed; without the permission to create
repositories it asks the maintainers in an issue ([setup](setup.md), "The archives by hand").

An archive also closes when a maintainer writes it in `archives.toml`, the answer when the host refuses a zip:

```toml
closed = ["acme-archive-001"]
```

## `[site]`

All optional: without it the page shows the name and the Zerla basket.

| Key | Default | What it changes |
|---|---|---|
| `title` | `name` | the title of the browser tab |
| `tagline` | `""` | the line after the name in the header |
| `heading` | `"<language> packages"` | the title of the home page, with `name` of `language` of `[registry]`; the word "Maola" in it gets the strawberry |
| `description` | `""` | a paragraph under the heading of the home page |
| `owner` | none | `{ name, url }`: who runs the registry, in the footer with a link to its site |
| `accent` | the Zerla red | the color of buttons and links, `"#0b6bcb"` |
| `logo` | the Zerla basket | a file of this repository, `"assets/acme.svg"`, copied to `pages` |
| `banner` | `""` | a line above the header, for a notice: plain text, no HTML; a reader closes it with its button, and it comes back when the text changes |
| `banner_link` | `""` | where the banner leads, optional |
| `links` | `[]` | links in the header, before Publish, `{ text, url }` each: the intranet, the support of a company |
| `contact` | the issues of the registry | an address for the registry, written in the policies: `"registry@acme.example"` |
| `security_contact` | none | where a security problem is reported, privately: `"security@acme.example"`. Without it the Security page says to open an issue titled `security`, with no details, and ask a maintainer for a private channel |

The footer shows a column Policies with the files of `policies/`: `security.md`, `usage.md`, `privacy.md`, texts of
Zerla to start from. Edit them for your registry, or delete one to take it off the site. In them `{{registry}}`,
`{{owner}}`, `{{repository}}`, `{{contact}}` and `{{security}}` become the values of this registry.

The links to the registry (the icon in the header, "Report this package", the Publish page) need no key: the bot
writes them from where the registry runs, and the icon is GitHub's only on GitHub.

## `[use]`

How a project adds a package of this registry: the commands the page of each package shows, each with a copy
button, and the README of the registry lists. Without `[use]`, the command of Maola:

```toml
[use]
commands = [
    { label = "Maola", run = "maola deps add {name}" },
    { label = "Maola, one version", run = "maola deps add {name}@{version}" },
]
```

| Key | Default | What it changes |
|---|---|---|
| `commands` | `[{ label = "Maola", run = "maola deps add {name}" }]` | 1 to 10 tables, `label` and `run` each, no other key |

`label` is a text, not empty; `run` a text, not empty, on one line. Neither has a control or invisible character.
In `run` these placeholders become values, any other `{...}` is refused:

| Placeholder | On the page of a package | In the README |
|---|---|---|
| `{name}` | the name of the package | `<name>` |
| `{version}` | the version shown, the latest unless another is chosen | `<version>` |
| `{pages}` | `pages` of `[registry]` | `pages` of `[registry]` |
| `{registry}` | `name` of `[registry]` | `name` of `[registry]` |

A wrong `[use]` is an error of the round, with the key and the value: the job fails, and the page and the README
show the default until it is fixed. The README shows the `[registries]` of the `config.toml` of `maola` only when a
command starts with `maola `, and the page shows the line for `[dependencies]` of `maola.toml` only when `file` of
`[manifest]` is `maola.toml`.

`examples/` has the `zerla.toml` of a registry of Maola, of Cargo crates and of npm packages.

## `[access]`

Who registers a name and publishes a version without waiting for the maintainers. Without `[access]`, everybody: a
registry changes nothing.

```toml
[access]
register = "open"     # open | approval | members
versions = "open"     # open | approval
allow = []            # owners that never wait: "corsinvest.it", "github.com/franklupo"
```

| Key | Default | What it changes |
|---|---|---|
| `register` | `"open"` | `"open"`: a `register` goes on at once. `"approval"`: a `register` of an owner not in `allow` waits for a maintainer. `"members"`: only the owners in `allow` register; any other is refused, with ``only the owners in `allow` of [access] register names in this registry`` |
| `versions` | `"open"` | `"approval"`: every version of an owner not in `allow`, of a `version` request or of a `register`, waits for a maintainer |
| `allow` | `[]` | the owners that never wait, written as a name writes its owner: a domain (`"acme.example"`, for `acme.example/db`) or the host and an account (`"github.com/anna"`, for `github.com/anna/db`), in lower case |

An official name (`official` of `[registry]`) never waits. A wrong `[access]` is an error of the round, and until it
is fixed everything waits: `register` and `versions` are `"approval"`, and nobody is in `allow`.

A request that waits gets the label `waiting`, one answer, `waiting for the approval of the maintainers: this request
goes on by itself once they approve it`, and one comment that mentions the accounts of `maintainers`. The checks of a
`register` run first: a `register` the bot would refuse is refused at once, and never waits. A version that waits is
listed, `waits for approval: <name> <version> (commit <12 characters>)`; nothing is written for its tag, and no try
is counted. Waiting requests count toward the 5 open requests of a user: an author cannot fill the issues of the
maintainers.

**Who approves**: whoever you give triage or write on the registry repository. A maintainer approves by putting the
label `approved` on the request; the bot reads who put it from the host (the timeline of the issue: on GitHub the
event `labeled` and its `actor`, on Forgejo and Gitea the label event and its user), and asks the host the permission
of that account on the registry repository (`/collaborators/<user>/permission`: on GitHub `role_name` triage,
write, maintain or admin, or `permission` write or admin; on Forgejo and Gitea `permission` write or admin, or, when
the bot is not an admin of the registry, its owner or a team of its organization that writes to it). A label put by
anyone else is ignored and taken off. When the host does not say (the token of the bot may not read the permission),
the label does not count yet, stays, and a later run reads it again. `maintainers` grants nothing. A maintainer
refuses a request by closing it.

The label starts the request again at once (`request.yml` runs on `labeled`, for the label `approved` only), and every
round runs again each open request that waits and has it. What an approval covers:

- a `register`: the name;
- versions: the ones the bot listed on that issue before the label was put, each at the commit listed. A tag pushed
  after the label, or a tag moved to another commit, is listed again and waits for a new approval: take the label
  off and put it again.

Without a request, the round publishes no version that waits: an author opens `version <name>`.

## `[update]`

| Key | Default | What it changes |
|---|---|---|
| `from` | `"https://github.com/maola-lang/zerla"` | where `update.yml` takes the new versions of Zerla |

## An example

```toml
[registry]
name = "acme"
pages = "https://packages.acme.example"
official = "acme/pkg/"

[packages]
max_size_mb = 20

[site]
title = "Acme, Maola packages"
tagline = "what Acme builds with Maola"
heading = "The Maola packages of Acme"
description = "Every library Acme builds with Maola. A new name: ask IT."
owner = { name = "Acme Srl", url = "https://acme.example" }
accent = "#0b6bcb"
logo = "assets/acme.svg"
banner = "The registry moves to packages.acme.example on 1 March"
banner_link = "https://acme.example/news/registry"
links = [
    { text = "Intranet", url = "https://intranet.acme.example" },
    { text = "Support", url = "https://intranet.acme.example/it/support" },
]
```
