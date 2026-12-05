<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Corsinvest Srl -->

# <img src="site/logo.svg" alt="" height="44" align="top"> Zerla

**Zerla** is a package registry for [Maola <img src="docs/maola.svg" alt="" height="18">](https://github.com/maola-lang/maola) with no server and no database: a git
repository holds the registry, its workflows are the bot, releases hold the zips (of the registry itself, or of a few
more repositories), and a static site shows it all. It runs on Forgejo, Gitea and GitHub.

The registry of Maola is one of these: `maola-lang/zerla-index`, at <https://zerla.maola.dev>.

## Start a registry

1. Make a repository from this one, in an organization of yours.
2. Copy `zerla.toml.example` to `zerla.toml`, write `name` and `pages`.
3. Give the bot a token, as the secret `ZERLA_BOT_TOKEN`; on GitHub the token of the workflow is enough.
4. Serve the branch `pages`.

Then people publish with an issue and a git tag ([publish](docs/publish.md)), and `maola deps add` reads your
registry. The first round replaces this README with the README of your registry, written from `zerla.toml`: its
site, how to publish, how to use it. Once you change it, the bot never writes it again.

## Guides

| Guide | For |
|---|---|
| [setup](docs/setup.md) | the four steps, host by host: the token and its permissions, the runner, Pages |
| [configuration](docs/configuration.md) | every key of `zerla.toml`, its default and what it changes |
| [how it works](docs/how-it-works.md) | the branches, the archives, the downloads, the workflows |
| [update](docs/update.md) | taking a new version of Zerla into your registry |
| [publish](docs/publish.md) | the authors: names, the issues, `maola.toml`, what is packed, every refusal and its fix |

## License

MIT, Corsinvest Srl.
