<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Corsinvest Srl -->

# Update

A registry takes a new version of Zerla by merging this repository. The files of Zerla (`tools/`, `site/`,
`.github/workflows/`, `docs/`, `zerla.toml.example`) change; those of the registry (`zerla.toml`, `archives.toml`,
`reserved.toml`, `packages/`) are never in Zerla, so they never conflict. `README.md` is the registry's own (the round
writes it from `zerla.toml` in place of the README of Zerla, docs/how-it-works.md): `.gitattributes` keeps it in a
merge (`merge=ours`), and `update.yml` adds the line when it is missing. So are the texts of `policies/` once the registry edits them: add them to `.gitattributes`
the same way, `policies/** merge=ours`.

Every version of Zerla is a tag, `v0.1.0`, with what changes in `CHANGELOG.md`: read it, then take the tag.

## The first time

```shell
git remote add zerla https://github.com/maola-lang/zerla
git config merge.ours.driver true          # the rule of .gitattributes: README.md stays yours
echo "README.md merge=ours" >> .gitattributes
git add .gitattributes && git commit -m "Keep the README of the registry in a merge of zerla"
```

Git reads `.gitattributes` from your side of the merge, so it has to be in your registry before the first merge;
after that it comes with Zerla too. `git config` is of the clone: every clone that merges Zerla writes it once.

A registry made with "Use this template" of GitHub does not share the history of Zerla: the first merge needs
`--allow-unrelated-histories`. A registry made from a clone does not.

```shell
git fetch zerla --tags
git merge v0.1.0 --allow-unrelated-histories
```

## Every next version, by itself

`update.yml` runs every Monday, or by hand: it fetches the tags of Zerla, and when one is newer than what the
registry has merged it opens a pull request `zerla vX.Y.Z` from a branch `zerla-vX.Y.Z`, with the sections of
`CHANGELOG.md` that are new. A maintainer reads it and merges it; the bot never merges into `main` by itself. A merge
that conflicts becomes an issue with the files, to merge by hand. Where Zerla comes from is `[update] from` of
`zerla.toml`, `https://github.com/maola-lang/zerla` by default:

```toml
[update]
from = "https://github.com/maola-lang/zerla"
```

The first merge stays by hand (above): the workflow comes with it.

On GitHub the token of the workflow opens the pull request only when Settings, Actions, General, **Allow GitHub
Actions to create and approve pull requests** is on, and never pushes a change of `.github/workflows/`: a version of
Zerla that changes a workflow fails at its push, and is merged by hand (below), unless the registry has a
`ZERLA_BOT_TOKEN` with the permission Workflows (docs/setup.md).

## Every next version, by hand

```shell
git fetch zerla --tags
git merge v0.2.0
git push
```

The push changes `tools/` and `site/`, so `scan.yml` runs and the site is written again with the new page.
