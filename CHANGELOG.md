<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Corsinvest Srl -->

# Changelog

## v0.3.2

- The footer: the registry and its description, columns of links (Packages, Registry, Policies, Project), the owner and "Powered by" on the last line; three slats in place of the fade, and strawberries that hop along them into the Zerla (still with reduced motion).
- `policies/`: security, usage and privacy, texts to start from, on the site at `#policies/<name>`. `[site] contact` and `security_contact` in `zerla.toml`. A registry that edits them adds `policies/** merge=ours` to `.gitattributes` (docs/update.md).
- The fonts (Sora, Inter, JetBrains Mono) and the scripts (marked, DOMPurify, highlight.js) are files of the site, in `site/vendor/`: the page loads nothing from Google Fonts, jsDelivr or cdnjs. On Forgejo and Gitea, add `.js`, `.css`, `.woff2` and `.txt` to the types of the nginx block (docs/setup.md).
- The title of the tab on the Publish page reads `Publish · <title>`, not `&middot;`.

## v0.3.1

- `docs/setup.md`: the proxy `/forge/` passes only a Markdown file at a commit, as plain text in a sandbox. Change the nginx block of your registry: the old one served any file of the host as HTML on the origin of the site.
- `register` keeps the id of the repository; a tag of a repository with the same address and another id is refused. A package registered before gets its id at the next round.
- The token follows a redirect only on the host of the registry, never to an object storage.
- A zip takes only plain files with portable paths: no backslash, `:`, `..`, link, submodule, or two names that differ only in case. The files weigh at most 10 times `max_size_mb` unpacked, read before any byte is loaded.
- Who may register: the owner of the repository, or a member of a team that writes to it; a collaborator is seen only when the bot has Admin.
- A refused tag, or one failed 3 times, is kept in `versions.toml` with its commit and skipped until the tag moves; a `version` request reads it again.
- A dependency is a package of this registry with that version published; a stable version does not depend on a pre-release.
- A commit that conflicts with `main` is undone, and the next commit of the run starts clean.
- The README of the latest version only: a refused tag or an older version never replaces it.
- A zip taken again after a stopped run is compared by its files, not its bytes.
- A request that fails stays open and says why; a request that publishes nothing does not write the pages.
- The avatars of the owners are kept on `pages` in `owners.json`, asked again after 7 days.
- The site hides the column Check while no version has it.
- Every git command has a timeout; pre-releases sort as SemVer says (`rc.2` before `rc.10`); a new archive takes the number after the highest; a name under the host of the registry starts with the account as the host writes it, `-` and `.` included (`github.com/mario-rossi/pino`): host and account are unique together.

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

- `update.yml`: every Monday, or by hand, a pull request with the newest version of Zerla and what changes; a conflict is an issue.
- Every file with its license header, and `LICENSE`.
- `[site]`: `banner`, `banner_link`, `links`, `description`, `owner`.
- `runner/Dockerfile`: the image of the runner for Forgejo and Gitea, Alpine with bash, git and python3 (93 MB).

## v0.1.0

The first version: the registry in git (`packages/`), the bot (`tools/registry.py`) with the requests by issue and the
round of the tags, the archives in releases with their limits, the downloads per day on `stats`, the site on `pages`,
`zerla.toml` with `[registry]`, `[packages]`, `[archives]` and `[site]`.
