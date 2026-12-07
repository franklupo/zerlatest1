<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Corsinvest Srl -->

# Set up a Zerla registry

This is for whoever runs a registry: a company for its own packages, a community, or Maola itself. At the end, people
publish with an issue and a git tag, and `maola deps add` reads your registry.

What you need:

- an organization (or account) on the host that owns the registry. With `store = "archives"` (the default on Forgejo
  and Gitea) it owns the archive repositories too, so keep it for the registry, or accept them next to your other
  repositories: the bot creates them when it may, else a maintainer creates each one by hand when the bot asks ("The
  archives by hand", below). With `store = "registry"` (the default on GitHub) the zips are releases of the registry
  itself, and no other repository is made;
- a token for the bot (below, per host): on GitHub with `store = "registry"`, the token of the workflow is enough;
- somewhere to serve the branch `pages` (below, per host);
- optional, a domain for the site and the index.

| Host | State |
|---|---|
| Forgejo | tried: Forgejo 15 with forgejo-runner 12, the whole flow |
| Gitea | the same API and workflows as Forgejo; not tried |
| Codeberg | Forgejo: the same token and workflows; runners and Pages to check |
| GitHub | the bot speaks its REST API (v0.3.12), both stores, an organization or a user account; tried with the fake host of the tests, not yet on github.com |
| GitHub Enterprise | `<name>.ghe.com` as GitHub; a GitHub Enterprise Server with `api = "github"` in `[registry]`; not tried |
| GitLab | not supported yet (see the end) |

## 1. Make the repository

Make a repository from `maola-lang/zerla` in your organization: "Use this template" on GitHub, or a clone pushed to a
new empty repository anywhere else. Any name: the registry of Maola is `maola-lang/zerla-index`.

## 2. Write `zerla.toml`

Copy `zerla.toml.example` to `zerla.toml` and write at least `[registry]`:

```toml
[registry]
name = "acme"                           # the archives are acme-archive-001, 002, ...
pages = "https://packages.acme.example" # where the branch "pages" is served
```

Every key, its default and what it changes: [configuration](configuration.md). Until this file is on `main`, the
workflows start and stop at once: nothing runs. Check it before you push, with Python 3.11 or later and nothing else:

```shell
python tools/registry.py check
```

It lists every problem with its key and its value. `check.yml` runs the same check on every pull request and push that
changes `zerla.toml`, and the round opens an issue `config error` for the maintainers when it finds one.

To ask the maintainers before a new name or a new version is taken, write `[access]`
([configuration](configuration.md#access)): `register = "approval"` or `"members"`, `versions = "approval"`, and the
owners that never wait in `allow`. **Who approves: whoever you give triage or write on the registry repository** (on
GitHub, Triage or more in the collaborators or a team; on Forgejo and Gitea, Write, or the owner, or a team that writes
to it): the bot reads that permission from the host, so its token must read the collaborators of the registry (an
admin of the registry on Forgejo and Gitea, or the teams of the organization). `maintainers` of `[registry]` only says
who is mentioned; it grants nothing.

The first round writes the `README.md` of the registry from `zerla.toml`, in place of the README of Zerla the template
brought: the title (or `name`), the `tagline`, the link to `pages`, how to publish ([publish](publish.md)), how to use
it (the commands of `[use]`, `maola deps add` by default), the owner of `[site]`, and the version of Zerla with its source (`[update] from`).
It does so only while `README.md` is missing or still the README of a version of Zerla, byte for byte: edit it
afterwards as you like, and the bot never writes it again. Write your own before the first round, and the bot leaves
it alone. The same round sets the website of the repository to `pages`, and its description to the `tagline` when
it has none, when the token may change the repository (below): else it says so, and you write them by hand
(GitHub: the repository, About; Forgejo and Gitea: Settings, Repository).

## 3. Give the bot a token

The bot pushes to this repository (`main`, `stats`, `pages`), uploads the zips, answers and closes issues, and,
with `store = "archives"` when it may, creates the archive repositories. Store its token as the secret
**`ZERLA_BOT_TOKEN`**, on the organization or on this repository. Without the secret the workflows give the bot the
token of the workflow (`github.token`): enough on GitHub with `store = "registry"`, not elsewhere. git takes it from the environment of the job, as an `http.extraHeader` for the
host of the registry only (`GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_<n>`, `GIT_CONFIG_VALUE_<n>`): never in a command line,
which any process of the runner can read, nor in the address of `origin`.

The permission to create repositories is optional. With it, the bot creates each archive itself. Without it, the bot
opens an issue when it needs one, and a maintainer creates it ("The archives by hand", below): give it when the bot
may own repositories in the organization, leave it out when only people may.

### Forgejo, Gitea, Codeberg

1. Make a user for the bot (`zerla-bot`).
2. In the organization, make a team for it:
   - permission **Write**, on **all repositories** (so it reaches the archives it creates later);
   - **Create repositories** allowed, optional: without it a maintainer creates the archives;
   - units: Code, Issues, Releases, Actions.
3. Add the bot to the team.
4. As the bot, Settings, Applications, a new token with the scopes:

   | Scope | For |
   |---|---|
   | `write:repository` | push the branches, create releases, upload the zips; the website and the description of the registry, when the team is Admin of it (else write them by hand) |
   | `write:issue` | answer and close the requests |
   | `write:organization` | optional: create the archive repositories in the organization |
   | `read:user` | the avatar of an owner on the site; the account of the bot, to find its own issue |

5. Organization, Settings, Actions, Secrets: `ZERLA_BOT_TOKEN` with the token.

### GitHub

Where the zips go decides the token: `store` of `[archives]` in `zerla.toml` ([configuration](configuration.md)).
The registry repository is public: `maola` reads its site and downloads its zips without a token.

**`store = "registry"`, the default: no token to make.** The zips are releases of the registry repository, and the
token of the workflow writes them. The workflows take `${{ secrets.ZERLA_BOT_TOKEN || github.token }}` and ask for
`contents: write` and `issues: write` themselves (`permissions:`), so nothing is stored:

1. Settings, Actions, General: Actions allowed. When the organization keeps the token of the workflows read-only and
   forbids more, allow read and write there.
2. Same page, **Allow GitHub Actions to create and approve pull requests**: `update.yml` opens its pull request with
   it. GitHub refuses the token of a workflow a push that changes `.github/workflows/`: a version of Zerla that
   changes a workflow fails its push, and a maintainer merges it by hand ([update](update.md)), or the registry
   stores a `ZERLA_BOT_TOKEN` with the permission Workflows.
3. The answers are written by `github-actions[bot]`.
4. The token of a workflow may not change the settings of the repository: write its website (`pages`) by hand, in
   About of the repository. The round tries, is refused, and goes on.

Two limits of the token of a workflow. It may read a repository of a package, but GitHub shows who writes to it only
to an account that writes to it: a `register` is taken from the owner of the repository (a user account) only, and a
repository of an organization needs a `ZERLA_BOT_TOKEN` whose account writes to it (a member of a team with Write).
It makes 1,000 calls an hour (GitHub Enterprise Cloud 15,000), a personal token 5,000: past the limit the bot waits
what GitHub says, at most 5 minutes a time, else the run fails and the next round goes on.

**`store = "archives"`: a fine-grained token.** The zips go to `<name>-archive-NNN` next to the registry, as on
Forgejo. The token of a workflow cannot write to another repository nor create one, so the bot needs
`ZERLA_BOT_TOKEN`:

1. In an organization: a bot account, member of the organization; allowed to create repositories in it (Settings,
   Member privileges), optional. The organization allows fine-grained tokens (Settings, Personal access tokens).
2. As the bot: a fine-grained token, resource owner the organization, **All repositories** (so it reaches the
   archives it creates later), with:

   | Permission | Access | For |
   |---|---|---|
   | Administration | Read and write | optional: create the archive repositories; the website and the description of the registry repository |
   | Contents | Read and write | push `main`, `stats`, `pages`; the releases and the zips |
   | Issues | Read and write | answer, label and close the requests; the issue for the maintainers |
   | Pull requests | Read and write | the pull request of `update.yml` |
   | Workflows | Read and write | `update.yml` pushes a version of Zerla that changes `.github/workflows/` |
   | Metadata | Read | required by GitHub |

3. Organization, Settings, Secrets and variables, Actions: `ZERLA_BOT_TOKEN` with the token.

In a user account the registry and its archives belong to the user, and the token is of that user: a fine-grained
token, resource owner the user, All repositories, the same permissions, stored in the registry as
`ZERLA_BOT_TOKEN`. The bot lists and creates the archives as that user (`/user/repos`), and answers with its name.

A fine-grained token expires (the organization sets how long): write the date down. A GitHub App does not expire and
does not need an account; the workflows will take its token with `actions/create-github-app-token` in a later version.

### The archives by hand

When the open archive passes 80% of `[archives]` in `zerla.toml`, or is full, the bot creates the next one,
`<name>-archive-NNN`. If the host refuses (401, 403: no permission to create repositories), the bot opens one issue,
titled `needs <name>-archive-NNN`, with the label `archive needed`: why it needs it, and the error of the host. It
mentions every account of `maintainers` in `[registry]` of `zerla.toml`, so the host mails them: fill it, or only who
watches the repository is told. While the issue is open the bot updates it, with a comment, and never opens a second
one. Requests of new packages that need the archive wait, with the label `waiting` and a short answer; their authors
have nothing to do.

What a maintainer does:

- **Forgejo, Gitea, Codeberg**: in the organization, New repository, the name the issue says, **Initialize
  repository** checked (a README), default branch `main`. The team of the bot writes to it: a team with access to all
  repositories does already; else add the repository to the team.
- **GitHub** (`store = "archives"`): in the organization, or in the user account that owns the registry, New
  repository, the name the issue says, public, **Add a README file**, default branch `main`. The token of the bot
  reaches it: a token on **All repositories** does already; else add the repository to the token.

The next round of the tags (`scan.yml`, every 30 minutes, or by hand) sees it, publishes the versions that waited,
closes their requests, and closes the issue. The bot uses a repository with that name only when it holds nothing but
a README (or `LICENSE`, `.gitignore`), or only releases of Zerla. A repository with other files or releases under that
name is never written to: the issue names it with what it holds, and the bot asks for the next number instead. Rename
or delete it, and the issue closes at the next round.

## 4. Turn on the workflows

The workflows are in `.github/workflows/`. GitHub reads that folder; Forgejo and Gitea read it too when the repository
has no `.forgejo/workflows/` or `.gitea/workflows/`. They run on `ubuntu-latest` and need `git` and `python3`.

- **GitHub**: Actions is on by default, with the hosted runners of `ubuntu-latest`. A schedule runs only on the
  default branch, and in a public repository GitHub turns the schedules off after 60 days without activity: if
  it happens, turn them on again in the tab Actions.
- **Forgejo and Gitea**: enable Actions on the instance and on the repository, and register a runner with the label
  `ubuntu-latest` on an image with `bash`, `git` and `python3`. The workflows have only `run` steps, no action in
  JavaScript, so they need no Node: `runner/Dockerfile` is Alpine with those three and the certificates, 93 MB
  against the 1.6 GB of `node:22-bookworm`. Build it on the machine of the runner, and give it as the label:

  ```shell
  docker build -t zerla-runner:0.1.0 runner
  ```

  ```
  ubuntu-latest:docker://zerla-runner:0.1.0
  ```

- **Codeberg**: Actions has to be enabled on the repository; check whether the hosted runners are available to you, or
  register your own runner with the label above.

## 5. Serve the branch `pages`

The bot writes the index and the site to the branch `pages` on the first run. Serve it at the address of `pages` in
`zerla.toml`.

- **GitHub**: Settings, Pages, Source **Deploy from a branch**, branch `pages`, folder `/ (root)`. `pages` of
  `zerla.toml` is `https://<owner>.github.io/<repository>`, the owner an organization or a user account; a custom
  domain: write it there, and a `CNAME` record to `<owner>.github.io`. The page reads a README not on `pages` from
  `raw.githubusercontent.com`, which allows other origins: no proxy is needed.
- **Codeberg**: Codeberg Pages serves the branch `pages`: `https://<organization>.codeberg.page/<repository>/`.
- **Forgejo and Gitea**: they have no Pages. Put a static server in front of the raw files of the branch: it must set
  the type from the extension (the raw files come as `text/plain` with `nosniff`) and allow other origins. It also
  sends a Content-Security-Policy: the page runs only the scripts of the site (`app.js` and `vendor/`), and shows
  images only from the site and from the hosts of `img-src`. The proxy of the READMEs passes no cookie and no login
  of the reader:

  ```nginx
  map $uri $page_type {
      default        application/octet-stream;
      ~\.html$       "text/html; charset=utf-8";
      ~\.json$       "application/json";
      ~\.md$         "text/markdown; charset=utf-8";
      ~\.svg$        "image/svg+xml";
      ~\.js$         "text/javascript";
      ~\.css$        "text/css";
      ~\.woff2$      "font/woff2";
      ~\.txt$        "text/plain; charset=utf-8";
  }
  server {
      listen 80;
      absolute_redirect off;
      location = / { rewrite ^ /index.html last; }
      # The READMEs of the packages, read by the page from the same origin: only a Markdown file of a repository at a
      # commit, as plain text in a sandbox. Anything else of the host stays off this origin: a file of any user served
      # here as HTML would run as the registry page.
      location ~ "^/forge/[^/]+/[^/]+/raw/commit/[0-9a-f]{40}/([^/]+/)*[^/]+\.md$" {
          rewrite ^/forge/(.*)$ /$1 break;
          proxy_pass https://forge.example.org;
          # The browser of a reader sends nothing of its own to the host: no cookie, no login.
          proxy_set_header Cookie "";
          proxy_set_header Authorization "";
          proxy_hide_header Content-Type;
          proxy_hide_header X-Content-Type-Options;
          proxy_hide_header Content-Security-Policy;
          proxy_hide_header Set-Cookie;
          add_header Content-Type "text/plain; charset=utf-8" always;
          add_header X-Content-Type-Options nosniff always;
          add_header Content-Security-Policy "sandbox; default-src 'none'" always;
      }
      location /forge/ { return 404; }
      location / {
          proxy_pass https://forge.example.org/acme/registry/raw/branch/pages/;
          proxy_hide_header Content-Type;
          proxy_hide_header X-Content-Type-Options;
          proxy_hide_header Content-Security-Policy;
          proxy_hide_header Set-Cookie;
          add_header Content-Type $page_type always;
          add_header X-Content-Type-Options nosniff always;
          add_header Access-Control-Allow-Origin * always;
          # The page runs only the scripts and fonts of the site, and no other site frames it.
          add_header Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https://forge.example.org; connect-src 'self'; font-src 'self'; base-uri 'none'; frame-ancestors 'none'" always;
          add_header Referrer-Policy no-referrer always;
      }
  }
  ```

  `img-src` lists the host of the registry and the hosts of the repositories of the packages: on Forgejo and Gitea
  they are the same host, `https://forge.example.org` above; on GitHub, `https://raw.githubusercontent.com
  https://avatars.githubusercontent.com`. An image of a README from any other host would tell that host who opens the
  page: the page shows it as a link, `image: <address>`, and the policy blocks it if it gets through.
## 6. Point `maola` at it

In the `config.toml` of each user (or of the machines of the company), the owners whose names come from this registry:

```toml
[registries]
"acme.example" = "https://packages.acme.example"
```

## 7. Check it

1. Run `scan.yml` by hand: it ends green and the branch `pages` appears, with `config.json`.
2. Open `<pages>/config.json`: it answers with the name of the registry.
3. Publish a first package ([publish](publish.md)): the issue gets `published <name> <version>`, and the release of
   the package appears: in the registry itself with `store = "registry"`, else in `<name>-archive-001`. Without the
   permission to create repositories, the request waits and the bot opens `needs <name>-archive-001`: create it
   ("The archives by hand"), and the next round publishes.
4. Run `stats.yml` by hand: the branch `stats` appears.

## GitLab

Not supported yet, because three things differ: the CI is `.gitlab-ci.yml` with its own syntax; a release has links,
not uploaded files (the zips would go to the generic package registry of a project); Pages is published from the
artifacts of a job, not from a branch. It needs its own CI file and its own layer in the bot.
