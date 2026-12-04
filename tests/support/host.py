# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# A fake Forgejo behind fetch() of the bot: the real api() runs on it, with its retries, its 404 as None and its
# HostError. Issues with comments (ids, authors, times), labels, a timeline; repositories with releases, assets,
# contents, teams; the archives of the organization. Any read or write can fail on purpose: a code (401, 403, 404,
# 405, 409, 422, 500) or a timeout, a number of times. Two bots that share one host see the same state.
import datetime, itertools, json, re, urllib.error, urllib.parse

FORGE, ORG, REGISTRY = "http://x:3000", "acme", "reg"


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Failure:
    def __init__(self, method, pattern, code, times):
        self.method, self.pattern, self.code, self.times = method, re.compile(pattern), code, times

    def hits(self, method, path):
        if self.times and (self.method in (None, method)) and self.pattern.search(path):
            self.times -= 1
            return True
        return False


class FakeHost:
    def __init__(self, forge=FORGE, org=ORG, registry=REGISTRY, bot="bot"):
        self.forge, self.org, self.registry, self.bot = forge, org, registry, bot
        self.ids = itertools.count(1000)
        self.issues, self.labels, self.repos, self.attachments = {}, [], {}, {}
        self.aliases = {}  # an old full name -> the repository after a rename
        self.pulls, self.branches, self.users = [], {}, {}
        self.can_create = True
        self.failures, self.hooks, self.log = [], [], []
        self.clock = now_iso
        self.next_issue = 1
        self.repo(f"{org}/{registry}")

    def install(self, *bots):
        for bot in bots:
            bot.fetch = self.fetch
        return self

    # ---- what a test sets up

    def fail(self, method, pattern, code, times=1):
        # code: an HTTP code, or "timeout". method None: any method.
        self.failures.append(Failure(method, pattern, code, times))

    def on(self, method, pattern, hook):
        # hook(method, path, body) runs before the host answers: another run acting at that moment.
        self.hooks.append((method, re.compile(pattern), hook))

    def repo(self, full_name, owner_kind="org", files=("README.md",), folders=(), empty=False, default_branch="main",
             releases=(), teams=(), admin=False, permissions=None, rid=None):
        owner, name = full_name.split("/")
        repo = {"id": rid if rid is not None else next(self.ids), "name": name, "full_name": full_name,
                "owner": {"login": owner}, "owner_kind": owner_kind, "default_branch": default_branch, "empty": empty,
                "files": list(files), "folders": set(folders), "releases": [], "teams": list(teams), "admin": admin,
                "permissions": dict(permissions or {})}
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
        repo["releases"].append(release)
        for asset in assets:
            if isinstance(asset, str):
                asset = {"name": asset}
            data = asset.get("data", b"z" * asset.get("size", 3))
            self._asset(repo, release, asset["name"], data)
        return release

    def _asset(self, repo, release, name, data):
        uuid = f"u{next(self.ids)}"
        self.attachments[uuid] = data
        tag = urllib.parse.quote(release["tag_name"], safe="+")
        asset = {"id": next(self.ids), "name": name, "size": len(data), "uuid": uuid, "download_count": 0,
                 "browser_download_url": f"{self.forge}/{repo['full_name']}/releases/download/{tag}/{name}"}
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
        repo = self.repos[f"{self.org}/{archive}".lower()]
        return {r["tag_name"]: [a["name"] for a in r["assets"]] for r in repo["releases"]}

    # ---- the wire

    def fetch(self, request, most=None, opener=None):
        if isinstance(request, str):
            url, method, data = request, "GET", None
        else:
            url, method, data = request.full_url, request.get_method(), request.data
        path = url[len(self.forge):] if url.startswith(self.forge) else url
        path = path[len("/api/v1"):] if path.startswith("/api/v1") else path
        self.log.append((method, path))
        body = None
        if data is not None and not path.split("?")[0].endswith("/assets"):
            body = json.loads(data)
        # First what another run does at this moment, then the answer to this one: a failure, or the route.
        for hook_method, pattern, hook in list(self.hooks):
            if hook_method in (None, method) and pattern.search(path):
                hook(method, path, body)
        for failure in self.failures:
            if failure.hits(method, path):
                if failure.code == "timeout":
                    raise TimeoutError("no whole answer in 60 seconds")
                raise self._error(url, failure.code, f"injected {failure.code}")
        code, value = self.route(method, path, body, data)
        if code >= 400:
            raise self._error(url, code, value or "")
        if isinstance(value, bytes):
            return value
        return b"" if value is None else json.dumps(value).encode()

    def _error(self, url, code, text):
        error = urllib.error.HTTPError(url, code, "error", {}, None)
        error.start = json.dumps({"message": text}).encode()
        return error

    def _page(self, items, query):
        page, limit = int(query.get("page", "1")), int(query.get("limit", "50"))
        return 200, items[(page - 1) * limit:page * limit]

    def _repo(self, owner, name):
        key = f"{urllib.parse.unquote(owner)}/{urllib.parse.unquote(name)}".lower()
        return self.repos.get(key) or self.aliases.get(key)

    def _info(self, repo):
        return {k: v for k, v in repo.items() if k in ("id", "name", "full_name", "owner", "default_branch", "empty")}

    def _item(self, issue):
        return {**{k: v for k, v in issue.items() if k not in ("comments", "timeline")},
                "labels": [dict(l) for l in issue["labels"]], "comments": len(issue["comments"])}

    def route(self, method, path, body, raw):
        plain, _, query_text = path.partition("?")
        query = dict(urllib.parse.parse_qsl(query_text))
        p = plain.strip("/").split("/")
        reg = f"repos/{self.org}/{self.registry}"
        if plain.startswith("/attachments/"):
            data = self.attachments.get(p[1])
            return (200, data) if data is not None else (404, "no attachment")
        if plain == "/user":
            return 200, {"login": self.bot}
        if p[0] == "users" and len(p) == 2:
            return 200, {"login": p[1], "avatar_url": f"{self.forge}/avatars/{p[1]}"}
        if p[0] == "orgs" and len(p) == 3 and p[2] == "repos":
            if method == "GET":
                return self._page([self._info(r) for r in sorted(self.repos.values(), key=lambda r: r["id"])
                                   if r["owner"]["login"] == p[1]], query)
            if not self.can_create:
                return 403, "user should have permission to create repository"
            if f"{p[1]}/{body['name']}".lower() in self.repos:
                return 409, "The repository with the same name already exists."
            return 201, self._info(self.repo(f"{p[1]}/{body['name']}"))
        if p[0] == "repositories" and len(p) == 2:
            repo = next((r for r in self.repos.values() if str(r["id"]) == p[1]), None)
            return (200, self._info(repo)) if repo else (404, "not found")
        if p[0] == "teams" and len(p) == 4 and p[2] == "members":
            team = next((t for r in self.repos.values() for t in r["teams"] if str(t["id"]) == p[1]), None)
            if team is None:
                return 404, "no team"
            if team.get("hidden"):
                return 403, "not a member of the organization"
            return (200, {"login": p[3]}) if p[3] in team.get("members", ()) else (404, "not a member")
        if "/".join(p[:3]) == reg:
            return self._registry(method, p[3:], query, body)
        if p[0] == "repos" and len(p) >= 3:
            repo = self._repo(p[1], p[2])
            if repo is None:
                return 404, "repository not found"
            return self._repository(repo, method, p[3:], query, body, raw)
        return 404, f"no route {method} {path}"

    def _repository(self, repo, method, rest, query, body, raw):
        if not rest:
            return (200, self._info(repo)) if method == "GET" else (405, "")
        if rest[0] == "contents":
            if len(rest) == 1:
                return 200, [{"name": f, "type": "file"} for f in repo["files"]]
            folder = urllib.parse.unquote("/".join(rest[1:]))
            return (200, [{"name": "maola.toml"}]) if folder in repo["folders"] else (404, "not found")
        if rest[0] == "collaborators":
            if not repo["admin"]:
                return 403, "must be admin"
            return 200, {"permission": repo["permissions"].get(rest[1], "none")}
        if rest[0] == "teams":
            if repo["owner_kind"] != "org":
                return 405, "repo is not owned by an organization"
            return 200, [{k: v for k, v in t.items() if k != "members"} for t in repo["teams"]]
        if rest[0] == "releases":
            return self._releases(repo, method, rest[1:], query, raw)
        return 404, "no route"

    def _releases(self, repo, method, rest, query, raw):
        if not rest:
            if method == "GET":
                return self._page(repo["releases"], query)
            tag = json.loads(raw)["tag_name"] if raw else ""
            if any(r["tag_name"] == tag for r in repo["releases"]):
                return 500, "release already exists"
            return 201, self.add_release(repo["full_name"], tag)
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
                return 200, list(release["assets"])
            data = raw.split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n--", 1)[0]
            return 201, self._asset(repo, release, query["name"], data)
        if rest[1] == "assets" and method == "DELETE":
            release["assets"] = [a for a in release["assets"] if str(a["id"]) != rest[2]]
            return 204, None
        return 404, "no route"

    def _registry(self, method, rest, query, body):
        if not rest:
            return 200, self._info(self.repos[f"{self.org}/{self.registry}"])
        if rest[0] == "labels":
            if method == "GET":
                return self._page(self.labels, query)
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
            return (200, {"commit": {"message": found}}) if found is not None else (404, "branch not found")
        if rest[0] != "issues":
            return 404, "no route"
        if len(rest) == 1:
            if method == "POST":
                number = self.issue(body["title"], body.get("body", ""), user=self.bot)
                return 201, self._item(self.issues[number])
            state = query.get("state", "open")
            want = [l for l in query.get("labels", "").split(",") if l]
            items = [self._item(i) for n, i in sorted(self.issues.items())
                     if (state == "all" or i["state"] == state)
                     and all(any(l["name"] == w for l in i["labels"]) for w in want)
                     and (not query.get("created_by") or i["user"]["login"] == query["created_by"])]
            return self._page(items, query)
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
                issue["timeline"].append({"type": "close" if body["state"] == "closed" else "reopen",
                                          "created_at": self.clock()})
            issue.update({k: v for k, v in body.items() if k in ("state", "title", "body")})
            return 201, self._item(issue)
        if rest[2] == "comments":
            if method == "GET":
                return 200, [dict(c) for c in issue["comments"]]
            return 201, dict(self.comment(number, body["body"]))
        if rest[2] == "timeline":
            return self._page(issue["timeline"], query)
        if rest[2] == "labels":
            if method == "POST":
                for lid in body["labels"]:
                    label = next(l for l in self.labels if l["id"] == lid)
                    if label not in issue["labels"]:
                        issue["labels"].append(label)
                return 200, issue["labels"]
            issue["labels"] = [l for l in issue["labels"] if str(l["id"]) != rest[3]]
            return 204, None
        return 404, "no route"

    def reopen(self, number, at=None):
        self.issues[number]["state"] = "open"
        self.issues[number]["timeline"].append({"type": "reopen", "created_at": at or self.clock()})
