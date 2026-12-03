<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Corsinvest Srl -->

# Changelog

## v0.3.0

- The token of the bot goes only to its own host: a package lives in a repository of the host of the registry.
- `register` proves the domain of a name: `[owners]` of `zerla.toml`, `/.well-known/maola` or the TXT record `_maola.<domain>`. Add `[owners]` for the domains you already host.
- A package or a tag that fails no longer stops the round: the others go on, the job fails at the end with the errors.
- A commit for every version, put on top of `main` when it moved; a zip uploaded by a run that stopped is taken again.
- Every call to the network waits at most 60 seconds.
- The site: a link from a package goes out only as http(s), the scripts from a CDN carry their hash, a link that leaves the site opens in a new page, a new footer.
- GitHub is not supported yet: the bot speaks the API of Forgejo and Gitea.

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
