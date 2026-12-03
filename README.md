<p align="center">
  <img src="site/logo.svg" alt="zerla" height="110">
  &nbsp;&nbsp;
  <img src="docs/maola.svg" alt="Maola" height="90">
</p>

# zerla

**zerla** is a package registry for [Maola](https://github.com/maola-lang/maola) with no server and no database: a git
repository holds the registry, its workflows are the bot, the releases of a few more repositories hold the zips, and a
static site shows it all. It runs on GitHub, Forgejo and Gitea.

The registry of Maola is one of these: `maola-lang/zerla-index`, at <https://zerla.maola.dev>.

## Start a registry

1. Make a repository from this one, in an organization of yours.
2. Copy `zerla.toml.example` to `zerla.toml`, write `name` and `pages`.
3. Give the bot a token, as the secret `REGISTRY_TOKEN`.
4. Serve the branch `pages`.

Then people publish with an issue and a git tag, and `maola deps add` reads your registry.

## Guides

| Guide | For |
|---|---|
| [setup](docs/setup.md) | the four steps, host by host: the token and its permissions, the runner, Pages |
| [configuration](docs/configuration.md) | every key of `zerla.toml`, its default and what it changes |
| [how it works](docs/how-it-works.md) | the branches, the archives, the downloads, the workflows |
| [update](docs/update.md) | taking a new version of zerla into your registry |

## License

MIT, Corsinvest Srl.
