# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The scenarios of the bot on a real Forgejo, Gitea or GitHub: open issues, push tags in a repository of a user, wait
# for the runs of the registry, then check the answers, versions.toml and the zips of the archives (or of the releases
# of the registry, with store = "registry"). A scenario is data (a TOML file of scenarios/), its steps run in order.
# Standard library only.
#
#   python tests/live/run.py --dry-run                 the plan of every scenario, nothing read or written
#   python tests/live/run.py register_publish          one scenario, on the host of ZERLA_FORGE_URL
#
# The environment:
#   ZERLA_FORGE_URL     the host, https://forge.example or https://github.com
#   ZERLA_API           github or forgejo: the API of the host, when its address does not say it (GitHub Enterprise
#                       Server); github.com and <name>.ghe.com are GitHub, any other host Forgejo
#   ZERLA_STORE         archives or registry: where the zips are, when it is not [archives] store of zerla.toml
#   ZERLA_REGISTRY      the registry, <org>/<repository>
#   ZERLA_TOKEN_FILES   user=path pairs separated by the path separator of the system (; on Windows, : elsewhere): the
#                       file of each user holds its token. A token is read from its file only, never printed: git gets
#                       it from GIT_CONFIG_* of its environment, never in an address or a command line.
#   ZERLA_LIVE_TIMEOUT  the seconds a wait lasts at most (600)
import argparse, base64, json, os, re, subprocess, sys, tempfile, time, tomllib, urllib.error, urllib.parse, \
    urllib.request, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
SCENARIOS = os.path.join(HERE, "scenarios")
STEPS = ("repo", "tag", "issue", "comment", "close", "reopen", "round", "wait", "answer", "versions", "assets")


class Failed(Exception):
    pass


# ---- the scenarios as data

def load_scenarios(names):
    found = {}
    for file in sorted(os.listdir(SCENARIOS)):
        if file.endswith(".toml") and (not names or file[:-5] in names):
            with open(os.path.join(SCENARIOS, file), "rb") as f:
                data = tomllib.load(f)
            check_scenario(file, data)
            found[file[:-5]] = data
    missing = set(names) - set(found)
    if missing:
        raise SystemExit(f"no scenario named {', '.join(sorted(missing))} in {SCENARIOS}")
    return found


def check_scenario(file, data):
    if not isinstance(data.get("about"), str) or not isinstance(data.get("step"), list) or not data["step"]:
        raise SystemExit(f"{file}: a scenario has `about` and at least one [[step]]")
    for i, step in enumerate(data["step"], 1):
        if step.get("do") not in STEPS:
            raise SystemExit(f"{file}: step {i} does `{step.get('do')}`, one of {', '.join(STEPS)}")


def fill(value, names):
    # {run} (an id of this run), {host}, {forge} (its address), {registry}, {bot} and {user.anna} (the login of the user
# anna) in every string of a step.
    if isinstance(value, str):
        return re.sub(r"\{([a-z_.]+)\}", lambda m: str(names.get(m[1], m[0])), value)
    if isinstance(value, list):
        return [fill(v, names) for v in value]
    if isinstance(value, dict):
        return {k: fill(v, names) for k, v in value.items()}
    return value


def describe(step):
    do = step["do"]
    rest = {k: v for k, v in step.items() if k != "do"}
    shown = ", ".join(f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in rest.items() if k != "files")
    if "files" in step:
        shown += (", " if shown else "") + f"files={sorted(step['files'])}"
    return f"{do:9} {shown}"


# ---- the host

def api_base(url, kind=""):
    # The API of the host, as the bot finds it: GitHub on github.com and <name>.ghe.com, or when kind says github (a
    # GitHub Enterprise Server); Forgejo and Gitea anywhere else.
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    github = kind == "github" or (not kind and (host == "github.com" or host.endswith(".ghe.com")))
    if not github:
        return False, url.rstrip("/") + "/api/v1"
    if host == "github.com":
        return True, "https://api.github.com"
    if host.endswith(".ghe.com"):
        return True, f"https://api.{host}"
    return True, url.rstrip("/") + "/api/v3"


class Forge:
    def __init__(self, url, registry, tokens, kind=""):
        self.url, self.registry, self.tokens = url.rstrip("/"), registry, tokens
        self.host = urllib.parse.urlparse(self.url).hostname or ""
        self.github, self.base = api_base(self.url, kind)
        self.secrets = [t for t in tokens.values() if t]

    def hide(self, text):
        for secret in self.secrets:
            text = text.replace(secret, "***")
        return text

    def api(self, user, method, path, body=None):
        if self.github:
            headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                       "Authorization": f"Bearer {self.token(user)}", "User-Agent": "zerla-live"}
        else:
            headers = {"Accept": "application/json", "Authorization": f"token {self.token(user)}"}
        headers["Content-Type"] = "application/json"
        request = urllib.request.Request(f"{self.base}{path}", method=method,
                                         data=None if body is None else json.dumps(body).encode(), headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                raw = response.read()
        except urllib.error.HTTPError as error:
            if error.code == 404 and method == "GET":
                return None
            raise Failed(self.hide(f"{method} {path}: {error.code} {error.read()[:300]!r}")) from None
        return json.loads(raw) if raw else None

    def every(self, user, path):
        # Every item of a list, page after page: limit on Forgejo and Gitea, per_page on GitHub.
        sep = "&" if "?" in path else "?"
        size, key = (100, "per_page") if self.github else (50, "limit")
        found, page = [], 1
        while True:
            batch = self.api(user, "GET", f"{path}{sep}{key}={size}&page={page}") or []
            found += batch
            if len(batch) < size:
                return found
            page += 1

    def token(self, user):
        if user not in self.tokens:
            raise Failed(f"no token file for the user {user} in ZERLA_TOKEN_FILES")
        return self.tokens[user]

    def login(self, user):
        return (self.api(user, "GET", "/user") or {}).get("login") or user

    def git(self, user, *args, cwd):
        # The token in the environment of git only: an http.<host>/.extraHeader after the entries already there.
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
        count = int(env.get("GIT_CONFIG_COUNT") or 0)
        basic = base64.b64encode(f"{self.login_of[user]}:{self.token(user)}".encode()).decode()
        env[f"GIT_CONFIG_KEY_{count}"] = f"http.{self.url}/.extraHeader"
        env[f"GIT_CONFIG_VALUE_{count}"] = f"Authorization: Basic {basic}"
        env["GIT_CONFIG_COUNT"] = str(count + 1)
        found = subprocess.run(["git", "-c", "user.name=zerla-live", "-c", "user.email=zerla-live@localhost", *args],
                               cwd=cwd, env=env, capture_output=True, timeout=300)
        if found.returncode:
            raise Failed(self.hide(f"git {args[0]}: {found.stderr.decode(errors='replace').strip()}"))
        return found.stdout.decode(errors="replace").strip()

    def file(self, user, repository, path, ref="main"):
        found = self.api(user, "GET", f"/repos/{repository}/contents/{urllib.parse.quote(path)}?ref={ref}")
        return base64.b64decode(found["content"]).decode() if found and found.get("content") is not None else None


def read_tokens(spec):
    tokens = {}
    for pair in filter(None, (spec or "").split(os.pathsep)):
        user, _, path = pair.partition("=")
        with open(path.strip(), encoding="utf-8") as f:
            tokens[user.strip()] = f.read().strip()
    return tokens


# ---- the steps

class Run:
    def __init__(self, forge, names, timeout, log=print):
        self.forge, self.names, self.timeout, self.log = forge, names, timeout, log
        self.issues, self.checkouts = {}, {}

    def wait_for(self, what, test):
        # Polls test() until it returns a true value, for the timeout of the run: the runs of the registry take
        # their time, a round waits for its schedule.
        deadline, last = time.monotonic() + self.timeout, None
        while True:
            try:
                found = test()
                if found:
                    return found
            except Failed as error:
                last = error
            if time.monotonic() > deadline:
                raise Failed(f"{what}: not true after {self.timeout} s" + (f" ({last})" if last else ""))
            time.sleep(10)

    def checkout(self, user, repo):
        key = (user, repo)
        if key not in self.checkouts:
            folder = tempfile.mkdtemp(prefix="zerla-live-")
            self.forge.git(user, "init", "-q", "-b", "main", folder, cwd=folder)
            self.checkouts[key] = folder
        return self.checkouts[key]

    def remote(self, user, repo):
        return f"{self.forge.url}/{self.forge.login_of[user]}/{repo}.git"

    def write(self, folder, files):
        for path, text in files.items():
            target = os.path.join(folder, *path.split("/"))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)

    def step_repo(self, s):
        user, repo = s["user"], s["name"]
        body = {"name": repo, "default_branch": "main", "private": False}
        if self.forge.github:
            # GitHub: the user creates it with its own token (a classic token with repo, or a fine-grained one with
            # Administration); the default branch is the one of its settings, and the push below makes main.
            self.forge.api(user, "POST", "/user/repos", {"name": repo, "private": False})
        elif "admin" in self.forge.tokens and user != "admin":
            # A token of a user often lacks the scope to create repositories (write:user): the administrator of the
            # host creates it for the user.
            self.forge.api("admin", "POST", f"/admin/users/{self.forge.login_of[user]}/repos", body)
        else:
            self.forge.api(user, "POST", "/user/repos", body)
        folder = self.checkout(user, repo)
        self.write(folder, s.get("files", {"README.md": f"# {repo}\n"}))
        self.forge.git(user, "add", "-A", cwd=folder)
        self.forge.git(user, "commit", "-q", "-m", "first", cwd=folder)
        self.forge.git(user, "push", "-q", self.remote(user, repo), "HEAD:main", cwd=folder)

    def step_tag(self, s):
        user, repo = s["user"], s["repo"]
        folder = self.checkout(user, repo)
        self.write(folder, s.get("files", {}))
        self.forge.git(user, "add", "-A", cwd=folder)
        self.forge.git(user, "commit", "-q", "--allow-empty", "-m", s["tag"], cwd=folder)
        self.forge.git(user, "tag", "-f", s["tag"], cwd=folder)
        self.forge.git(user, "push", "-q", "-f", self.remote(user, repo), "HEAD:main", f"refs/tags/{s['tag']}", cwd=folder)

    def step_issue(self, s):
        made = self.forge.api(s["user"], "POST", f"/repos/{self.forge.registry}/issues",
                              {"title": s["title"], "body": s.get("body", "")})
        self.issues[s["as"]] = made["number"]
        self.log(f"          #{made['number']}")

    def number(self, s):
        if s["issue"] not in self.issues:
            raise Failed(f"no issue opened as `{s['issue']}`")
        return self.issues[s["issue"]]

    def step_comment(self, s):
        self.forge.api(s["user"], "POST", f"/repos/{self.forge.registry}/issues/{self.number(s)}/comments",
                       {"body": s["body"]})

    def state(self, s, value):
        self.forge.api(s["user"], "PATCH", f"/repos/{self.forge.registry}/issues/{self.number(s)}", {"state": value})

    def step_close(self, s):
        self.state(s, "closed")

    def step_reopen(self, s):
        self.state(s, "open")

    def step_round(self, s):
        # The round of the tags at once, not at its schedule: the workflow scan.yml dispatched by a maintainer.
        workflow = s.get("workflow", "scan.yml")
        self.forge.api(s["user"], "POST", f"/repos/{self.forge.registry}/actions/workflows/{workflow}/dispatches",
                       {"ref": "main"})

    def answers(self, number):
        # GitHub gives the comments by pages; Forgejo and Gitea all at once.
        path = f"/repos/{self.forge.registry}/issues/{number}/comments"
        if self.forge.github:
            comments = self.forge.every(self.reader, path)
        else:
            comments = self.forge.api(self.reader, "GET", path) or []
        return [c.get("body") or "" for c in comments if (c.get("user") or {}).get("login") == self.names["bot"]]

    def issue_state(self, number):
        return (self.forge.api(self.reader, "GET", f"/repos/{self.forge.registry}/issues/{number}") or {}).get("state")

    def step_wait(self, s):
        # Until the issue has as many answers of the bot as `answers` (1 by default), and the state, when given.
        number = self.number(s)
        want = s.get("answers", 1)
        self.wait_for(f"#{number}: {want} answers" + (f", {s['state']}" if "state" in s else ""),
                      lambda: len(self.answers(number)) >= want and (
                          "state" not in s or self.issue_state(number) == s["state"]))

    def step_answer(self, s):
        # The answers of the bot on the issue: each line of `has` in one of them, none of `not`, every text once.
        number = self.number(s)
        said = self.answers(number)
        text = "\n".join(said)
        for line in s.get("has", []):
            if line not in text:
                raise Failed(f"#{number}: no answer says `{line}`: {said}")
        for line in s.get("not", []):
            if line in text:
                raise Failed(f"#{number}: an answer says `{line}`")
        if len(said) != len(set(said)):
            raise Failed(f"#{number}: an answer is said twice: {said}")
        if "state" in s and self.issue_state(number) != s["state"]:
            raise Failed(f"#{number}: {self.issue_state(number)}, expected {s['state']}")

    def versions_of(self, package):
        text = self.forge.file(self.reader, self.forge.registry, f"packages/{package}/versions.toml")
        return tomllib.loads(text) if text else {}

    def step_versions(self, s):
        # versions.toml of the package on main: exactly `versions`, and the tags of `refused` and `failed`.
        def holds():
            found = self.versions_of(s["package"])
            return (sorted(found.get("versions", {})) == sorted(s.get("versions", []))
                    and all(t in found.get("refused", {}) for t in s.get("refused", []))
                    and all(t in found.get("failed", {}) for t in s.get("failed", []))) and found
        found = self.wait_for(f"versions.toml of {s['package']}", holds)
        tags = {e.get("tag") for e in found.get("versions", {}).values()}
        for table in ("refused", "failed"):
            if tags & set(found.get(table, {})):
                raise Failed(f"{s['package']}: [{table}] holds a published tag: {sorted(tags & set(found[table]))}")

    def store(self):
        # Where the zips are: ZERLA_STORE, else [archives] store of zerla.toml on main, else the default of the host.
        if os.environ.get("ZERLA_STORE"):
            return os.environ["ZERLA_STORE"]
        text = self.forge.file(self.reader, self.forge.registry, "zerla.toml")
        found = tomllib.loads(text).get("archives", {}).get("store") if text else None
        return found or ("registry" if self.forge.github else "archives")

    def owner_repos(self, owner):
        # The repositories of the owner of the registry: an organization, or on GitHub a user account.
        if self.forge.github:
            kind = (self.forge.api(self.reader, "GET", f"/users/{owner}") or {}).get("type")
            if kind != "Organization":
                mine = self.forge.login_of.get(self.reader, "").lower() == owner.lower()
                return self.forge.every(self.reader, "/user/repos?affiliation=owner" if mine
                                        else f"/users/{owner}/repos?type=owner")
        return self.forge.every(self.reader, f"/orgs/{owner}/repos")

    def step_assets(self, s):
        # The zips of the package: in the archives of the owner of the registry, or in the releases of the registry
        # itself (store = "registry"); one per version of versions.toml, no other.
        org = self.forge.registry.split("/")[0]
        tag = s["package"].replace("/", "+")
        found = []
        if self.store() == "registry":
            repos = [{"name": self.forge.registry.split("/")[1], "registry": True}]
        else:
            repos = self.owner_repos(org)
        for repo in repos:
            if repo.get("registry") or re.fullmatch(r".+-archive-\d{3}", repo["name"]):
                release = self.forge.api(self.reader, "GET",
                                         f"/repos/{org}/{repo['name']}/releases/tags/{urllib.parse.quote(tag)}")
                found += [a["name"][:-4] for a in (release or {}).get("assets") or []]
        versions = sorted(self.versions_of(s["package"]).get("versions", {}))
        if sorted(found) != versions or sorted(found) != sorted(s.get("versions", versions)):
            raise Failed(f"{s['package']}: zips {sorted(found)}, versions.toml {versions}")

    def run(self, scenario):
        # The administrator reads everything (the archives of the organization too) when its token is there.
        self.reader = "admin" if "admin" in self.forge.tokens else next(iter(self.forge.tokens))
        for i, step in enumerate(scenario["step"], 1):
            step = fill(step, self.names)
            self.log(f"  {i:2}. {describe(step)}")
            getattr(self, "step_" + step["do"])(step)


def plan(name, scenario, names, log=print):
    log(f"{name}: {scenario['about']}")
    for i, step in enumerate(scenario["step"], 1):
        log(f"  {i:2}. {describe(fill(step, names))}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="The scenarios of the bot on a real Forgejo, Gitea or GitHub.")
    parser.add_argument("scenarios", nargs="*", help="the names of scenarios/ to run (all of them by default)")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, read and write nothing")
    args = parser.parse_args(argv)
    scenarios = load_scenarios(args.scenarios)
    run_id = uuid.uuid4().hex[:6]
    url = os.environ.get("ZERLA_FORGE_URL", "")
    users = [pair.partition("=")[0].strip() for pair in filter(None, os.environ.get("ZERLA_TOKEN_FILES", "").split(os.pathsep))]
    names = {"run": run_id, "host": (urllib.parse.urlparse(url).hostname or "<host>").lower(), "forge": url or "<forge>",
             "registry": os.environ.get("ZERLA_REGISTRY", "<org>/<registry>"),
             "bot": os.environ.get("ZERLA_BOT", "<bot>")}
    if args.dry_run:
        print(f"host {url or '<ZERLA_FORGE_URL>'}, registry {names['registry']}, users with a token file: "
              f"{', '.join(users) or '<none>'}")
        for name, scenario in scenarios.items():
            users = {step["user"] for step in scenario["step"] if "user" in step}
            plan(name, scenario, {**names, **{f"user.{u}": f"<{u}>" for u in users}})
        return 0
    if not url or "ZERLA_REGISTRY" not in os.environ:
        raise SystemExit("ZERLA_FORGE_URL and ZERLA_REGISTRY are needed, and ZERLA_TOKEN_FILES")
    forge = Forge(url, os.environ["ZERLA_REGISTRY"], read_tokens(os.environ.get("ZERLA_TOKEN_FILES")),
                  os.environ.get("ZERLA_API", ""))
    if not forge.tokens:
        raise SystemExit("ZERLA_TOKEN_FILES names no token file")
    forge.login_of = {user: forge.login(user) for user in forge.tokens}
    names.update({f"user.{u}": login for u, login in forge.login_of.items()})
    if "ZERLA_BOT" not in os.environ:
        raise SystemExit("ZERLA_BOT is needed: the account of the bot, whose comments are its answers")
    failed = 0
    for index, (name, scenario) in enumerate(scenarios.items()):
        print(f"{name}: {scenario['about']}")
        try:
            # Each scenario has its own id, so its repositories and packages never meet those of another.
            Run(forge, {**names, "run": f"{run_id}{index}"}, int(os.environ.get("ZERLA_LIVE_TIMEOUT") or 600)).run(scenario)
            print(f"{name}: ok")
        except Failed as error:
            failed += 1
            print(f"{name}: FAILED: {forge.hide(str(error))}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
