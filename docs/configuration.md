<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Corsinvest Srl -->

# Configuration

`zerla.toml`, at the root of the registry, is the only file to write. Where the registry runs (the host, the
repository) comes from the workflow, never from here. A push that changes it writes the site again at once.

## `[registry]`

| Key | Default | What it changes |
|---|---|---|
| `name` | required | the name in the header and in `config.json`; the archives are `<name>-archive-001`, `002`, ... |
| `pages` | required | the address where the branch `pages` is served: `maola` reads `<pages>/config.json` |
| `official` | `""` | a prefix only the owner of the registry publishes (`maola/pkg/` for Maola); `""` for none |
| `api` | from the host | the API of the host: `"github"` or `"forgejo"` (`"gitea"` the same). Write it only for a GitHub Enterprise Server, whose address says nothing: `github.com` and `<name>.ghe.com` are GitHub, any other host Forgejo and Gitea |
| `language` | `{ name = "Maola", url = "https://github.com/maola-lang/maola" }` | the language of the packages, named by the README of the registry ("A registry of packages for ...") and the site (the default heading, the footer, the version of the language a package needs). A wrong one is an error of the round, and Maola takes its place |
| `maintainers` | `[]` | user names of the host, without `@`: the issue the bot opens for the maintainers (an archive to create by hand) mentions each one, in its body and in every update, so the host mails them; empty, only who watches the repository is told. An entry with `@` or a space is an error of the job, and is not mentioned |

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
