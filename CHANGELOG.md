# Changelog

## Next

- `[site]`: `banner`, `banner_link`, `links`, `description`, `owner`.
- `runner/Dockerfile`: the image of the runner for Forgejo and Gitea, Alpine with bash, git and python3 (93 MB).

## v0.1.0

The first version: the registry in git (`packages/`), the bot (`tools/registry.py`) with the requests by issue and the
round of the tags, the archives in releases with their limits, the downloads per day on `stats`, the site on `pages`,
`zerla.toml` with `[registry]`, `[packages]`, `[archives]` and `[site]`.
