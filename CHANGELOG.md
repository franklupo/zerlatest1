<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Corsinvest Srl -->

# Changelog

## v0.2.1

- `docs/update.md`: the pull request of `update.yml` explained.

## v0.2.0

- `update.yml`: every Monday, or by hand, a pull request with the newest version of zerla and what changes; a conflict is an issue.
- Every file with its license header, and `LICENSE`.
- `[site]`: `banner`, `banner_link`, `links`, `description`, `owner`.
- `runner/Dockerfile`: the image of the runner for Forgejo and Gitea, Alpine with bash, git and python3 (93 MB).

## v0.1.0

The first version: the registry in git (`packages/`), the bot (`tools/registry.py`) with the requests by issue and the
round of the tags, the archives in releases with their limits, the downloads per day on `stats`, the site on `pages`,
`zerla.toml` with `[registry]`, `[packages]`, `[archives]` and `[site]`.
