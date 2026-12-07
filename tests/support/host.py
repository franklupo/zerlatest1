# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# A fake Forgejo behind fetch() of the bot: the real api() runs on it, with its retries, its 404 as None and its
# HostError. Issues with comments (ids, authors, times), labels, a timeline; repositories with releases, assets,
# contents, teams; the archives of the organization. Any read or write can fail on purpose: a code (401, 403, 404,
# 405, 409, 422, 500) or a timeout, a number of times, with the headers of the answer. Two bots that share one host
# see the same state.
#
# FakeHost(github=True) is GitHub instead: the API at api.github.com, the uploads at uploads.github.com (the
# upload_url of a release, the zip as it is), lists by pages of per_page with a Link header, the pull requests in the
# list of the issues, 422 for a name already taken (a release, a label, a repository, an asset), labels named by name
# and colors without #, the permission of a collaborator instead of teams, the type of an account, an asset by its id,
# a reopen as the event "reopened", the message of a commit in commit.commit, the 403 of /user for the token of a
# workflow (app_token), the website of a repository as homepage, a label added as the event "labeled" with its actor
# (Forgejo: the type "label", body "1", and its user), the role_name of a collaborator (triage, maintain).
import datetime, itertools, json, re, urllib.error, urllib.parse

FORGE, ORG, REGISTRY = "http://x:3000", "acme", "reg"
GITHUB, GITHUB_API, GITHUB_UPLOADS = "https://github.com", "https://api.github.com", "https://uploads.github.com"


class Answer(bytes):
    # The bytes of an answer with its headers, as fetch() of the bot gives them.
    headers = {}


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Failure:
    def __init__(self, method, pattern, code, times, headers=None):
        self.method, self.pattern, self.code, self.times = method, re.compile(pattern), code, times
        self.headers = headers or {}

    def hits(self, method, path):
        if self.times and (self.method in (None, method)) and self.pattern.search(path):
            self.times -= 1
            return True
        return False


class FakeHost:
    def __init__(self, forge=None, org=ORG, registry=REGISTRY, bot="bot", github=False, owner_kind="org"):
        self.github = github
        self.forge = forge or (GITHUB if github else FORGE)
        self.api_url, self.uploads = (GITHUB_API, GITHUB_UPLOADS) if github else (self.forge + "/api/v1", None)
        self.org, self.registry, self.bot = org, registry, bot
        self.orgs = {org} if owner_kind == "org" else set()
        self.app_token = False  # GitHub: the token of a workflow, GET /user is a 403
        self.headers = {}  # the headers of the answer being written
        self.ids = itertools.count(1000)
        self.issues, self.labels, self.repos, self.attachments = {}, [], {}, {}
        self.aliases = {}  # an old full name -> the repository after a rename
        self.pulls, self.branches, self.users = [], {}, {}
        self.can_create = True
        self.failures, self.hooks, self.log = [], [], []
        self.clock = now_iso
        self.next_issue = 1
        self.repo(f"{org}/{registry}", owner_kind=owner_kind)

    def install(self, *bots):
        for bot in bots:
            bot.fetch = self.fetch
        return self

    # ---- what a test sets up

    def fail(self, method, pattern, code, times=1, headers=None):
        # code: an HTTP code, or "timeout". method None: any method. headers: of the error (Retry-After).
        self.failures.append(Failure(method, pattern, code, times, headers))

    def on(self, method, pattern, hook):
        # hook(method, path, body) runs before the host answers: another run acting at that moment.
        self.hooks.append((method, re.compile(pattern), hook))

    def repo(self, full_name, owner_kind="org", files=("README.md",), folders=(), empty=False, default_branch="main",
             releases=(), teams=(), admin=False, permissions=None, rid=None, archived=False):
        owner, name = full_name.split("/")
        repo = {"id": rid if rid is not None else next(self.ids), "name": name, "full_name": full_name,
                "owner": {"login": owner}, "owner_kind": owner_kind, "default_branch": default_branch, "empty": empty,
                "files": list(files), "folders": set(folders), "releases": [], "teams": list(teams), "admin": admin,
                "permissions": dict(permissions or {}), "archived": archived, "description": "", "website": ""}
        self.repos[full_name.lower()] = repo
        for release in releases:
            self.add_release(full_name, release["tag_name"], release.get("assets", ()))
        return repo

    def rename(self, full_name, new_name):
        repo = self.repos.pop(full_name.lower())
        repo["full_name"] = new_name
        repo["owner"] = {"login": new_name.split("/")[0]}
        repo["name"] = new_name.split("/")[1]
        self.repos[new_name.lower()] = repo
        self.aliases[full_name.lower()] = repo

    def add_release(self, full_name, tag, assets=()):
        repo = self.repos[full_name.lower()]
        release = {"id": next(self.ids), "tag_name": tag, "name": tag.replace("+", "/"), "assets": []}
        if self.github:
            release["upload_url"] = f"{self.uploads}/repos/{repo['full_name']}/releases/{release['id']}/assets{{?name,label}}"
        repo["releases"].append(release)
        for asset in assets:
            if isinstance(asset, str):
                asset = {"name": asset}
            data = asset.get("data", b"z" * asset.get("size", 3))
            self._asset(repo, release, asset["name"], data)
        return release

    def _asset(self, repo, release, name, data, state="uploaded"):
        uuid = f"u{next(self.ids)}"
        self.attachments[uuid] = data
        tag = urllib.parse.quote(release["tag_name"], safe="+")
        asset = {"id": next(self.ids), "name": name, "size": len(data), "uuid": uuid, "download_count": 0,
                 "browser_download_url": f"{self.forge}/{repo['full_name']}/releases/download/{tag}/{name}"}
        if self.github:
            # No uuid on GitHub: an asset is read by its id; a state, "starter" while an upload is half done.
            asset["_data"] = asset.pop("uuid")
            asset["state"] = state
        release["assets"].append(asset)
        return asset

    def label(self, name, color="#fbca04"):
        found = next((l for l in self.labels if l["name"] == name), None)
        if found is None:
            found = {"id": next(self.ids), "name": name, "color": color}
            self.labels.append(found)
        return found

    def issue(self, title, body="", user="u", state="open", labels=(), created_at=None, comments=(), number=None):
        number = number or self.next_issue
        self.next_issue = max(self.next_issue, number + 1)
        self.issues[number] = {
            "number": number, "title": title, "body": body, "state": state, "user": {"login": user},
            "labels": [self.label(l) if isinstance(l, str) else l for l in labels],
            "created_at": created_at or self.clock(), "comments": [], "timeline": []}
        for who, text in comments:
            self.comment(number, text, who)
        return number

    def comment(self, number, body, who=None, created_at=None):
        found = {"id": next(self.ids), "body": body, "user": {"login": who or self.bot},
                 "created_at": created_at or self.clock()}
        self.issues[number]["comments"].append(found)
        return found

    def bodies(self, number, who=None):
        who = who or self.bot
        return [c["body"] for c in self.issues[number]["comments"] if c["user"]["login"] == who]

    def state(self, number):
        return self.issues[number]["state"]

    def label_names(self, number):
        return [l["name"] for l in self.issues[number]["labels"]]

    def archive_repos(self):
        prefix = f"{self.org}/"
        return sorted(r["full_name"][len(prefix):] for r in self.repos.values()
                      if r["full_name"].startswith(prefix) and "-archive-" in r["name"])

    def assets(self, archive):
        # The zips of an archive by tag; the registry itself too (store = "registry").
        repo = self.repos[f"{self.org}/{archive}".lower()]
        return {r["tag_name"]: [a["name"] for a in r["assets"]] for r in repo["releases"]}

    # ---- the wire

    def fetch(self, request, most=None, opener=None):
        if isinstance(request, str):
            url, method, data, accept = request, "GET", None, None
        else:
            url, method, data = request.full_url, request.get_method(), request.data
            accept = request.get_header("Accept")
        upload = bool(self.uploads) and url.startswith(self.uploads)
        if upload:
            path = url[len(self.uploads):]
        elif self.github and url.startswith(self.api_url):
            path = url[len(self.api_url):]
        else:
            path = url[len(self.forge):] if url.startswith(self.forge) else url
            path = path[len("/api/v1"):] if path.startswith("/api/v1") else path
        seen = ("uploads:" if upload else "") + path  # what the log, the hooks and the failures read
        self.log.append((method, seen))
        self.headers = {}
        body = None
        if data is not None and not path.split("?")[0].endswith("/assets"):
            body = json.loads(data)
        # First what another run does at this moment, then the answer to this one: a failure, or the route.
        for hook_method, pattern, hook in list(self.hooks):
            if hook_method in (None, method) and pattern.search(seen):
                hook(method, seen, body)
        for failure in self.failures:
            if failure.hits(method, seen):
                if failure.code == "timeout":
                    raise TimeoutError("no whole answer in 60 seconds")
                raise self._error(url, failure.code, f"injected {failure.code}", failure.headers)
        if upload:
            code, value = self._upload(method, path, data)
        else:
            code, value = self.route(method, path, body, data, accept)
        if code >= 400:
            raise self._error(url, code, value or "")
        found = Answer(value if isinstance(value, bytes) else b"" if value is None else json.dumps(value).encode())
        found.headers = dict(self.headers)
        return found

    def _error(self, url, code, text, headers=None):
        error = urllib.error.HTTPError(url, code, "error", dict(headers or {}), None)
        if self.github and code == 422 and text in ("already_exists", "invalid"):
            # The form of GitHub: a message and the errors with their code.
            error.start = json.dumps({"message": "Validation Failed", "errors": [{"code": text}]}).encode()
        else:
            error.start = json.dumps({"message": text}).encode()
        return error

    def _page(self, items, query, plain=""):
        page = int(query.get("page", "1"))
        if not self.github:
            limit = int(query.get("limit", "50"))
            return 200, items[(page - 1) * limit:page * limit]
        # GitHub: per_page (30 by default, 100 at most), and a Link header to the next page while there is one.
        limit = min(int(query.get("per_page", "30")), 100)
        if page * limit < len(items):
            nxt = urllib.parse.urlencode({**query, "page": str(page + 1)})
            self.headers["Link"] = (f'<{self.api_url}{plain}?{nxt}>; rel="next", '
                                    f'<{self.api_url}{plain}?{urllib.parse.urlencode({**query, "page": "1"})}>; '
                                    f'rel="first"')
        return 200, items[(page - 1) * limit:page * limit]

    def _repo(self, owner, name):
        key = f"{urllib.parse.unquote(owner)}/{urllib.parse.unquote(name)}".lower()
        return self.repos.get(key) or self.aliases.get(key)

    def _info(self, repo):
        return {k: v for k, v in repo.items() if k in ("id", "name", "full_name", "owner", "default_branch", "empty",
                                                     "archived")}

    def _item(self, issue):
        return {**{k: v for k, v in issue.items() if k not in ("comments", "timeline")},
                "labels": [dict(l) for l in issue["labels"]], "comments": len(issue["comments"])}

    def _owned(self, login, query, plain):
        return self._page([self._info(r) for r in sorted(self.repos.values(), key=lambda r: r["id"])
                           if r["owner"]["login"] == login], query, plain)

    def _create(self, owner, body, owner_kind):
        if not self.can_create:
            if self.github:
                return 403, "Resource not accessible by integration"
            return 403, "user should have permission to create repository"
        if f"{owner}/{body['name']}".lower() in self.repos:
            if self.github:
                return 422, "already_exists"
            return 409, "The repository with the same name already exists."
        self.created_with = dict(body)
        return 201, self._info(self.repo(f"{owner}/{body['name']}", owner_kind=owner_kind))

    def route(self, method, path, body, raw, accept=None):
        plain, _, query_text = path.partition("?")
        query = dict(urllib.parse.parse_qsl(query_text))
        p = plain.strip("/").split("/")
        reg = f"repos/{self.org}/{self.registry}"
        if plain.startswith("/attachments/") and not self.github:
            data = self.attachments.get(p[1])
            return (200, data) if data is not None else (404, "no attachment")
        if plain == "/user":
            if self.github and self.app_token:
                return 403, "Resource not accessible by integration"
            return 200, {"login": self.bot}
        if self.github and plain == "/user/repos":
            if method == "GET":
                return self._owned(self.bot, query, plain)
            return self._create(self.bot, body, "user")
        if p[0] == "users" and len(p) == 2:
            found = {"login": p[1], "avatar_url": f"{self.forge}/avatars/{p[1]}"}
            if self.github:
                found["type"] = "Organization" if p[1] in self.orgs else "User"
            return 200, found
        if self.github and p[0] == "users" and len(p) == 3 and p[2] == "repos":
            return self._owned(p[1], query, plain)
        if p[0] == "orgs" and len(p) == 3 and p[2] == "repos":
            if self.github and p[1] not in self.orgs:
                return 404, "Not Found"
            if method == "GET":
                return self._owned(p[1], query, plain)
            return self._create(p[1], body, "org")
        if p[0] == "repositories" and len(p) == 2:
            repo = next((r for r in self.repos.values() if str(r["id"]) == p[1]), None)
            return (200, self._info(repo)) if repo else (404, "not found")
        if p[0] == "teams" and len(p) == 4 and p[2] == "members" and not self.github:
            team = next((t for r in self.repos.values() for t in r["teams"] if str(t["id"]) == p[1]), None)
            if team is None:
                return 404, "no team"
            if team.get("hidden"):
                return 403, "not a member of the organization"
            return (200, {"login": p[3]}) if p[3] in team.get("members", ()) else (404, "not a member")
        if "/".join(p[:3]) == reg and (not self.github or p[3:4] not in (["releases"], ["contents"])):
            return self._registry(method, p[3:], query, body, plain)
        if p[0] == "repos" and len(p) >= 3:
            repo = self._repo(p[1], p[2])
            if repo is None:
                return 404, "repository not found"
            return self._repository(repo, method, p[3:], query, body, raw, plain, accept)
        return 404, f"no route {method} {path}"

    def _upload(self, method, path, data):
        # GitHub: POST <uploads>/repos/<owner>/<repo>/releases/<id>/assets?name=<name>, the bytes of the zip as they are.
        plain, _, query_text = path.partition("?")
        query = dict(urllib.parse.parse_qsl(query_text))
        p = plain.strip("/").split("/")
        repo = self._repo(p[1], p[2]) if len(p) == 6 and p[0] == "repos" and p[5] == "assets" else None
        if repo is None or method != "POST":
            return 404, f"no route {method} uploads:{path}"
        release = next((r for r in repo["releases"] if str(r["id"]) == p[4]), None)
        if release is None:
            return 404, "Not Found"
        if any(a["name"] == query["name"] for a in release["assets"]):
            return 422, "already_exists"
        return 201, self._asset(repo, release, query["name"], data)

    def _repository(self, repo, method, rest, query, body, raw, plain="", accept=None):
        if not rest:
            return (200, self._info(repo)) if method == "GET" else (405, "")
        if rest[0] == "contents":
            if self.github and repo["empty"]:
                return 404, "This repository is empty."
            if len(rest) == 1:
                return 200, [{"name": f, "type": "file"} for f in repo["files"]]
            folder = urllib.parse.unquote("/".join(rest[1:]))
            return (200, [{"name": "maola.toml"}]) if folder in repo["folders"] else (404, "not found")
        if rest[0] == "collaborators":
            if not repo["admin"]:
                return 403, "Must have push access to view collaborator permission." if self.github else "must be admin"
            permission = repo["permissions"].get(rest[1], "none")
            if self.github:
                # GitHub: permission is admin, write, read or none; role_name says triage and maintain too.
                legacy = {"triage": "read", "maintain": "write"}.get(permission, permission)
                return 200, {"permission": legacy, "role_name": permission}
            return 200, {"permission": permission}
        if rest[0] == "teams" and not self.github:
            if repo["owner_kind"] != "org":
                return 405, "repo is not owned by an organization"
            return 200, [{k: v for k, v in t.items() if k != "members"} for t in repo["teams"]]
        if rest[0] == "releases":
            return self._releases(repo, method, rest[1:], query, raw, plain, accept)
        return 404, "no route"

    def _releases(self, repo, method, rest, query, raw, plain="", accept=None):
        if not rest:
            if method == "GET":
                return self._page(repo["releases"], query, plain)
            sent = json.loads(raw) if raw else {}
            tag = sent.get("tag_name", "")
            if repo.get("archived"):
                # An archived repository: Forgejo answers 500 to a new release, GitHub 403.
                return (403, "Repository was archived so is read-only.") if self.github else (500, "repo is archived")
            if any(r["tag_name"] == tag for r in repo["releases"]):
                return (422, "already_exists") if self.github else (500, "release already exists")
            made = self.add_release(repo["full_name"], tag)
            made["sent"] = sent
            return 201, made
        if self.github and rest[0] == "assets" and len(rest) == 2:
            # GitHub: an asset by its id, under the releases of the repository.
            release, asset = next(((r, a) for r in repo["releases"] for a in r["assets"] if str(a["id"]) == rest[1]),
                                  (None, None))
            if asset is None:
                return 404, "Not Found"
            if method == "DELETE":
                release["assets"].remove(asset)
                return 204, None
            if accept == "application/octet-stream":
                return 200, self.attachments[asset["_data"]]
            return 200, {k: v for k, v in asset.items() if k != "_data"}
        if rest[0] == "tags":
            tag = urllib.parse.unquote(rest[1])
            found = next((r for r in repo["releases"] if r["tag_name"] == tag), None)
            return (200, found) if found else (404, "release not found")
        release = next((r for r in repo["releases"] if str(r["id"]) == rest[0]), None)
        if release is None:
            return 404, "release not found"
        if len(rest) == 1:
            if method == "DELETE":
                repo["releases"].remove(release)
                return 204, None
            return 200, release
        if rest[1] == "assets" and len(rest) == 2:
            if method == "GET":
                if self.github:
                    return self._page(list(release["assets"]), query, plain)
                return 200, list(release["assets"])
            if self.github:
                return 404, "an upload goes to uploads.github.com"
            data = raw.split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n--", 1)[0]
            return 201, self._asset(repo, release, query["name"], data)
        if rest[1] == "assets" and method == "DELETE" and not self.github:
            release["assets"] = [a for a in release["assets"] if str(a["id"]) != rest[2]]
            return 204, None
        return 404, "no route"

    def _registry(self, method, rest, query, body, plain=""):
        if not rest:
            # The website is homepage on GitHub, website on Forgejo and Gitea; a PATCH changes it and the description.
            repo = self.repos[f"{self.org}/{self.registry}"]
            key = "homepage" if self.github else "website"
            if method == "PATCH":
                if key in body:
                    repo["website"] = body[key]
                if "description" in body:
                    repo["description"] = body["description"]
            return 200, {**self._info(repo), "description": repo["description"], key: repo["website"]}
        if rest[0] in ("collaborators", "teams"):
            return self._repository(self.repos[f"{self.org}/{self.registry}"], method, rest, query, body, None, plain)
        if rest[0] == "labels":
            if method == "GET":
                return self._page(self.labels, query, plain)
            if self.github and (body.get("color", "").startswith("#")
                                or any(l["name"] == body["name"] for l in self.labels)):
                return 422, "invalid" if body.get("color", "").startswith("#") else "already_exists"
            return 201, self.label(body["name"], body.get("color", ""))
        if rest[0] == "pulls":
            if method == "GET":
                return 200, list(self.pulls)
            if any(p["head"]["ref"] == body["head"] for p in self.pulls):
                return 409, "pull request already exists"
            self.pulls.append({"head": {"ref": body["head"]}, "title": body["title"]})
            return 201, self.pulls[-1]
        if rest[0] == "branches":
            found = self.branches.get(rest[1])
            if found is None:
                return 404, "branch not found"
            if self.github:
                return 200, {"name": rest[1], "commit": {"sha": "0" * 40, "commit": {"message": found}}}
            return 200, {"commit": {"message": found}}
        if rest[0] != "issues":
            return 404, "no route"
        if len(rest) == 1:
            if method == "POST":
                number = self.issue(body["title"], body.get("body", ""), user=self.bot)
                return 201, self._item(self.issues[number])
            state = query.get("state", "open")
            want = [l for l in query.get("labels", "").split(",") if l]
            by = query.get("creator" if self.github else "created_by")
            items = [self._item(i) for n, i in sorted(self.issues.items())
                     if (state == "all" or i["state"] == state)
                     and all(any(l["name"] == w for l in i["labels"]) for w in want)
                     and (not by or i["user"]["login"] == by)]
            if self.github and not want and not by and state in ("open", "all"):
                # GitHub lists the open pull requests with the issues, marked pull_request.
                items += [{"number": 9000 + k, "title": pull["title"], "body": "", "state": "open",
                           "user": {"login": self.bot}, "labels": [], "comments": 0, "created_at": self.clock(),
                           "pull_request": {"url": "x"}} for k, pull in enumerate(self.pulls)]
            return self._page(items, query, plain)
        if rest[1] == "comments" and len(rest) == 3:  # DELETE /issues/comments/{id}
            for issue in self.issues.values():
                issue["comments"] = [c for c in issue["comments"] if str(c["id"]) != rest[2]]
            return 204, None
        number = int(rest[1])
        issue = self.issues.get(number)
        if issue is None:
            return 404, "issue not found"
        if len(rest) == 2:
            if method == "GET":
                return 200, self._item(issue)
            if body.get("state") and body["state"] != issue["state"]:
                issue["timeline"].append(self._event(body["state"] == "closed", self.clock()))
            issue.update({k: v for k, v in body.items() if k in ("state", "title", "body")})
            return 201, self._item(issue)
        if rest[2] == "comments":
            if method == "GET":
                if self.github:
                    return self._page([dict(c) for c in issue["comments"]], query, plain)
                return 200, [dict(c) for c in issue["comments"]]
            return 201, dict(self.comment(number, body["body"]))
        if rest[2] == "timeline":
            return self._page(issue["timeline"], query, plain)
        if rest[2] == "labels":
            if method == "POST":
                for lid in body["labels"]:
                    # GitHub names a label, and makes it when it does not exist; Forgejo gives its id.
                    if self.github:
                        if not isinstance(lid, str):
                            return 422, "invalid"
                        label = self.label(lid)
                    else:
                        label = next(l for l in self.labels if l["id"] == lid)
                    if label not in issue["labels"]:
                        issue["labels"].append(label)
                        issue["timeline"].append(self._label_event(label, True, self.bot, self.clock()))
                return 200, issue["labels"]
            key = "name" if self.github else "id"
            for label in [l for l in issue["labels"] if str(l[key]) == urllib.parse.unquote(rest[3])]:
                issue["labels"].remove(label)
                issue["timeline"].append(self._label_event(label, False, self.bot, self.clock()))
            return 204, None
        return 404, "no route"

    def _event(self, closed, at):
        # A close or a reopen in the timeline: Forgejo writes its type, GitHub its event.
        if self.github:
            return {"event": "closed" if closed else "reopened", "created_at": at}
        return {"type": "close" if closed else "reopen", "created_at": at}

    def _label_event(self, label, added, who, at):
        # A label put on or taken off in the timeline: GitHub "labeled" with its actor, Forgejo the type "label" with
        # body "1" for an add and its user.
        if self.github:
            return {"event": "labeled" if added else "unlabeled", "label": {"name": label["name"]},
                    "actor": {"login": who}, "created_at": at}
        return {"type": "label", "label": dict(label), "body": "1" if added else "", "user": {"login": who},
                "created_at": at}

    def add_label(self, number, name, who, at=None):
        # Someone of the host puts a label on the issue: the timeline says who.
        label = self.label(name)
        issue = self.issues[number]
        if label not in issue["labels"]:
            issue["labels"].append(label)
        issue["timeline"].append(self._label_event(label, True, who, at or self.clock()))

    def reopen(self, number, at=None):
        self.issues[number]["state"] = "open"
        self.issues[number]["timeline"].append(self._event(False, at or self.clock()))
