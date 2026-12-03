# Update

A registry takes a new version of zerla by merging this repository. The files of zerla (`tools/`, `site/`,
`.github/workflows/`, `docs/`, `zerla.toml.example`) change; those of the registry (`zerla.toml`, `archives.toml`,
`packages/`) are never in zerla, so they never conflict. `README.md` is the registry's own: `.gitattributes` keeps it
in a merge (`merge=ours`).

Every version of zerla is a tag, `v0.1.0`, with what changes in `CHANGELOG.md`: read it, then take the tag.

## The first time

```shell
git remote add zerla https://github.com/maola-lang/zerla
git config merge.ours.driver true          # the rule of .gitattributes: README.md stays yours
echo "README.md merge=ours" >> .gitattributes
git add .gitattributes && git commit -m "Keep the README of the registry in a merge of zerla"
```

Git reads `.gitattributes` from your side of the merge, so it has to be in your registry before the first merge;
after that it comes with zerla too. `git config` is of the clone: every clone that merges zerla writes it once.

A registry made with "Use this template" of GitHub does not share the history of zerla: the first merge needs
`--allow-unrelated-histories`. A registry made from a clone does not.

```shell
git fetch zerla --tags
git merge v0.1.0 --allow-unrelated-histories
```

## Every next version

```shell
git fetch zerla --tags
git merge v0.2.0
git push
```

The push changes `tools/` and `site/`, so `scan.yml` runs and the site is written again with the new page.
