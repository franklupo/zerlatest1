<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Corsinvest Srl -->

# The format of a registry

What a client reads from a registry: the JSON files the bot writes on the branch `pages`, served at `pages` of
`[registry]` (`<pages>` below). A client never reads `main`, never calls the API of the host, and needs no token: the
files are public, and the zips are public downloads of the host.

Every file is UTF-8 JSON. A key can be added in a later version of Zerla with the same `format`: a client ignores a
key it does not know. A change that a client could misread (a key removed, a meaning changed) raises `format`; a
client refuses a file whose `format` it does not know. Today every `format` is `1`.

The fields of a package come from its manifest (`[manifest]` of `zerla.toml`, `maola.toml` by default): a field the
manifest of the registry does not map is empty, `""`, `[]` or `null` as said below. `config.json` says which fields
the registry reads, in `manifest.fields`.

## The files

| Path | What |
|---|---|
| `config.json` | the registry: its name, where the index is, the language, the manifest, the commands of `[use]`, the site |
| `search.json` | every package with a version, one line each, and the names registered with no version yet |
| `index/<name>.json` | one package: its data, its versions, each with its zip and its sha256 |
| `readme/<name>.md` | the README of the latest version, when it has one that is not too big |
| `readme/<name>.json` | the version and the commit `readme/<name>.md` is of |
| `downloads/<name>.json` | the downloads per day of each version, the last 90 days |
| `owners.json` | the accounts of the owners, a cache of the bot |
| `policies/<name>.md` | the policies of the registry: `security`, `usage`, `privacy` |

`<name>` is the name of the package as it is, its `/` folders of the path: `acme.example/db/sqlite` is
`index/acme.example/db/sqlite.json`. A name holds only `a-z`, `0-9`, `.`, `-`, `_` and `/`, so it needs no escape in
an address.

## `config.json`

| Key | Type | Meaning |
|---|---|---|
| `format` | number | `1` |
| `name` | string | the name of the registry, `name` of `[registry]` |
| `index` | string | the address of the folder `index/`, `<pages>/index/`, with its final `/` |
| `search` | string | the address of `search.json` |
| `registry` | object | where the registry lives: `repository` (its address on the host), `path` (`<owner>/<repository>`), `issues` (the address that opens an issue), `official` (the prefix of the official names, `""` for none), `pages` |
| `language` | object | `name` and `url`: the language of the packages, `language` of `[registry]` (Maola by default) |
| `manifest` | object | `file` (the manifest of a package, `maola.toml`), `format` (`toml` or `json`), `fields` (the fields the bot reads, sorted: `name`, `version`, `license`, ...) |
| `use` | object | `commands`: a list of `{ label, run }`, the commands of `[use]` with their placeholders `{name}`, `{version}`, `{pages}`, `{registry}` |
| `site` | object | `[site]` of `zerla.toml` for the page: `title`, `tagline`, `heading`, `description`, `accent`, `logo` (a file of `pages`), `banner`, `banner_link`, `links` (`{ text, url }`), `owner` (`{ name, url }`), `contact`, `security_contact`, `policies` (the names under `policies/`) |
| `zerla` | string | the version of Zerla that wrote the files, `""` when unknown |

## `search.json`

| Key | Type | Meaning |
|---|---|---|
| `format` | number | `1` |
| `packages` | list | one object per package with a version, below |
| `registered` | list of strings | the names registered with no version yet: not in `packages`; their `index/<name>.json` has no version |

A line of `packages`:

| Key | Type | Meaning |
|---|---|---|
| `name` | string | the name |
| `version` | string | the latest version (below) |
| `description`, `license` | string | of the latest version, `""` when none |
| `keywords` | list of strings | of the latest version |
| `created`, `updated` | string | the date (`YYYY-MM-DD`) of the commit of the oldest and of the newest version |
| `versions` | number | how many versions |
| `downloads` | number | the downloads of every version |
| `used_by` | number | how many packages of the registry depend on it in their latest version |
| `gives` | list of strings | what the latest version gives besides its code: `tools`, `source_generators`, `analyzers` (Maola) |

## `index/<name>.json`

| Key | Type | Meaning |
|---|---|---|
| `format` | number | `1` |
| `name` | string | the name |
| `repository` | string | the repository registered for the name: the versions are its tags |
| `directory` | string | the folder of the package in the repository, `""` for the whole repository |
| `description`, `license` | string | of the latest version; `license` an SPDX expression |
| `keywords` | list of strings | of the latest version |
| `homepage`, `documentation`, `issues` | string | https addresses of the latest version, `""` when none |
| `company` | object or null | `{ name, url }` of the latest version |
| `authors` | list of strings | the names of the authors, never their email |
| `dependencies`, `dev_dependencies` | list | `{ name, req }` of the latest version: `req` the lowest version it needs |
| `c_dependencies` | list | `{ name, version, license }` of the latest version: libraries in C it carries, shown, not checked |
| `used_by` | list of strings | the packages whose latest version depends on it |
| `owners` | list | `{ login, url, avatar }`: the owner of the repository |
| `deprecated` | object or null | `{ versions, reason, message, use }`: `versions` `*` or `< 2.0.0` (`<`, `<=`), `reason` `legacy`, `bug` or `other`, `use` another name or absent |
| `versions` | list | every version, the oldest first, below; empty for a name with no version |
| `downloads` | number | the downloads of every version |

A version of `versions`:

| Key | Type | Meaning |
|---|---|---|
| `version` | string | SemVer 2.0, no build metadata |
| `date` | string | the date of its commit, `YYYY-MM-DD` |
| `tag`, `commit` | string | the git tag and the commit (40 hex digits) it was read from |
| `hash` | string | `sha256-<hex>`: the hash of its files (below) |
| `archive` | object | `url` (where the zip is downloaded), `sha256` (the hex sha256 of the zip), `size` (its bytes) |
| `yanked` | boolean | a yanked version stays for who has it, and a new project does not pick it |
| `maola_version` | string | the oldest version of the language that builds it, `""` when the manifest says none; the name is of Maola, the meaning is any language's |
| `repository` | string | the repository the manifest names, `""` when none; the source is always the `repository` registered |
| `targets` | list of strings | the targets it declares, `[]` for every target |
| `tools`, `source_generators`, `analyzers` | list | what it gives besides its code (Maola): `{ command, type }` for a tool, the names of the types for the others |
| `downloads` | number | its downloads |
| `readme_url` | string | where its README is read, `""` when it has none or one too big |
| `readme_raw`, `readme_page` | string | the folder of the package at the commit, raw and as a page of the host: the relative links of the README are relative to these |
| `readme_large` | boolean | it has a README too big to show |

## Resolving and downloading

1. Read `<pages>/config.json`; check `format`.
2. Read `<index><name>.json`, with `index` of `config.json` and the name as it is. A 404 is a name not in the
   registry.
3. Choose a version of `versions`. The latest is the highest stable version not yanked, else the highest not yanked,
   else the highest, by SemVer precedence. A requirement `req` of a dependency is the lowest version it needs (MVS:
   the highest `req` among the dependents is taken).
4. Download `archive.url` and check its bytes: their count is `archive.size`, their sha256 in hex is `archive.sha256`.
   A zip that differs is refused, never unpacked.
5. Unpack it. Every file is under one top folder, `<last part of the name>-<version>/`; the paths are portable (no
   `..`, no absolute path, no name Windows refuses).
6. Optionally check `hash`: for each file, its path from the top folder and the hex sha256 of its bytes, one line
   `<sha256>  <path>\n` per file, sorted by the bytes of the path in UTF-8; `hash` is `sha256-` and the hex sha256 of
   those lines. It does not depend on the zip, so it is the same for the same files.

A client may cache `index/<name>.json` and the zips: a published version never changes its zip, its `sha256` or its
`hash`; only `yanked`, `downloads` and `deprecated` change.

## `downloads/<name>.json`

| Key | Type | Meaning |
|---|---|---|
| `format` | number | `1` |
| `totals` | object | each version with its downloads so far |
| `days` | list | `[date, { version: downloads }]` per day, the last 90; the first night has none |

## `readme/` and `owners.json`

`readme/<name>.md` is the README of the latest version as its author wrote it, with its relative links (resolve them
against `readme_raw` and `readme_page`). `readme/<name>.json` is `{ version, commit }`. `owners.json` maps a login to
`{ login, url, avatar, date }`, `date` the day the bot read it: a cache, not a list of the owners (those are in
`index/<name>.json`).

## An example

`config.json` of a registry of npm packages:

```json
{
 "format": 1,
 "name": "my-packages",
 "index": "https://packages.example.org/index/",
 "search": "https://packages.example.org/search.json",
 "registry": {"repository": "https://forge.example.org/acme/registry", "path": "acme/registry",
              "issues": "https://forge.example.org/acme/registry/issues/new", "official": "",
              "pages": "https://packages.example.org"},
 "use": {"commands": [{"label": "npm", "run": "npm install {name}@{version}"}]},
 "language": {"name": "JavaScript", "url": "https://developer.mozilla.org/docs/Web/JavaScript"},
 "manifest": {"file": "package.json", "format": "json",
              "fields": ["description", "homepage", "keywords", "license", "name", "repository", "version"]},
 "site": {"title": "", "heading": "", "policies": ["security", "usage", "privacy"]},
 "zerla": "0.3.15"
}
```

`index/forge.example.org/anna/left.json`, one version:

```json
{
 "format": 1, "name": "forge.example.org/anna/left", "description": "Pads on the left", "license": "MIT",
 "repository": "https://forge.example.org/anna/left", "directory": "", "keywords": ["pad"],
 "homepage": "", "documentation": "", "issues": "", "company": null, "authors": [],
 "dev_dependencies": [], "dependencies": [], "c_dependencies": [], "used_by": [],
 "owners": [{"login": "anna", "url": "https://forge.example.org/anna", "avatar": ""}],
 "deprecated": null, "downloads": 12,
 "versions": [{
  "version": "1.0.0", "date": "2026-12-05", "tag": "v1.0.0", "commit": "3f1c...", "hash": "sha256-9a0b...",
  "archive": {"url": "https://forge.example.org/acme/my-packages-archive-001/releases/download/forge.example.org+anna+left/1.0.0.zip",
              "sha256": "e3b0...", "size": 1834},
  "yanked": false, "maola_version": "", "repository": "https://forge.example.org/anna/left", "targets": [],
  "tools": [], "source_generators": [], "analyzers": [], "downloads": 12,
  "readme_url": "https://packages.example.org/readme/forge.example.org/anna/left.md",
  "readme_raw": "https://forge.example.org/anna/left/raw/commit/3f1c.../",
  "readme_page": "https://forge.example.org/anna/left/src/commit/3f1c.../", "readme_large": false
 }]
}
```

A client of this registry downloads `archive.url`, checks that it is 1834 bytes with the sha256 `e3b0...`, and unpacks
`left-1.0.0/`.
