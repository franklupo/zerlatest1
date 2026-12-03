# zerla

**zerla** is a package registry for [Maola](https://github.com/maola-lang/maola) that needs no server and no database:
a git repository holds the registry, its workflows are the bot, the releases of a few more repositories hold the zips,
and a static site shows it all. Clone it, write one file, and it runs, on GitHub, Forgejo or Gitea.

The registry of Maola itself is one of these: `maola-lang/zerla-index`, served at <https://zerla.maola.dev>.

## How it works

```
your repository          tag packages/cli/v0.1.0
      |
      |  an issue "register <name>" / "version <name>", or the round of the tags every 30 minutes
      v
this repository (main)   packages/<name>/package.toml, versions.toml      <- the registry, in git
      |
      |  the bot packs the folder at the tag, checks it, uploads the zip
      v
<name>-archive-001, ...  one release per package, one zip per version      <- the archives
      |
      |  the bot writes the index; every night, the downloads
      v
branch pages             config.json, search.json, index/, downloads/, readme/, the site
      |
      v
maola deps add maola/pkg/cli          the site
```

## Set up a registry

The whole guide, host by host (the token of the bot and its permissions, the runner, Pages), is
[docs/setup.md](docs/setup.md). In short:

1. **Make the repository** from this one (a template, or a clone pushed to your host), in an organization or account
   of yours.
2. **Write `zerla.toml`** from `zerla.toml.example`:

   ```toml
   [registry]
   name = "my-registry"                    # the archives are my-registry-archive-001, 002, ...
   pages = "https://registry.example.org"
   official = ""

   [packages]
   max_size_mb = 10                        # the most a zip of a version can weigh

   [archives]
   max_packages = 10000
   max_size_mb = 51200
   ```

3. **Give the bot a token** as the secret `REGISTRY_TOKEN`: it writes to this repository and creates the archive
   repositories in the same owner. On GitHub, a GitHub App with `contents: write` and `issues: write`; on Forgejo and
   Gitea, the token of a bot user with the same rights.
4. **Serve the branch `pages`**: GitHub Pages from the branch `pages`, or any static server in front of it
   (Forgejo and Gitea need one that sets the type of a file from its extension).
5. **Point `maola` at it**, in the `config.toml` of the user:

   ```toml
   [registries]
   "example.org" = "https://registry.example.org"   # the names of this owner come from this registry
   ```

The workflows do nothing until `zerla.toml` exists, so this repository itself never runs as a registry.

## The workflows

They are in `.github/workflows/`, the folder GitHub reads; Forgejo and Gitea read it too when they have no folder of
their own. They run on `ubuntu-latest` (on Forgejo and Gitea, register the runner with that label) and take the host
and the repository from the workflow (`github.server_url`, `github.repository`), so the same files run everywhere.

| Workflow | When | What |
|---|---|---|
| `request.yml` | an issue is opened | `register <name>` or `version <name>`: publishes, answers on the issue, closes it |
| `scan.yml` | every 30 minutes, or by hand | the round of the tags: every new tag of a registered package becomes a version |
| `stats.yml` | every night at 02:17 UTC, or by hand | the downloads of the day on the branch `stats`, then the index |

## What a registry holds

| Where | What |
|---|---|
| `zerla.toml` | the configuration: the only file to write |
| `packages/<name>/package.toml` | the name, its repository and folder, its owner, the archive of its zips |
| `packages/<name>/versions.toml` | every version: tag, commit, `hash`, the zip and its `sha256`, date, dependencies |
| `archives.toml` | the archives that take nothing more |
| `tools/registry.py` | the bot (until `maola registry` exists) |
| `site/` | the page, which reads only the JSON of the index |

| Branch | What | History |
|---|---|---|
| `main` | the registry and the bot | yes |
| `stats` | the downloads per day, the last 90 days | yes: a commit a night |
| `pages` | what the site and `maola` read | no: written again every time |

## The archives

A release per package, its name with `+` for `/` (`maola+pkg+cli`), a file per version (`0.1.0.zip`). A new package
goes to the last open archive; a package keeps its archive until that archive closes, then goes on in the last one.
An archive closes when its zips would pass `max_size_mb`, or when a maintainer writes it in `archives.toml`: when the
host refuses a zip, the job fails and a maintainer reads why. `maola.lock` keeps the hash of a version, never its
address, so the zips can move and no project breaks.

## The downloads

The host counts them (`download_count` of every zip); `stats.yml` writes the difference with the night before. The
site never asks the host: it reads files already on `pages`.

## Update

A registry made from this repository takes the new versions of zerla by merging it:

```shell
git remote add zerla https://github.com/maola-lang/zerla
git pull zerla main
```

## License

MIT, Corsinvest Srl.
