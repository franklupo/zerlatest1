# Zerla test 1

a test registry on GitHub

A registry of packages for [Maola](https://github.com/maola-lang/maola). The packages, their versions and their documentation: <https://franklupo.github.io/zerlatest1>.

## Publish a package

Register the name once with an issue `register <name>` of this repository, then tag each version, `v1.2.0`: the bot publishes it and answers on the issue. The names, the issues, `maola.toml` and every refusal: [publish](docs/publish.md), and the site, <https://franklupo.github.io/zerlatest1>.

## Use it from Maola

In the `config.toml` of `maola`, the owners whose names come from this registry, a domain or an account of its host:

```toml
[registries]
"<owner>" = "https://franklupo.github.io/zerlatest1"
```

Then add a package to a project:

```shell
maola deps add <name>
```

Run by [Corsinvest](https://www.corsinvest.it).

Made with [Zerla 0.3.13](https://github.com/maola-lang/zerla).
