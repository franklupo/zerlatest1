<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Corsinvest Srl -->

# Set up a Zerla registry

This is for whoever runs a registry: a company for its own packages, a community, or Maola itself. At the end, people
publish with an issue and a git tag, and `maola deps add` reads your registry.

What you need:

- an organization (or account) on the host that owns the registry and its archives: the archive repositories live
  there, so keep it for the registry, or accept them next to your other repositories. The bot creates them when it
  may; else a maintainer creates each one by hand when the bot asks ("The archives by hand", below);
- a bot identity with a token (below, per host);
- somewhere to serve the branch `pages` (below, per host);
- optional, a domain for the site and the index.

| Host | State |
|---|---|
| Forgejo | tried: Forgejo 15 with forgejo-runner 12, the whole flow |
| Gitea | the same API and workflows as Forgejo; not tried |
| Codeberg | Forgejo: the same token and workflows; runners and Pages to check |
| GitHub | not yet: the workflows run there, but the bot speaks the API of Forgejo and Gitea (`/api/v1`, uploads, paging) |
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
workflows start and stop at once: nothing runs.

## 3. Give the bot a token

The bot pushes to this repository (`main`, `stats`, `pages`), uploads the zips, answers and closes issues, and,
when it may, creates the archive repositories. Store its token as the secret **`ZERLA_BOT_TOKEN`**, on the
organization or on this repository. git takes it from the environment of the job, as an `http.extraHeader` for the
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
   | `write:repository` | push the branches, create releases, upload the zips |
   | `write:issue` | answer and close the requests |
   | `write:organization` | optional: create the archive repositories in the organization |
   | `read:user` | the avatar of an owner on the site; the account of the bot, to find its own issue |

5. Organization, Settings, Actions, Secrets: `ZERLA_BOT_TOKEN` with the token.

### GitHub

The `GITHUB_TOKEN` of a workflow cannot create repositories nor write to another one, so the bot needs its own token.
A fine-grained personal access token of a bot account:

1. A bot account, member of the organization; allowed to create repositories in it, optional.
2. The organization allows fine-grained tokens (Settings, Personal access tokens).
3. As the bot: a fine-grained token, resource owner the organization, **All repositories**, with:

   | Permission | Access | For |
   |---|---|---|
   | Administration | Read and write | optional: create the archive repositories |
   | Contents | Read and write | push the branches, releases, the zips |
   | Issues | Read and write | answer and close the requests |
   | Metadata | Read | required by GitHub |

4. Organization, Settings, Secrets and variables, Actions: `ZERLA_BOT_TOKEN` with the token.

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
- **GitHub**: in the organization, New repository, the name the issue says, **Add a README file**, default branch
  `main`. The token of the bot reaches it: a token on **All repositories** does already; else add the repository to
  the token.

The next round of the tags (`scan.yml`, every 30 minutes, or by hand) sees it, publishes the versions that waited,
closes their requests, and closes the issue. The bot uses a repository with that name only when it holds nothing but
a README (or `LICENSE`, `.gitignore`), or only releases of Zerla. A repository with other files or releases under that
name is never written to: the issue names it with what it holds, and the bot asks for the next number instead. Rename
or delete it, and the issue closes at the next round.

## 4. Turn on the workflows

The workflows are in `.github/workflows/`. GitHub reads that folder; Forgejo and Gitea read it too when the repository
has no `.forgejo/workflows/` or `.gitea/workflows/`. They run on `ubuntu-latest` and need `git` and `python3`.

- **GitHub**: Actions is on by default. Nothing to do.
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

- **GitHub**: Settings, Pages, Deploy from a branch, `pages`, `/ (root)`. A custom domain: write it there, and a
  `CNAME` record to `<organization>.github.io`.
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
3. Publish a first package ([publish](publish.md)): the issue gets `published <name> <version>`, and
   `<name>-archive-001` appears with its release. Without the permission to create repositories, the request waits
   and the bot opens `needs <name>-archive-001`: create it ("The archives by hand"), and the next round publishes.
4. Run `stats.yml` by hand: the branch `stats` appears.

## GitLab

Not supported yet, because three things differ: the CI is `.gitlab-ci.yml` with its own syntax; a release has links,
not uploaded files (the zips would go to the generic package registry of a project); Pages is published from the
artifacts of a job, not from a branch. It needs its own CI file and its own layer in the bot.
