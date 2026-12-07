# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The bot of a Zerla registry, a stand-in for `maola registry` (proposal 2026-12-03-090211 of Maola). Commands:
#   stats           the downloads of the night on the branch "stats", then the index
#   issue           handles the issue of the event (register <name> / version <name>)
#   scan [name]     finds the new tags of the registered packages and publishes them
#   update          opens a pull request with the newest version of Zerla
#   check [path]    the problems of zerla.toml (by default the one of the folder), exit 1 on any; no network
#   index           writes the branch "pages": config.json, search.json, index/<name>.json
import base64, datetime, hashlib, http.client, io, ipaddress, shutil, json, os, re, socket, ssl, subprocess, sys, tempfile, threading, time, tomllib, unicodedata, urllib.error, urllib.parse, urllib.request, zipfile

# tools/manifest.py, next to this file: the manifest of a package as [manifest] of zerla.toml says.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import manifest as manifests  # noqa: E402
# tools/config.py: what each key of zerla.toml may be, for the round and for `check`.
import config as configs  # noqa: E402
from config import HIDDEN, JOINERS, MAX_MARKS, hidden_character, visible, shown_value  # noqa: E402

# `check [path]`: the problems of zerla.toml, before anything of a workflow is read. No network, no token.
if __name__ == "__main__" and sys.argv[1:2] == ["check"]:
    sys.exit(configs.check(*sys.argv[2:3]))

# Where the registry runs: from the workflow (github.server_url, github.repository), the same on GitHub, Forgejo
# and Gitea; what it is: zerla.toml at the root, the only file to write after the clone.
FORGE = os.environ["FORGE_URL"].rstrip("/")
TOKEN = os.environ["ZERLA_BOT_TOKEN"]
ORG, REGISTRY = os.environ["REGISTRY_REPOSITORY"].split("/")
# FATAL: the problems of zerla.toml the bot cannot run with (not TOML, [registry] without a right name or pages, an
# unknown api or store). The bot then stands on what it can read, and the round only tells the maintainers and fails.
try:
    with open(os.path.join(os.getcwd(), "zerla.toml"), "rb") as config_file:
        CONFIG = tomllib.load(config_file)
    FATAL = configs.fatal(CONFIG)
except tomllib.TOMLDecodeError as error:
    CONFIG, FATAL = {}, [f"zerla.toml is not TOML: {error}"]
if FATAL:
    CONFIG = configs.standing(CONFIG, REGISTRY)
PAGES = CONFIG["registry"]["pages"].rstrip("/")
# The API the bot speaks: GitHub on github.com and on GitHub Enterprise Cloud (<name>.ghe.com); a GitHub Enterprise
# Server is named by `api = "github"` in [registry] of zerla.toml, since its address says nothing. Anywhere else the
# API of Forgejo and Gitea, /api/v1.
FORGE_HOST = (urllib.parse.urlparse(FORGE).hostname or "").lower()
API_KIND = CONFIG["registry"].get("api") or (
    "github" if FORGE_HOST == "github.com" or FORGE_HOST.endswith(".ghe.com") else "forgejo")
GITHUB = API_KIND == "github"
# The address of the API, and of the uploads of GitHub (a release gives its own upload_url, this is the fallback).
if not GITHUB:
    API = UPLOADS = FORGE + "/api/v1"
elif FORGE_HOST == "github.com":
    API, UPLOADS = "https://api.github.com", "https://uploads.github.com"
elif FORGE_HOST.endswith(".ghe.com"):
    API, UPLOADS = f"https://api.{FORGE_HOST}", f"https://uploads.{FORGE_HOST}"
else:
    API, UPLOADS = FORGE + "/api/v3", FORGE + "/api/uploads"
# Where the zips go, `store` of [archives]: "archives", the repositories <name>-archive-NNN next to the registry (the
# default on Forgejo and Gitea: a token that may write to them, ZERLA_BOT_TOKEN), or "registry", the releases of this
# repository itself (the default on GitHub: the token of the workflow writes there, no other repository is made).
STORE = CONFIG.get("archives", {}).get("store") or ("registry" if GITHUB else "archives")
# The archives: <name>-archive-001, 002, ...; their limits in zerla.toml, the closed ones in archives.toml. A package
# keeps the archive of its first version, until its release has RELEASE_FILES versions or the archive closes.
ARCHIVE_PREFIX = CONFIG["registry"]["name"] + "-archive-"
RELEASE_FILES = 1000
MAX_ARCHIVE = CONFIG.get("packages", {}).get("max_size_mb", 10) * 1024 * 1024  # the most a zip of a version weighs
NAME = re.compile(r"^[a-z0-9.-]+\.[a-z]+(/[a-z0-9_]+)+$")
# The names that only the owner of the registry publishes (maola/pkg/... for Maola), "" for none.
OFFICIAL = CONFIG["registry"].get("official", "")
# [manifest] of zerla.toml: the file that makes a folder a package and the place of each field in it; without it, the
# maola.toml of Maola. A wrong [manifest] is an error of the round, and no version is published until it is fixed:
# MANIFEST is None then (manifest_config()).
MANIFEST, MANIFEST_PROBLEMS = manifests.config(CONFIG.get("manifest"))
# SemVer 2.0, strict and ASCII: numbers without leading zeros, a pre-release of identifiers of 0-9, A-Z, a-z and -,
# never empty, a numeric one without leading zeros. Always with fullmatch: a $ also takes a text that ends with a
# newline. Build metadata is refused, with its reason (semver_problem).
NUMBER = r"(0|[1-9][0-9]*)"
IDENTIFIER = r"(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
SEMVER = re.compile(rf"{NUMBER}\.{NUMBER}\.{NUMBER}(?:-({IDENTIFIER}(?:\.{IDENTIFIER})*))?")
BUILD = re.compile(r"[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*")
# The most digits of a number of a version, MAJOR, MINOR, PATCH or a numeric pre-release identifier: a longer one is
# refused (2^64 has 20 digits).
NUMBER_DIGITS = 20
# The most a README weighs to be shown on the page: a bigger one is linked in the repository.
README_MAX = 512 * 1024
ROOT = os.getcwd()
# A read from the network takes at most this long in all, the answer and its bytes: a host that does not answer, or
# answers one byte at a time, fails the step, it never hangs it.
TIMEOUT = 60
# The most a domain lists in /.well-known/maola, or says in a TXT record: prefixes, one per line.
PROOF_MAX = 64 * 1024
# A read of the API of the host: lists of releases and issues, never more than this.
API_MAX = 32 * 1024 * 1024
# The new tags a package publishes in one round; the others wait for the next round, so one repository with a
# thousand tags does not hold the round, nor write a thousand commits.
MAX_NEW_TAGS = 10
# The files of a version: more are refused, before any byte is read.
MAX_ENTRIES = 20000
# A git command (a fetch of a big repository, a push) waits longer, but never until the runner kills the job.
GIT_TIMEOUT = 600
# The files of a version, unpacked, weigh at most this many times the zip: read before git show, so a huge blob is
# refused from its size and never loaded in memory.
UNPACKED_RATIO = 10
# A tag whose repository cannot be read this many times at the same commit (a fetch, cat-file, the pack) becomes a
# refusal: a broken repository does not fail every round forever. A failure of the host or of the registry (the API,
# an upload, the archive) counts no try: it is never the author's, and every round tries it again.
MAX_TRIES = 3
# The open requests (register, version) of one user: a request with this many open requests of its user older than
# itself is closed with its reason, so a handful of issues does not hold the runner. Older: a lower number, so in a
# burst the newest are closed, whatever the order the runs take.
MAX_OPEN_REQUESTS = 5
# The avatar of an owner, cached on pages, is asked again after this many days.
OWNER_DAYS = 7
# A repository of a package is a repository of this host: the token of the bot goes only there, and the host says who
# can write to it.
REPOSITORY = re.compile(re.escape(FORGE) + r"/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


# The README of the versions published in this run, (version, text) by name: index() takes it when that version is
# the latest, and does not read it again from the repository.
NEW_READMES = {}
# What this run decided for each package, by name: the versions it published, the tags it refused or failed, the
# archive it moved to. When main moved meanwhile, commit_package writes these again over main (merge_versions).
DECISIONS = {}


class Refused(Exception):
    # waits_for: "<name> <version>" of a dependency not published yet; the round reads the tag again once it is.
    def __init__(self, reason, waits_for=""):
        super().__init__(reason)
        self.waits_for = waits_for


class Unreadable(Exception):
    # The repository of the author cannot be read at a tag: the only failure that counts a try (MAX_TRIES).
    pass


# What failed in this run, not by a refusal: printed at the end, and the command exits with 1.
ERRORS = []
STARTED = datetime.datetime.now(datetime.timezone.utc)


def cut(text, most):
    # A text for an answer: one line, at most `most` characters, cut between two words.
    text = " ".join(str(text).split())
    if len(text) <= most:
        return text
    return text[:most - 4].rsplit(" ", 1)[0] + " ..."


def failure(error):
    # The text of an error, without the token of an address: for git, the line that says why, never its whole
    # output cut in the middle of a word.
    if isinstance(error, subprocess.CalledProcessError):
        lines = [l.strip() for l in (error.stderr or b"").decode(errors="replace").splitlines() if l.strip()]
        why = next((l for l in lines if l.startswith(("fatal:", "error:"))), lines[0] if lines else f"exit {error.returncode}")
        text = f"git {error.cmd[1]} failed: {why}"
    elif isinstance(error, subprocess.TimeoutExpired):
        text = f"git {error.cmd[1]} took more than {error.timeout:g} seconds"
    else:
        text = str(error)
    secret = base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
    return cut(text.replace(TOKEN, "***").replace(secret, "***"), 300)


class SameHost(urllib.request.HTTPRedirectHandler):
    # urllib copies every header to the address of a redirect, on any host: the token follows only on this host, so
    # an object storage behind a download (SERVE_DIRECT of Forgejo and Gitea) never receives it.
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        # On GitHub the API and the uploads have hosts of their own: the token follows there too, never to the storage
        # of a zip (objects.githubusercontent.com).
        if new is not None and not newurl.startswith((FORGE + "/", API + "/", UPLOADS + "/")):
            new.remove_header("Authorization")
        return new


OPENER = urllib.request.build_opener(SameHost)
# A read without the token, anywhere: the DNS, a README.
PLAIN = urllib.request.build_opener()


class TooBig(Exception):
    pass


def in_time(work):
    # work() in a thread, waited for TIMEOUT seconds in all: the connection, the headers, every redirect and the
    # bytes together. A host that sends its headers one byte at a time, or redirects again and again, fails the
    # step and never holds it. The late thread is left behind: it only reads, and its socket timeout ends it.
    box = {}

    def run():
        try:
            box["value"] = work()
        except BaseException as error:
            box["error"] = error
    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(TIMEOUT)
    if worker.is_alive():
        raise TimeoutError(f"no whole answer in {TIMEOUT} seconds")
    if "error" in box:
        raise box["error"]
    return box["value"]


def read_capped(response, most):
    chunks, size = [], 0
    while True:
        chunk = response.read1(65536)
        if not chunk:
            return b"".join(chunks)
        size += len(chunk)
        if size > most:
            raise TooBig(f"the answer is over {most:,} bytes")
        chunks.append(chunk)


class Answer(bytes):
    # The bytes of an answer with its headers: GitHub says there the next page of a list (Link) and its rate limits.
    headers = {}


def header(headers, name):
    # A header of an answer or of an error, in any case: a dict of a test or the HTTPMessage of urllib.
    for key, value in (headers or {}).items():
        if key.lower() == name.lower():
            return value
    return None


def fetch(request, most, opener=OPENER):
    # The bytes of an answer: at most `most`, and TIMEOUT seconds in all, not per packet.
    def work():
        try:
            with opener.open(request, timeout=TIMEOUT) as response:
                found = Answer(read_capped(response, most))
                found.headers = response.headers
                return found
        except urllib.error.HTTPError as error:
            # The start of the error, read here, inside the deadline: api() quotes it.
            try:
                error.start = error.read(300)
            except Exception:
                error.start = b""
            raise
    return in_time(work)


def host_headers(accept=None):
    # The headers of a call of the API: the token, and on GitHub the media type and the version of its REST API.
    if GITHUB:
        return {"Authorization": "Bearer " + TOKEN, "Accept": accept or "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "zerla-bot"}
    return {"Authorization": "token " + TOKEN}


def forge_request(url, accept=None):
    # A read of the host of the registry, with the token.
    return urllib.request.Request(url, headers=host_headers(accept))


class HostError(RuntimeError):
    # An answer of the host with an error code: the text says it as before, code keeps it for who reads it.
    def __init__(self, text, code):
        super().__init__(text)
        self.code = code


def api(method, path, body=None, raw=None, content_type="application/json", with_headers=False):
    # path: from the root of the API, or a whole address (a page of a Link, the upload_url of GitHub). with_headers:
    # the value and the headers of the answer.
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    url = path if path.startswith(("https://", "http://")) else API + path
    request = urllib.request.Request(url, data=data, method=method)
    for key, value in host_headers().items():
        request.add_header(key, value)
    if data is not None:
        request.add_header("Content-Type", content_type)
    # A read is asked once more, after a pause, when the host is slow or fails inside (a timeout, a 5xx): under a
    # burst of runs a host answers late now and then, and a read changes nothing. A write is never sent twice, but
    # for a rate limit of GitHub, which refuses the call before it does anything.
    attempt, limited = 1, 0
    while True:
        try:
            text = fetch(request, API_MAX)
            value = json.loads(text) if text else None
            return (value, getattr(text, "headers", None) or {}) if with_headers else value
        except urllib.error.HTTPError as error:
            if error.code == 404 and method == "GET":
                return (None, {}) if with_headers else None
            # The start of the answer as text, never b'...': a refusal quotes it to the author.
            start = getattr(error, "start", b"") or b""
            text = start.decode("utf-8", "replace") if isinstance(start, bytes) else str(start)
            wait = rate_limit_wait(error, text)
            if wait is not None:
                if limited < RATE_TRIES and wait <= RATE_WAIT:
                    limited += 1
                    print(f"note: the host limits the calls of the bot, {method} {path} waits {wait:g} seconds")
                    time.sleep(wait)
                    continue
                raise HostError(f"{method} {path}: {error.code} the host limits the calls of the bot for "
                                f"{wait:g} more seconds, past the {RATE_WAIT} the bot waits: {text.strip()}",
                                error.code)
            if method == "GET" and error.code >= 500 and attempt == 1:
                attempt = 2
                time.sleep(READ_PAUSE)
                continue
            raise HostError(f"{method} {path}: {error.code} {text.strip()}", error.code)
        except (TimeoutError, urllib.error.URLError) as error:
            if not timed_out(error) or method != "GET" or attempt == 2:
                raise
            attempt = 2
            time.sleep(READ_PAUSE)


# The pause before a read of the host is asked again: a host under load gets a moment before the second try.
READ_PAUSE = 5
# A rate limit of GitHub (403 or 429): the call waits what the host says, at most RATE_WAIT seconds each time and
# RATE_TRIES times, then fails with the time it would still have to wait; the next round tries again.
RATE_WAIT = 300
RATE_TRIES = 3


def rate_limit_wait(error, text):
    # The seconds GitHub asks to wait before the call, or None when the error is not a rate limit. A 403 is a rate
    # limit only with its headers or its message: else it is a refusal of a permission.
    if not GITHUB or error.code not in (403, 429):
        return None
    headers = getattr(error, "headers", None) or {}
    after = header(headers, "retry-after")
    if after is not None and str(after).strip().isdigit():
        return max(1.0, float(after))
    reset = header(headers, "x-ratelimit-reset")
    if str(header(headers, "x-ratelimit-remaining")) == "0" and reset is not None and str(reset).strip().isdigit():
        return max(1.0, float(reset) - time.time() + 1)
    if error.code == 429 or "rate limit" in text.lower():
        return 60.0  # GitHub: with no header, wait at least a minute
    return None


def api_list(path):
    # Every item of a list of the host, page after page, read as they are used: a caller that finds what it looks
    # for stops there. Forgejo and Gitea: limit and page, until a page is short. GitHub: per_page, then the next page
    # its Link header names, until it names none.
    sep = "&" if "?" in path else "?"
    if not GITHUB:
        page = 1
        while True:
            batch = api("GET", f"{path}{sep}limit=50&page={page}") or []
            yield from batch
            if len(batch) < 50:
                return
            page += 1
    url = f"{path}{sep}per_page=100"
    while url:
        batch, headers = api("GET", url, with_headers=True)
        yield from batch or []
        url = next_page(headers)


def next_page(headers):
    # The next page a Link header names, only on the API itself: the token goes nowhere else.
    found = re.search(r'<([^>]+)>\s*;\s*rel="next"', header(headers, "link") or "")
    if found and not found[1].startswith(API + "/"):
        raise RuntimeError(f"the next page of a list is not on {API}: {cut(found[1], 100)}")
    return found[1] if found else None


def timed_out(error):
    # The host did not answer in time: the deadline of in_time, or a socket that timed out inside urllib.
    return isinstance(error, TimeoutError) or (isinstance(error, urllib.error.URLError)
                                               and isinstance(error.reason, TimeoutError))


def git(*args, cwd=ROOT, binary=False):
    out = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, timeout=GIT_TIMEOUT)
    return out.stdout if binary else out.stdout.decode().strip()


def git_auth():
    # git takes the token from its environment, never from a command line nor an address: any process of the runner
    # may read a command line (ps), and an address with the token ends in .git/config and in the errors of git. One
    # http.<host>/.extraHeader in GIT_CONFIG_COUNT/KEY/VALUE, after the ones already there (the workflow sets the same,
    # for its clone): the token goes only to the host of the registry, a repository anywhere else is read without it.
    # Every git of this run inherits it. No prompt: a refusal of the host fails the step at once.
    key = f"http.{FORGE}/.extraHeader"
    value = "Authorization: Basic " + base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
    count = int(os.environ.get("GIT_CONFIG_COUNT") or 0)
    at = next((i for i in range(count) if os.environ.get(f"GIT_CONFIG_KEY_{i}") == key), count)
    os.environ[f"GIT_CONFIG_KEY_{at}"] = key
    os.environ[f"GIT_CONFIG_VALUE_{at}"] = value
    os.environ["GIT_CONFIG_COUNT"] = str(max(count, at + 1))
    os.environ["GIT_TERMINAL_PROMPT"] = "0"


git_auth()


def package_dir(name):
    return os.path.join(ROOT, "packages", *name.split("/"))


def read_toml(path):
    if not os.path.exists(path):
        return {}
    with open(path, "rb") as f:
        return tomllib.load(f)


def toml_value(value):
    # Only the types the bot writes: anything else stops here, before a byte is written, never as a versions.toml
    # that TOML cannot read (a float would be NaN or 1e400, a table JSON, a date a crash half way).
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        if not -2 ** 63 <= value < 2 ** 63:
            raise ValueError(f"{value} is past the integers of TOML")
        return str(value)
    if isinstance(value, str):
        # A JSON string is a TOML string, but for DEL, which TOML wants escaped.
        return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")
    if isinstance(value, list):
        return "[" + ", ".join(toml_value(v) for v in value) + "]"
    if isinstance(value, dict) and all(isinstance(k, str) for k in value):
        return "{ " + ", ".join(f"{toml_value(k)} = {toml_value(v)}" for k, v in value.items()) + " }" if value else "{}"
    raise TypeError(f"a {type(value).__name__} is not written to TOML")


def write_file(path, text):
    # The text is whole before the file is touched, and goes to a file next to it that takes its place: a run that
    # stops never leaves half a file for the next commit.
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=folder, prefix=".zerla-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(temp, path)
    except BaseException:
        if os.path.exists(temp):
            os.unlink(temp)
        raise


def write_package(name, package):
    write_file(os.path.join(package_dir(name), "package.toml"),
               "".join(f"{key} = {toml_value(value)}\n" for key, value in package.items()))


def write_versions(name, versions, refused=None, failed=None):
    # [versions] the published ones; [refused] and [failed] the tags that did not pass, with the commit they were
    # read at: the round skips them until the tag moves.
    lines = []
    for table, entries, key in (("versions", versions, version_key), ("refused", refused or {}, None),
                                ("failed", failed or {}, None)):
        for entry in sorted(entries, key=key):
            lines.append(f"[{table}.{toml_value(entry)}]\n")
            lines += [f"{field} = {toml_value(value)}\n" for field, value in entries[entry].items()]
            lines.append("\n")
    write_file(os.path.join(package_dir(name), "versions.toml"), "".join(lines))


def version_key(text):
    # The order of SemVer 2.0: a pre-release before its release, its parts compared one by one, a number as a
    # number and before a word, the shorter list first when one is the start of the other.
    # Identifiers compare in ASCII order, so RC1 comes before rc1. A version published before the strict rule
    # (01.0.0) sorts below every valid one, by its text: it is never the latest.
    # A number compares by its length, then by its text: without leading zeros that is its value, and it never
    # goes through int(), which refuses a text of more than 4300 digits.
    m = SEMVER.fullmatch(text)
    if not m:
        return (0, (0, ""), (0, ""), (0, ""), False, (), text)
    parts = tuple((0, number_key(p), "") if p.isdigit() else (1, (0, ""), p) for p in m[4].split(".")) if m[4] else ()
    return (1, number_key(m[1]), number_key(m[2]), number_key(m[3]), m[4] is None, parts, "")


def number_key(digits):
    return (len(digits), digits)


def prerelease(version):
    m = SEMVER.fullmatch(version)
    return bool(m and m[4])


def semver_problem(version):
    # Why the text after the v of a tag is not a version, or None.
    m = SEMVER.fullmatch(version)
    if m:
        numbers = [m[1], m[2], m[3]] + [p for p in (m[4] or "").split(".") if p.isdigit()]
        if any(len(n) > NUMBER_DIGITS for n in numbers):
            return f"{version} has a number of more than {NUMBER_DIGITS} digits: tag a version with shorter numbers"
        return None
    head, plus, build = version.partition("+")
    if plus and SEMVER.fullmatch(head) and BUILD.fullmatch(build):
        return (f"{version} has build metadata: a version is its tag, and build metadata does not order versions. "
                f"Tag v{head} without it")
    return (f"{version} is not a SemVer 2.0 version: MAJOR.MINOR.PATCH, numbers without leading zeros, then an "
            f"optional -pre.release of 0-9, A-Z, a-z and -, no part empty")


def size_text(size, most):
    # Bytes, not a rounded MB: 10 MB and 8 KB never reads as the limit.
    return f"{size:,} bytes, the most is {most:,} bytes ({most / 1048576:g} MB)"


def official_name(name):
    return bool(OFFICIAL) and name.startswith(OFFICIAL) and bool(NAME.fullmatch("x.dev/" + name[len(OFFICIAL):]))


# A name under the host of the registry starts with an account, written as the host writes it: the owner is host
# and account together, as unique as their address (github.com/mario-rossi, gitlab.com/mario.rossi). After the owner,
# a-z, 0-9 and _ as for every name.
HOST = (urllib.parse.urlparse(FORGE).hostname or "").lower()  # without the port: a name is a domain, never host:port
ACCOUNT_NAME = re.compile(r"[a-z0-9][a-z0-9.-]*(/[a-z0-9_]+)+")


def valid_name(name):
    # fullmatch, not match with $: a $ also takes a name that ends with a newline.
    if name.startswith(HOST + "/"):
        return bool(ACCOUNT_NAME.fullmatch(name[len(HOST) + 1:]))
    return (bool(NAME.fullmatch(name)) or official_name(name)) and not name.startswith("local/")


def registered():
    names = []
    for here, _, files in os.walk(os.path.join(ROOT, "packages")):
        if "package.toml" in files:
            names.append(read_toml(os.path.join(here, "package.toml"))["name"])
    return sorted(names)


# The archive: the files git keeps in the folder at the commit, without _test_, in a zip that is the same bytes for
# the same commit; the hash of the content as content_hash of packages/toolchain/deps/archives.maola computes it.
# What a package gives to a project that uses it: the types of its three folders (pacchetti.md, "Una forma per tre
# ruoli"). The compiler finds them by the sign; this stand-in reads the declarations of the zip, until
# `maola registry check` reports them.
PROVIDES = {"_tool_": ("tools", r"Tool<"), "_source_generator_": ("source_generators", r"Generator<"),
            "_analyzer_": ("analyzers", r"Analyzer\b")}


def about(manifest, files):
    package = manifest.get("package", {})
    found = {key: [] for key, _ in PROVIDES.values()}
    for path, data in sorted(files.items()):
        folder = path.split("/")[0]
        if folder in PROVIDES and path.endswith(".maola"):
            key, trait = PROVIDES[folder]
            for name in re.findall(r"pub struct (\w+)\s*:[^{]*?" + trait, data.decode("utf-8", "replace")):
                if name not in found[key]:
                    found[key].append(name)
    # A package that names itself in [dev-tools] and not in [tools] keeps _tool_/ for who develops it; the commands
    # of [tools] that name the package itself are the ones it suggests, else the type in kebab-case.
    me = package.get("name", "")
    own = {k: v.get("type", "") for k, v in manifest.get("tools", {}).items() if isinstance(v, dict) and v.get("package") == me}
    dev = any(isinstance(v, dict) and v.get("package") == me for v in manifest.get("dev-tools", {}).values())
    if dev and not own:
        found["tools"] = []
    command = {t: k for k, t in own.items()}
    found["tools"] = [f"{command.get(t) or re.sub(r'(?<!^)(?=[A-Z])', '-', t).lower()} {t}" for t in found["tools"]]
    company = package.get("company", {})
    return {
        "homepage": package.get("homepage", ""), "documentation": package.get("documentation", ""),
        "issues": package.get("issues", ""),
        "company": [company.get("name", ""), company.get("url", "")] if company else [],
        # The names of the authors, never their email: the page is public.
        "authors": [a.get("name", "") if isinstance(a, dict) else str(a) for a in package.get("authors", [])],
        "dev_dependencies": [f"{n} {v if isinstance(v, str) else v.get('version', '')}"
                             for n, v in sorted(manifest.get("dev-dependencies", {}).items())],
        **found,
    }


# The names Windows keeps for its devices, with any extension (con.txt too), and the characters it refuses in a name.
RESERVED = {"con", "prn", "aux", "nul", *(f"{d}{n}" for d in ("com", "lpt") for n in "123456789\u00b9\u00b2\u00b3")}
NOT_ON_WINDOWS = set('<>:"|?*\\')
# The longest path in a zip: a project unpacks it under its own folders, and Windows stops at 260 characters.
MAX_PATH = 200


def bad_path(path):
    # Why a path of the tree cannot go in a zip, or None. Git on Linux takes names that an extractor reads as a way
    # out of the folder, or that Windows cannot write: a backslash is a separator, ".." climbs, ":" names a drive or
    # a stream, "con" is a device, a name that ends with a dot or a space loses it.
    bad = next((c for c in path if ord(c) < 32 or c == "\x7f"), None)
    if bad:
        # Quoted as the other paths, each control character shown as U+FFFD: an answer never carries one.
        shown = "".join("\ufffd" if ord(c) < 32 or c == "\x7f" else c for c in path)
        return f"`{shown}` has a control character, U+{ord(bad):04X}"
    if not path or path.startswith("/"):
        return f"`{path}` is not a portable path"
    if len(path) > MAX_PATH:
        return f"`{cut(path, 60)}` is longer than {MAX_PATH} characters"
    if any(c in NOT_ON_WINDOWS for c in path):
        return f"`{path}` has a character Windows refuses in a name: < > : \" | ? * \\"
    for part in path.split("/"):
        if part in ("", ".", ".."):
            return f"`{path}` has an empty, `.` or `..` part"
        if part.endswith((".", " ")):
            return f"`{path}` has a name that ends with a dot or a space"
        if part.split(".")[0].rstrip(" ").lower() in RESERVED:
            return f"`{path}` has a name Windows keeps for a device: `{part}`"
    return None


def path_key(path):
    # Two paths that are the same file on Windows or macOS have the same key: case, Unicode normal form, and the
    # dots and spaces Windows drops at the end of a name.
    return "/".join(unicodedata.normalize("NFC", s).casefold().rstrip(". ") for s in path.split("/"))


def content_hash(files):
    # The hash of the content as content_hash of packages/toolchain/deps/archives.maola computes it.
    lines = "".join(f"{hashlib.sha256(files[p]).hexdigest()}  {p}\n" for p in sorted(files, key=lambda p: p.encode()))
    return "sha256-" + hashlib.sha256(lines.encode()).hexdigest()


def tree(checkout, commit, directory):
    # The files of the folder at the commit, with their size: (blob id, path in the zip, size), and the problems.
    # A submodule or a link has no content to put in a zip, and two names that differ only in case are one file on
    # Windows and macOS: they are refused, before any byte is read. Every problem is listed, not the first only, each
    # with its path from the folder of the package.
    prefix = (directory.strip("/") + "/").encode() if directory else b""
    out = git("ls-tree", "-r", "-l", "-z", commit, "--", prefix.decode() or ".", cwd=checkout, binary=True)
    found, seen, problems, count = [], {}, [], 0
    records = [(meta, raw[len(prefix):]) for meta, _, raw in (r.partition(b"\t") for r in out.split(b"\0") if r)]
    # A folder with its own manifest (maola.toml, or the file of [manifest]), at any depth, is another package, as in
    # Cargo: it is left out with everything inside it, and its tags publish it.
    mark = b"/" + MF().encode()
    nested = {raw[:-len(mark)] for _, raw in records if raw.endswith(mark)}
    for meta, raw in records:
        parts = raw.split(b"/")
        if b"_test_" in parts or any(b"/".join(parts[:i]) in nested for i in range(1, len(parts))):
            continue
        count += 1
        if count > MAX_ENTRIES:
            raise Refused(f"the package has more than {MAX_ENTRIES:,} files")
        try:
            inner = raw.decode("utf-8")
        except UnicodeDecodeError:
            problems.append(f"`{raw.decode('utf-8', 'replace')}` is not a UTF-8 path")
            continue
        mode, kind, blob, size = meta.decode().split()
        if kind != "blob" or mode == "120000":
            problems.append(f"`{inner}` is a submodule or a link: a package holds only files")
            continue
        reason = bad_path(inner)
        if reason:
            problems.append(reason)
            continue
        same = same_file(inner, seen)
        if same:
            problems.append(f"`{inner}` and `{same}` are the same file on Windows and macOS")
            continue
        found.append((blob, inner, int(size)))
    return found, problems


# The most problems of the files of a version an answer lists one by one; the others are counted.
MAX_LISTED = 10


def listing(problems):
    shown = problems[:MAX_LISTED]
    more = len(problems) - len(shown)
    return "; ".join(shown) + (f"; and {more} more" if more else "")


def same_file(path, seen):
    # The path already in the zip that is the same file as this one, or None: two files with one key, or a file with
    # the key of a folder of another (a and A/b). seen maps the keys of files and folders to their paths.
    parts = path_key(path).split("/")
    folders = ["/".join(parts[:i]) for i in range(1, len(parts))]
    key = "/".join(parts)
    other = seen.get(key) or next((seen[f] for f in folders if f in seen and seen[f][1] == "file"), None)
    if other:
        return other[0]
    seen[key] = (path, "file")
    for i, folder in enumerate(folders):
        seen.setdefault(folder, ("/".join(path.split("/")[:i + 1]), "folder"))
    return None


def blobs(checkout, ids):
    # The bytes of the blobs, from one git process: a git show per file would start one process per file.
    out = subprocess.run(["git", "cat-file", "--batch"], input="".join(i + "\n" for i in ids).encode(), cwd=checkout,
                         check=True, capture_output=True, timeout=GIT_TIMEOUT).stdout
    found, at = [], 0
    for _ in ids:
        end = out.index(b"\n", at)
        size = int(out[at:end].split()[2])
        found.append(out[end + 1:end + 1 + size])
        at = end + 1 + size + 1  # the content ends with a newline of its own
    return found


def pack(checkout, commit, directory, top):
    entries, problems = tree(checkout, commit, directory)
    unpacked = sum(size for _, _, size in entries)
    if unpacked > MAX_ARCHIVE * UNPACKED_RATIO:
        problems.append(f"the files weigh {size_text(unpacked, MAX_ARCHIVE * UNPACKED_RATIO)} unpacked")
    if problems:
        raise Refused(listing(problems))
    files = dict(zip((inner for _, inner, _ in entries), blobs(checkout, [blob for blob, _, _ in entries])))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(files, key=lambda p: p.encode()):
            info = zipfile.ZipInfo(f"{top}/{path}", date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, files[path])
    return buffer.getvalue(), content_hash(files), files


def versions_of(name):
    return read_toml(os.path.join(package_dir(name), "versions.toml")).get("versions", {})


def check_dependency(version, dep, req):
    # A dependency is a version of this registry (the minimum of MVS): a client that finds none cannot build the
    # package. A stable version does not depend on a pre-release, which can change under it.
    if not isinstance(req, str) or not SEMVER.fullmatch(req):
        raise Refused(f"{dep} has no version: write the minimum it needs, `\"{dep}\" = \"1.2.0\"`")
    # Tagged together with the dependency and read before it: the refusal waits for it, and the round reads the
    # tag again once it is published (waits()).
    if not valid_name(dep) or dep not in registered():
        raise Refused(f"{dep} is not a package of this registry", waits_for=f"{dep} {req}" if valid_name(dep) else "")
    if req not in versions_of(dep):
        raise Refused(f"{dep} {req} is not published in this registry", waits_for=f"{dep} {req}")
    if prerelease(req) and not prerelease(version):
        raise Refused(f"{version} is stable and depends on the pre-release {dep} {req}")


def expect(where, value, kind, what):
    # bool is an int in Python: a table of strings never takes true for a string, nor 1 for true.
    if not isinstance(value, kind) or (kind is not bool and isinstance(value, bool)):
        raise Refused(f"`{src(where)}` in {MF()} is not {what}")


def strings(where, value):
    expect(where, value, list, "a list of strings")
    for item in value:
        expect(where, item, str, "a list of strings")


class Problems(list):
    # Every refusal of a manifest, not the first only: one answer lists them all, so a fix is not followed by
    # another refusal of the same tag. check(fn, ...) runs one check and keeps its refusal; it says whether it passed.
    def check(self, fn, *args):
        try:
            fn(*args)
            return True
        except Refused as reason:
            self.append(reason)
            return False

    def refusal(self):
        # One refusal with every reason. It waits for a dependency only when every reason does: the dependency
        # alone published, the tag passes.
        if not self:
            return None
        waits = [p.waits_for for p in self]
        return Refused("; ".join(str(p) for p in self), waits_for=waits[0] if all(waits) else "")


def table_of_tables(problems, manifest, section, keys):
    # A section of named tables ([tools], [c-dependencies]): each one a table, the keys the bot copies strings. The
    # entries that are tables, for the checks after this one.
    found = manifest.get(section, {})
    if not problems.check(expect, section, found, dict, "a table"):
        return {}
    good = {}
    for entry, value in found.items():
        if problems.check(expect, f"{section}.{entry}", value, dict, "a table"):
            if all([problems.check(expect, f"{section}.{entry}.{key}", value[key], str, "a string")
                    for key in keys if key in value]):
                good[entry] = value
    return good


PACKAGE_STRINGS = ("name", "version", "maola_version", "description", "license", "homepage", "documentation", "issues",
                   "repository")
# A command of [tools]: it goes to the page and to the maola.toml of who copies it, so only the letters of a command.
COMMAND = re.compile(r"[a-z0-9-]+")
# The most characters of a value the page shows: a longer one is refused with its field, never cut in silence.
LONGEST = {"description": 300, "license": 100, "maola_version": 50, "homepage": 300, "documentation": 300,
           "issues": 300, "repository": 300}
MAX_KEYWORDS, KEYWORD_LONGEST = 10, 32
MAX_AUTHORS, AUTHOR_LONGEST = 20, 200
# The name of a C library: the folder c/<name>/ of the package, no space (the index joins name, version and license
# with spaces).
C_NAME = re.compile(r"[A-Za-z0-9_.+-]+")
LOCAL_NAME = re.compile(r"local(/[a-z0-9_]+)+")
# `license` is an SPDX expression (SPDX 2.3, annex D): ids joined by AND and OR, in parentheses, an id with + or
# WITH an exception, or LicenseRef-<name> for a license that has no id. The ids are the ones of this list, a small
# copy of the SPDX License List (spdx.org/licenses) with the licenses packages use; an id not here is refused, and
# LicenseRef-<name> names any other. Ids and exceptions compare without case, the operators are upper case.
SPDX_IDS = {i.lower(): i for i in """
0BSD AAL AFL-3.0 AGPL-3.0 AGPL-3.0-only AGPL-3.0-or-later Apache-1.1 Apache-2.0 APSL-2.0 Artistic-1.0 Artistic-2.0
Beerware BlueOak-1.0.0 BSD-1-Clause BSD-2-Clause BSD-2-Clause-Patent BSD-3-Clause BSD-3-Clause-Clear BSD-4-Clause
BSL-1.0 bzip2-1.0.6 CC-BY-3.0 CC-BY-4.0 CC-BY-SA-3.0 CC-BY-SA-4.0 CC-BY-NC-4.0 CC-BY-NC-SA-4.0 CC-BY-ND-4.0 CC0-1.0
CDDL-1.0 CDDL-1.1 CECILL-2.1 CECILL-B CECILL-C curl ECL-2.0 EFL-2.0 EPL-1.0 EPL-2.0 EUPL-1.1 EUPL-1.2 FSFAP FTL
GFDL-1.3-only GFDL-1.3-or-later GPL-2.0 GPL-2.0-only GPL-2.0-or-later GPL-3.0 GPL-3.0-only GPL-3.0-or-later HPND ICU
IJG Imlib2 ISC JSON LGPL-2.0-only LGPL-2.0-or-later LGPL-2.1 LGPL-2.1-only LGPL-2.1-or-later LGPL-3.0 LGPL-3.0-only
LGPL-3.0-or-later libpng-2.0 Libpng LPPL-1.3c MirOS MIT MIT-0 MIT-CMU MPL-1.1 MPL-2.0 MPL-2.0-no-copyleft-exception
MS-PL MS-RL MulanPSL-2.0 NCSA NTP ODbL-1.0 OFL-1.1 OLDAP-2.8 OpenSSL OSL-3.0 PHP-3.01 PostgreSQL PSF-2.0 Python-2.0
Ruby SGI-B-2.0 SMLNJ Sleepycat UCL-1.0 Unicode-3.0 Unicode-DFS-2016 Unlicense UPL-1.0 Vim W3C WTFPL X11 Xnet Zlib
zlib-acknowledgement ZPL-2.1
""".split()}
SPDX_EXCEPTIONS = {i.lower(): i for i in """
Autoconf-exception-3.0 Bison-exception-2.2 Classpath-exception-2.0 eCos-exception-2.0 Font-exception-2.0
GCC-exception-2.0 GCC-exception-3.1 LLVM-exception Linux-syscall-note OpenJDK-assembly-exception-1.0
Qt-LGPL-exception-1.1 Swift-exception Universal-FOSS-exception-1.0 WxWindows-exception-3.1
""".split()}
LICENSE_REF = re.compile(r"LicenseRef-[A-Za-z0-9.-]+")


def spdx_problem(text):
    # Why the text is not an SPDX expression, or None.
    tokens = re.findall(r"\(|\)|[^\s()]+", text)
    at = [0]

    def peek():
        return tokens[at[0]] if at[0] < len(tokens) else None

    def take():
        at[0] += 1
        return tokens[at[0] - 1]

    def simple():
        token = peek()
        if token is None:
            raise ValueError("it ends where a license is expected")
        if token == "(":
            take()
            expression()
            if peek() != ")":
                raise ValueError("a `(` is not closed")
            take()
            return
        if token in (")", "AND", "OR", "WITH"):
            raise ValueError(f"`{token}` where a license is expected")
        take()
        if LICENSE_REF.fullmatch(token):
            return
        if token.removesuffix("+").lower() not in SPDX_IDS:
            raise ValueError(f"`{token}` is not an SPDX license id this registry knows: an id of the SPDX License List, "
                             f"or LicenseRef-<name> for another license")
        if peek() == "WITH":
            take()
            exception = take() if peek() not in (None, "(", ")") else None
            if exception is None or exception.lower() not in SPDX_EXCEPTIONS:
                raise ValueError(f"`{exception or ''}` after WITH is not an SPDX exception this registry knows")

    def expression():
        simple()
        while peek() in ("AND", "OR"):
            take()
            simple()

    try:
        expression()
        if peek() is not None:
            raise ValueError(f"`{peek()}` where AND, OR or the end is expected (the operators are upper case)")
    except ValueError as why:
        return str(why)
    return None


def check_license(license):
    if isinstance(license, str) and license:
        why = spdx_problem(license)
        if why:
            raise Refused(f"`{src('package.license')}` in {MF()} is not an SPDX expression (`MIT`, `MIT OR Apache-2.0`): {why}")


# The addresses of [package] the page links: https only. http only for the host of the registry when it is itself
# http (a registry for tests on a local machine): never an address that runs a script (javascript:) or reads a file.
URL_FIELDS = ("homepage", "documentation", "issues", "repository")


def check_url(where, value):
    if not isinstance(value, str) or not value:
        return
    # urlsplit raises on a bracket not closed (https://[): an address it cannot read is refused as the others.
    try:
        parts = urllib.parse.urlsplit(value)
        host = parts.hostname
        user = parts.username
    except ValueError:
        raise Refused(f"`{src(where)}` in {MF()} is not an https:// address") from None
    local = parts.scheme == "http" and FORGE.startswith("http://") and host == HOST
    if (re.search(r"[\s\x00-\x1f\x7f]", value) or not host or user is not None
            or (parts.scheme != "https" and not local)):
        raise Refused(f"`{src(where)}` in {MF()} is not an https:// address")
    # A host in another script, or with a dot of another width (U+FF0E), reads as another host on the page: the
    # host is ASCII, an international name written as punycode (xn--).
    if not host.isascii():
        try:
            hint = f": write `{host.encode('idna').decode('ascii')}`"
        except UnicodeError:
            hint = ": write it as punycode, `xn--...`"
        raise Refused(f"`{src(where)}` in {MF()} has a host that is not ASCII{hint}")
    # An IP address is no name of a site: IPv4 (127.0.0.1, and the short and hex forms a browser reads, 127.1,
    # 0x7f000001: a last label of digits, as no top level domain is) and IPv6 ([::1]).
    if host != HOST and (":" in host or re.fullmatch(r"[0-9]+|0x[0-9a-f]*", host.rsplit(".", 1)[-1])):
        raise Refused(f"`{src(where)}` in {MF()} is an IP address: write the name of the site")


def at_most(where, text, most):
    if isinstance(text, str) and len(text) > most:
        raise Refused(f"`{src(where)}` in {MF()} is over {most} characters")


def check_lengths(problems, package):
    # Only the values of the right type: a value of another type is refused already, with its field.
    for key, most in LONGEST.items():
        problems.check(at_most, f"package.{key}", package.get(key, ""), most)
    keywords = package.get("keywords", [])
    if isinstance(keywords, list):
        if len(keywords) > MAX_KEYWORDS:
            problems.append(Refused(f"`{src('package.keywords')}` in {MF()} has {len(keywords)} keywords, the most is "
                                    f"{MAX_KEYWORDS}"))
        if any(isinstance(k, str) and len(k) > KEYWORD_LONGEST for k in keywords):
            problems.check(at_most, "package.keywords", max((k for k in keywords if isinstance(k, str)), key=len),
                           KEYWORD_LONGEST)
    authors = package.get("authors", [])
    if isinstance(authors, list):
        if len(authors) > MAX_AUTHORS:
            problems.append(Refused(f"`{src('package.authors')}` in {MF()} has {len(authors)} authors, the most is "
                                    f"{MAX_AUTHORS}"))
        names = [a.get("name", "") if isinstance(a, dict) else a for a in authors]
        if any(isinstance(n, str) and len(n) > AUTHOR_LONGEST for n in names):
            problems.check(at_most, "package.authors", max((n for n in names if isinstance(n, str)), key=len),
                           AUTHOR_LONGEST)
    company = package.get("company", {})
    if isinstance(company, dict):
        problems.check(at_most, "package.company.name", company.get("name", ""), AUTHOR_LONGEST)
        problems.check(at_most, "package.company.url", company.get("url", ""), LONGEST["homepage"])


def check_names(problems, sections, c_libraries):
    # The keys of the dependencies go to the index as "<name> <version>": a name of a package (a dev-dependency may
    # be a local/ one), a C library of plain letters, and no version with a space.
    for section, entries in sections.items():
        for dep, value in entries.items():
            if not valid_name(dep) and not (section == "dev-dependencies" and LOCAL_NAME.fullmatch(dep)):
                problems.append(Refused(f"`{visible(dep)}` in [{src(section)}] is not a name of a package"))
            version = value if isinstance(value, str) else value.get("version", "")
            if re.search(r"\s", version):
                problems.append(Refused(f"the version of `{visible(dep)}` in [{src(section)}] has a space"))
    for lib, value in c_libraries.items():
        if not C_NAME.fullmatch(lib):
            problems.append(Refused(f"`{visible(lib)}` in [{src('c-dependencies')}] is not a name of a C library: A-Z, a-z, 0-9, _, ., + "
                                    f"and -"))
        if re.search(r"\s", value.get("version", "")):
            problems.append(Refused(f"the version of `{visible(lib)}` in [{src('c-dependencies')}] has a space"))


# The one field that may have more lines: a description, its newlines \n (a \r\n is read as \n). HIDDEN, JOINERS,
# hidden_character() and visible() are in tools/config.py, shared with the checks of zerla.toml.
MULTILINE = {"package.description"}


def check_characters(problems, manifest, package, sections, c_libraries):
    # Every string of the manifest the bot copies to versions.toml and the page, with its field.
    values = [(f"package.{key}", package.get(key)) for key in PACKAGE_STRINGS]
    keywords = package.get("keywords", [])
    values += [("package.keywords", k) for k in (keywords if isinstance(keywords, list) else [])]
    authors = package.get("authors", [])
    for author in authors if isinstance(authors, list) else []:
        if isinstance(author, dict):
            values += [(f"package.authors.{key}", value) for key, value in author.items()]
        else:
            values.append(("package.authors", author))
    company = package.get("company", {})
    if isinstance(company, dict):
        values += [(f"package.company.{key}", value) for key, value in company.items()]
    for section, entries in sections.items():
        for dep, value in entries.items():
            values += [(f"{section}.{dep}.{key}", v) for key, v in (value.items() if isinstance(value, dict) else
                                                                     [("version", value)])]
    for lib, value in c_libraries.items():
        values.append(("c-dependencies", lib))
        values += [(f"c-dependencies.{lib}.{key}", v) for key, v in value.items()]
    for section in ("tools", "dev-tools"):
        entries = manifest.get(section, {})
        for command, value in entries.items() if isinstance(entries, dict) else []:
            values += [(f"{section}.{command}.{key}", v) for key, v in (value.items() if isinstance(value, dict) else [])]
    for where, value in values:
        if not isinstance(value, str):
            continue
        if where in MULTILINE:
            mark = hidden_character(value.replace("\r\n", "\n"), {"\n"})
        else:
            mark = hidden_character(value)
        if mark:
            marks, count = mark
            what = "a control or invisible character" if count == 1 else "control or invisible characters"
            problems.append(Refused(f"`{visible(src(where))}` in {MF()} has {what}, {marks}: write it without"))


def check_manifest(manifest):
    # Every value the bot copies to versions.toml and the page has the shape it expects, or the version is refused
    # with the field: nothing is written from a value of another type. Every field is checked, and the refusal lists
    # them all. Returns the problems and the sections of dependencies whose entries have the right shape.
    problems = Problems()
    if "package" not in manifest:
        raise Refused(f"{MF()} has no [package] section")
    package = manifest["package"]
    expect("package", package, dict, "a table")
    for key in PACKAGE_STRINGS:
        if key in package:
            problems.check(expect, f"package.{key}", package[key], str, "a string")
    if "publish" in package:
        problems.check(expect, "package.publish", package["publish"], bool, "true or false")
    problems.check(strings, "package.keywords", package.get("keywords", []))
    if problems.check(expect, "package.authors", package.get("authors", []), list, "a list"):
        for author in package.get("authors", []):
            if problems.check(expect, "package.authors", author, (str, dict), "a list of names or tables"):
                if isinstance(author, dict) and "name" in author:
                    problems.check(expect, "package.authors.name", author["name"], str, "a string")
    if "company" in package and problems.check(expect, "package.company", package["company"], dict, "a table"):
        for key in ("name", "url"):
            if key in package["company"]:
                problems.check(expect, f"package.company.{key}", package["company"][key], str, "a string")
    sections = {}
    for section in ("dependencies", "dev-dependencies"):
        sections[section] = {}
        if not problems.check(expect, section, manifest.get(section, {}), dict, "a table"):
            continue
        for dep, value in manifest.get(section, {}).items():
            if not problems.check(expect, f"{section}.{dep}", value, (str, dict), "a version or a table"):
                continue
            if all([problems.check(expect, f"{section}.{dep}.{key}", value[key], str, "a string")
                    for key in (("version", "path", "url") if isinstance(value, dict) else ()) if key in value]):
                sections[section][dep] = value
    c_libraries = table_of_tables(problems, manifest, "c-dependencies", ("version", "license"))
    if problems.check(expect, "build", manifest.get("build", {}), dict, "a table"):
        problems.check(strings, "build.targets", manifest.get("build", {}).get("targets", []))
    table_of_tables(problems, manifest, "dev-tools", ("package",))
    for command in table_of_tables(problems, manifest, "tools", ("package", "type")):
        if not COMMAND.fullmatch(command):
            problems.append(Refused(f"the command `{command}` of [{src('tools')}] has other characters than a-z, 0-9 and -"))
    problems.check(check_license, package.get("license"))
    for key in URL_FIELDS:
        problems.check(check_url, f"package.{key}", package.get(key))
    if isinstance(package.get("company"), dict):
        problems.check(check_url, "package.company.url", package["company"].get("url"))
    check_lengths(problems, package)
    check_names(problems, sections, c_libraries)
    check_characters(problems, manifest, package, sections, c_libraries)
    return problems, sections


def check(name, version, manifest, data):
    problems, sections = check_manifest(manifest)
    package = manifest["package"]
    if "name" not in package:
        problems.append(Refused(manifest_in_use().missing("name")))
    elif package["name"] != name:
        problems.append(Refused(f"{MF()} names `{package['name']}`, the registry has `{name}`"))
    if package.get("version") != version:
        problems.append(Refused(f"the tag says {version}, {MF()} says {package.get('version', 'nothing')}"))
    if package.get("publish") is False:
        problems.append(Refused(f"{name} says publish = false"))
    if "patch" in manifest:
        problems.append(Refused("a package with [patch] is not published"))
    for dep, value in sections["dependencies"].items():
        if not valid_name(dep):
            continue  # not a name of a package: check_names said so
        # A path inside the same repository is for the local build: the registry reads only its version.
        if isinstance(value, dict) and ("url" in value or ("path" in value and "version" not in value)):
            problems.append(Refused(f"{dep} comes from a path without a version: a published package depends only on "
                                    f"the registry"))
            continue
        problems.check(check_dependency, version, dep, value if isinstance(value, str) else value.get("version", ""))
    if len(data) > MAX_ARCHIVE:
        problems.append(Refused(f"the archive of {name} is {size_text(len(data), MAX_ARCHIVE)}"))
    # maola check on the 9 targets would run here: the test has no maola in the job.
    refusal = problems.refusal()
    if refusal:
        raise refusal


# The repositories of the archives as the last list of the organization gave them: archive_problem reads them.
ARCHIVE_INFO = {}


def archives():
    # The repositories that hold zips: with store = "registry", the registry alone.
    if STORE == "registry":
        return [REGISTRY]
    found = []
    for r in api_list(owner_repos()):
        if re.fullmatch(ARCHIVE_PREFIX + r"\d{3}", r["name"]):
            found.append(r["name"])
            ARCHIVE_INFO[r["name"]] = r
    return sorted(found)


# The owner of the registry on GitHub: "Organization" or "User", read once.
OWNER = {}


def owner_is_org():
    # Forgejo and Gitea: the registry belongs to an organization, as before. GitHub: the type of the account, so a
    # registry of a user account lists and creates its archives as that user.
    if not GITHUB:
        return True
    if "type" not in OWNER:
        OWNER["type"] = (api("GET", f"/users/{urllib.parse.quote(ORG)}") or {}).get("type", "Organization")
    return OWNER["type"] == "Organization"


def owner_repos():
    # The list of the repositories of the owner: of the organization; of a user account, every one of its own when the
    # token is that user's (private ones too), else its public ones.
    if owner_is_org():
        return f"/orgs/{ORG}/repos"
    if bot_login().lower() == ORG.lower():
        return "/user/repos?affiliation=owner"
    return f"/users/{urllib.parse.quote(ORG)}/repos?type=owner"


def releases(archive):
    return list(api_list(f"/repos/{ORG}/{archive}/releases"))


def settings():
    # The limits from zerla.toml: max_packages (then a new package goes to a new archive), max_size_mb (then the
    # archive closes); the state from archives.toml: closed (by the bot for max_size_mb or by a maintainer).
    limits = CONFIG.get("archives", {})
    return {"max_packages": limits.get("max_packages", 10000), "max_size_mb": limits.get("max_size_mb", 51200),
            "closed": read_toml(os.path.join(ROOT, "archives.toml")).get("closed", [])}


def closed():
    return settings()["closed"]


def close_archive(archive):
    # Only for our own limit, max_size_mb: a refusal of the host is read by a maintainer, never guessed here.
    found = settings()
    if archive in found["closed"]:
        return
    with open(os.path.join(ROOT, "archives.toml"), "w", newline="\n") as f:
        f.write("# The archives that take nothing more: closed by the bot (max_size_mb of zerla.toml) or a maintainer.\n")
        f.write(f"closed = {toml_value(found['closed'] + [archive])}\n")
    git("add", "archives.toml")


# The archives the host has archived (read-only): found in this run, by the list or by a release refused.
ARCHIVED = set()


class Archived(Exception):
    # The archive chosen was archived on the host: it takes nothing more, as a full one.
    pass


def is_archived(archive, again=False):
    # The archive is archived on the host: it takes nothing more, and a release there is refused (Forgejo answers 500,
    # GitHub 403). From the list of the archives, else read; again: read now, after a refusal. A read that fails: not
    # known as archived.
    if archive in ARCHIVED:
        return True
    info = None if again else ARCHIVE_INFO.get(archive)
    if info is None:
        try:
            info = api("GET", f"/repos/{ORG}/{archive}") or {}
        except Exception:
            return False
    if info.get("archived"):
        ARCHIVED.add(archive)
    return archive in ARCHIVED


def size_of(archive):
    return sum(a["size"] for r in releases(archive) for a in r.get("assets") or [])


def full(archive, more, found=None):
    # The archive would pass max_size_mb with `more` bytes: it closes. found: its releases, when the caller read them.
    size = size_of(archive) if found is None else sum(a["size"] for r in found for a in r.get("assets") or [])
    if size + more > settings()["max_size_mb"] * 1024 * 1024:
        close_archive(archive)
        return True
    return False


# The next archive is made before it is needed: when the open one passes this share of max_packages or max_size_mb.
AHEAD = 0.8
# The files a repository made by hand for an archive may hold: what the host writes when it makes one with a README.
ARCHIVE_FILES = {"README.md", "LICENSE", ".gitignore"}
# The issue of the bot for the maintainers, found by this line of its body, and its label.
ARCHIVE_MARK = "<!-- zerla: archive needed -->"
ARCHIVE_LABEL = "archive needed"
# A request that waits for an archive: its label, and its one answer. The author learns nothing of archives.
WAITING_LABEL = "waiting"
WAITING = "waiting: this request will go on by itself, nothing to do"
REPOSITORY_WAITING = "waiting: this request goes on by itself once the repository can be read"
# The issue for the maintainers while zerla.toml is wrong (tell_config).
CONFIG_MARK = "<!-- zerla: config error -->"
CONFIG_LABEL = "config error"
LABEL_COLORS = {ARCHIVE_LABEL: "#d93f0b", WAITING_LABEL: "#fbca04", CONFIG_LABEL: "#b60205"}
# The next archive the host refused to create in this run, with why: asked once a run, not once a package.
REFUSED_CREATE = {}
# The account of the bot, read once: the issue for the maintainers is the one it opened.
BOT = {}
USER_NAME = configs.USER_NAME


class ApprovalWait(Exception):
    # [access] versions = "approval": a version of an owner not in `allow` waits for the maintainers. Nothing is
    # written for its tag, no try is counted; its request lists it, and an approval publishes it.
    pass


class ArchiveWait(Exception):
    # No archive takes a new package and the next one cannot be made by the bot: the issue for the maintainers says
    # which. A version that needs it waits, counts no try, and the round after the repository appears publishes it.
    pass


def zerla_release(release):
    # A release the bot writes: a name of a package with + for /, and only zips named by a version.
    return valid_name(release.get("tag_name", "").replace("+", "/")) and all(
        a.get("name", "").endswith(".zip") and SEMVER.fullmatch(a["name"][:-4]) for a in release.get("assets") or [])


def archive_problem(archive, found):
    # Why a repository with the name of an archive is not one the bot writes to, or None. One made by hand is used
    # when it is empty or holds only releases of Zerla; anything else under that name is never written to.
    if found:
        other = [r.get("tag_name", "") for r in found if not zerla_release(r)]
        return f"it holds releases that are not of Zerla: {', '.join(other[:5])}" if other else None
    info = ARCHIVE_INFO.get(archive) or api("GET", f"/repos/{ORG}/{archive}")
    if info is None:
        return "the bot cannot read it: give the team of the bot Write on it"
    # GitHub has no `empty`: the contents of an empty repository are a 404 ("This repository is empty").
    files = api("GET", f"/repos/{ORG}/{archive}/contents") if GITHUB else None
    if info.get("empty") or (GITHUB and files is None):
        return "it has no commit: create it with a README, so a release has a commit to point to"
    if info.get("default_branch") not in (None, "main"):
        return f"its default branch is {info.get('default_branch')}, an archive has main"
    if not GITHUB:
        files = api("GET", f"/repos/{ORG}/{archive}/contents") or []
    other = sorted(f.get("name", "") for f in files if f.get("name") not in ARCHIVE_FILES)
    return f"it holds files that are not of an archive: {', '.join(other[:5])}" if other else None


def archive_line():
    # The archives as the host has them, read from the newest: the open one (the newest that holds releases), the
    # spares after it (made ahead, by the bot or by hand, still empty), the names that cannot be used, with why.
    names = archives()
    spares, wrong = [], {}
    for archive in reversed(names):
        found = releases(archive)
        problem = archive_problem(archive, found)
        if problem:
            wrong[archive] = problem
        elif found:
            return {"names": names, "open": archive, "releases": found, "spares": spares, "wrong": wrong}
        else:
            spares.insert(0, archive)
    return {"names": names, "open": None, "releases": [], "spares": spares, "wrong": wrong}


def packages_in(found):
    # The packages an archive holds: its releases with a zip. An empty release, left by a failed upload, is none.
    return sum(1 for r in found if r.get("assets"))


def load_of(archive, found, limits):
    size = sum(a["size"] for r in found for a in r.get("assets") or [])
    return (f"`{archive}` holds {packages_in(found):,} of {limits['max_packages']:,} packages and {size / 1048576:,.1f} of "
            f"{limits['max_size_mb']:,} MB (`[archives]` of zerla.toml)", size)


def current_archive(more=0, first=True):
    # The archive a new package goes to: the open one, while it is not closed and takes max_packages and max_size_mb,
    # else the first spare after it, else a new one, its number after the highest (a gap left by hand is not filled).
    # Past AHEAD of the open one, the next is made before it is needed. When the host refuses to make it (401, 403,
    # no permission to create repositories), the issue for the maintainers says which, and a package that needs it
    # waits (ArchiveWait). first: the first archive is made only for a package, not by the round.
    if STORE == "registry":
        return REGISTRY  # one repository, never full nor closed: no next one, no issue for the maintainers
    line = archive_line()
    if not line["names"] and not first:
        return None
    limits = settings()
    candidates = ([(line["open"], line["releases"])] if line["open"] else []) + [(s, []) for s in line["spares"]]
    chosen = next((c for c in candidates if c[0] not in limits["closed"] and packages_in(c[1]) < limits["max_packages"]
                   and not is_archived(c[0]) and not full(c[0], more, c[1])), None)
    load = load_of(line["open"], line["releases"], limits) if line["open"] else ("", 0)
    need = None
    if chosen:
        later = line["spares"][line["spares"].index(chosen[0]) + 1:] if chosen[0] in line["spares"] else line["spares"]
        if (not later and chosen[0] == line["open"] and (packages_in(chosen[1]) >= AHEAD * limits["max_packages"]
                                                         or load[1] >= AHEAD * limits["max_size_mb"] * 1024 * 1024)):
            try:
                need = make_next(line, f"{load[0]}: past {AHEAD:.0%}, the next archive is made before it is needed. "
                                       f"Nothing waits for it yet.")
            except Exception as error:
                ERRORS.append(f"the next archive cannot be created: {failure(error)}")
    else:
        why = (f"{load[0]}" + (", and it is closed in archives.toml" if line["open"] in limits["closed"] else "")
               + (", and it is archived on the host" if line["open"] in ARCHIVED else "")
               if line["open"] else "There is no open archive")
        need = make_next(line, f"{why}: it takes no new package, and the versions of new packages wait for the next "
                               f"archive.")
        if need is None:
            chosen = (next_name(line), [])
    tell_maintainers(need, line["wrong"], close=not first)
    if chosen:
        return chosen[0]
    raise ArchiveWait(f"no archive takes a new package: {need['name']} is needed")


def next_name(line):
    return f"{ARCHIVE_PREFIX}{int(line['names'][-1][-3:]) + 1 if line['names'] else 1:03d}"


def make_next(line, why):
    # Creates the next archive: None when it exists now, else what the issue for the maintainers says. Any other error
    # of the host stays an error. A repository made meanwhile (another run, a maintainer) is taken when it is usable.
    name = next_name(line)
    if name not in REFUSED_CREATE:
        try:
            description = "The archives of Zerla: one release per package, one zip per version"
            if GITHUB:
                # GitHub takes the default branch from the settings of the owner, main unless changed; a user
                # account creates its repositories at /user/repos, with its own token.
                api("POST", f"/orgs/{ORG}/repos" if owner_is_org() else "/user/repos",
                    {"name": name, "auto_init": True, "description": description})
            else:
                api("POST", f"/orgs/{ORG}/repos", {"name": name, "auto_init": True, "default_branch": "main",
                                                   "description": description})
            return None
        except HostError as error:
            # 401 and 403: no permission to create repositories (GitHub: "Resource not accessible by integration"
            # for the token of a workflow). GitHub answers a name already taken with 422, Forgejo with 409.
            if error.code not in (401, 403):
                if made_meanwhile(name):
                    return None
                raise
            REFUSED_CREATE[name] = failure(error)
        except Exception:
            if made_meanwhile(name):
                return None
            raise
    return {"name": name, "why": why, "refused": REFUSED_CREATE[name]}


def made_meanwhile(name):
    try:
        return api("GET", f"/repos/{ORG}/{name}") is not None and archive_problem(name, releases(name)) is None
    except Exception:
        return False


def check_archives():
    # The round: the next archive made ahead, or asked of the maintainers, and their issue closed once it exists.
    # With store = "registry" there is no archive to make.
    if STORE == "registry":
        return
    try:
        current_archive(first=False)
    except ArchiveWait:
        pass
    except Exception as error:
        if timed_out(error):
            # The host did not answer in time, twice: a note, the round goes on, and the next round checks again.
            print(f"note: the archives are not checked now, the next round checks them: {failure(error)}")
            return
        ERRORS.append(f"the archives cannot be checked: {failure(error)}")


def maintainers():
    # [registry] maintainers of zerla.toml: the accounts the issues for the maintainers mention, so the host mails them.
    names = CONFIG["registry"].get("maintainers", [])
    problems = configs.maintainers_problems(names)
    config_errors(problems)
    if not isinstance(names, list):
        return []
    return [n for n in names if isinstance(n, str) and USER_NAME.fullmatch(n)]


# [use] commands of zerla.toml: the commands that add a package of this registry to a project, shown by the site on
# the page of each package and by the README of the registry. Without [use], the command of Maola. The checks of
# every table of zerla.toml are in tools/config.py.
USE_DEFAULT = configs.USE_DEFAULT
USE_MOST = configs.USE_MOST
USE_PLACEHOLDERS = configs.USE_PLACEHOLDERS
PLACEHOLDER = configs.PLACEHOLDER
use_problems = configs.use_problems


def use_commands():
    # The commands of [use], raw with their placeholders. A wrong [use] is an error of the round, said once, and the
    # site and the README show the default in its place.
    if "use" not in CONFIG:
        return [dict(c) for c in USE_DEFAULT]
    problems = use_problems(CONFIG["use"])
    for problem in problems:
        line = "zerla.toml: " + problem
        if line not in ERRORS:
            ERRORS.append(line)
    if problems:
        return [dict(c) for c in USE_DEFAULT]
    return [{"label": c["label"], "run": c["run"]} for c in CONFIG["use"]["commands"]]


def manifest_summary():
    # The manifest of the registry for config.json: its file, its format and the fields the bot reads, so the site
    # shows only what a package can have.
    found = manifest_config() or manifests.Manifest()
    return {"file": found.file, "format": found.format, "fields": sorted(found.fields)}


def config_errors(problems):
    # Problems of zerla.toml: errors of the round, each said once.
    for problem in problems:
        line = "zerla.toml: " + problem
        if line not in ERRORS:
            ERRORS.append(line)


def manifest_config():
    # [manifest] of zerla.toml, or None when it is wrong: its problems are errors of the round, and no version is
    # published until it is fixed (publish() waits): the bot never guesses the file of a package.
    config_errors(MANIFEST_PROBLEMS)
    return MANIFEST


def manifest_in_use():
    # The manifest the checks and the answers name: [manifest], or maola.toml when it is wrong.
    return MANIFEST or manifests.Manifest()


def MF():
    # The file that makes a folder a package, as the answers name it.
    return manifest_in_use().file


def src(where):
    # A place of maola.toml (`package.license`) as the place of the manifest of the registry (`license`).
    return manifest_in_use().source(where)


# [registry] language of zerla.toml: the language of the packages, named by the README of the registry and the site.
LANGUAGE_DEFAULT = configs.LANGUAGE_DEFAULT
language_problems = configs.language_problems


def language():
    # The language of the packages: [registry] language, or Maola. A wrong one is an error of the round, and Maola
    # takes its place.
    if "language" not in CONFIG["registry"]:
        return dict(LANGUAGE_DEFAULT)
    problems = language_problems(CONFIG["registry"]["language"])
    config_errors(problems)
    if problems:
        return dict(LANGUAGE_DEFAULT)
    return {"name": CONFIG["registry"]["language"]["name"], "url": CONFIG["registry"]["language"]["url"]}


def fill_command(run, values):
    # A command with its placeholders filled, in one pass: a value that holds a placeholder stays as it is.
    return PLACEHOLDER.sub(lambda m: values.get(m[1], m[0]), run)


def bot_login():
    if "login" not in BOT:
        try:
            BOT["login"] = (api("GET", "/user") or {}).get("login", "")
        except HostError as error:
            # The token of a GitHub workflow (GITHUB_TOKEN) is no user: GET /user is a 403, and its comments are
            # written by github-actions[bot].
            if not GITHUB or error.code != 403:
                raise
            BOT["login"] = GITHUB_ACTIONS
    if not BOT["login"]:
        raise RuntimeError("the bot cannot read its own account (GET /user, scope read:user)")
    return BOT["login"]


GITHUB_ACTIONS = "github-actions[bot]"


def issues_path(state, labels="", creator=""):
    # The issues of the registry: Forgejo and Gitea filter out the pull requests with type=issues and name the author
    # created_by; GitHub lists the pull requests too (issue_list drops them) and names the author creator.
    query = f"state={state}" + ("" if GITHUB else "&type=issues")
    if labels:
        query += f"&labels={urllib.parse.quote(labels)}"
    if creator:
        query += f"&{'creator' if GITHUB else 'created_by'}={urllib.parse.quote(creator)}"
    return f"/repos/{ORG}/{REGISTRY}/issues?{query}"


def issue_list(state, labels="", creator=""):
    return (i for i in api_list(issues_path(state, labels, creator)) if "pull_request" not in i)


def bot_issue(mark):
    # The open issue the bot wrote for the maintainers with this mark, or None: its mark, and its author the bot.
    me = bot_login()
    for item in issue_list("open"):
        if mark in (item.get("body") or "") and (item.get("user") or {}).get("login") == me:
            return item
    return None


def archive_issue():
    return bot_issue(ARCHIVE_MARK)


def write_bot_issue(found, title, parts, label):
    # Opens the issue for the maintainers, or updates it when what it says changed: its body, and a comment that
    # mentions the maintainers again, so the host mails them. Never two issues of one mark.
    mentions = " ".join(f"@{n}" for n in maintainers())
    if mentions:
        parts = parts + [f"For {mentions}."]
    body = "\n\n".join(parts)
    if found is None:
        created = api("POST", f"/repos/{ORG}/{REGISTRY}/issues", {"title": title, "body": body})
        set_label(created["number"], label, True, [])
    elif found.get("body") != body or found.get("title") != title:
        api("PATCH", f"/repos/{ORG}/{REGISTRY}/issues/{found['number']}", {"title": title, "body": body})
        # Two runs that update the issue together say it once: the note goes through the dedup of comment().
        note = f"updated: {title}" + (f"\n\nFor {mentions}." if mentions else "")
        comment(found["number"], note, close=False, fence=False, last=True)


def tell_config(problems):
    # One issue for the maintainers while the round finds zerla.toml wrong, labelled `config error`: every problem,
    # with its key and its value. Updated when the problems change, closed by the round once the file is right. The
    # job still fails on the problems: this issue is how the maintainers hear of it.
    try:
        found = bot_issue(CONFIG_MARK)
        if not problems:
            if found:
                comment(found["number"], "zerla.toml is right again: closed by the bot", close=True)
            return
        parts = [CONFIG_MARK, "The round of the tags found these problems in `zerla.toml`; until they are fixed the "
                              "round fails, and what they touch waits. `python tools/registry.py check` lists them "
                              "too (docs/configuration.md). The round after the fix closes this issue.",
                 fenced("\n".join(problems))]
        write_bot_issue(found, "zerla.toml has errors", parts, CONFIG_LABEL)
    except Exception as error:
        ERRORS.append(f"the issue for the maintainers about zerla.toml is not written: {failure(error)}")


def check_config():
    # The round: every problem of zerla.toml is an error of the round, said once, and is in the issue for the
    # maintainers. FATAL holds the problems the bot cannot run with; it stops after this.
    problems = list(FATAL) if FATAL else configs.problems(CONFIG, ROOT)
    config_errors(problems)
    tell_config(problems)


def tell_maintainers(need, wrong, close):
    # One issue for the maintainers, opened when an archive is needed and the bot cannot make it, or a name of an
    # archive is taken by something else; updated, never opened twice; closed by the round once nothing is asked.
    if not need and not wrong and not close:
        return
    try:
        found = archive_issue()
        if not need and not wrong:
            if found:
                comment(found["number"], "the archives are in order now: closed by the bot", close=True)
            return
        title = f"needs {need['name']}" if need else "archives: names that cannot be used"
        parts = [ARCHIVE_MARK]
        if need:
            parts += [f"The bot needs the repository `{ORG}/{need['name']}`, and the host refused to create it:",
                      fenced(need["refused"]), need["why"],
                      f"Create it by hand: in `{ORG}`, a repository named `{need['name']}`, initialized with a README, "
                      f"default branch `main`, that the team of the bot writes to (docs/setup.md, \"The archives by "
                      f"hand\"). Or give the bot the permission to create repositories. The next round uses it and "
                      f"closes this issue."]
        if wrong:
            parts += ["These repositories have the name of an archive and are not one: the bot never writes to them. "
                      "Rename or delete them, or make them usable:",
                      "\n".join(f"- `{ORG}/{n}`: {why}" for n, why in sorted(wrong.items()))]
        write_bot_issue(found, title, parts, ARCHIVE_LABEL)
    except Exception as error:
        ERRORS.append(f"the issue for the maintainers is not written: {failure(error)}")


def find_label(name):
    return next((l["id"] for l in api_list(f"/repos/{ORG}/{REGISTRY}/labels") if l.get("name") == name), None)


def label_id(name):
    found = find_label(name)
    if found is not None:
        return found
    # GitHub writes a color without # and answers 422 already_exists to a label another run created meanwhile.
    color = LABEL_COLORS[name].lstrip("#") if GITHUB else LABEL_COLORS[name]
    try:
        return api("POST", f"/repos/{ORG}/{REGISTRY}/labels", {"name": name, "color": color})["id"]
    except HostError as error:
        found = find_label(name) if error.code in (409, 422) else None
        if found is None:
            raise
        return found


def set_label(number, name, on, labels=None):
    # Puts the label on the issue, or takes it off. labels: those the issue has, None to read them. Forgejo and Gitea
    # name a label by its id, GitHub by its name.
    if labels is None:
        labels = (api("GET", f"/repos/{ORG}/{REGISTRY}/issues/{number}") or {}).get("labels") or []
    there = next((l for l in labels if l.get("name") == name), None)
    if on and not there:
        found = label_id(name)
        api("POST", f"/repos/{ORG}/{REGISTRY}/issues/{number}/labels", {"labels": [name if GITHUB else found]})
    elif not on and there:
        which = urllib.parse.quote(name, safe="") if GITHUB else there["id"]
        api("DELETE", f"/repos/{ORG}/{REGISTRY}/issues/{number}/labels/{which}")


# [access] of zerla.toml: who registers a name and publishes a version without waiting for the maintainers. A
# request that waits is labelled `waiting`, answered once, and mentions [registry] maintainers once; it goes on when
# the label `approved` is put on it by an account with triage or write on the registry repository, read from the
# host. A maintainer refuses it by closing the issue.
APPROVED_LABEL = "approved"
LABEL_COLORS[APPROVED_LABEL] = "#0e8a16"
APPROVAL_WAITING = "waiting for the approval of the maintainers: this request goes on by itself once they approve it"
APPROVAL_LINE = re.compile(r"waits for approval: (\S+) (\S+) \(commit ([0-9a-f]{12})\)")
APPROVAL_ASK = "approve this request with the label `approved`, or refuse it by closing the issue"
# Who approves: triage or more on the registry repository (GitHub's role_name), or write (the permission of every host).
TRIAGE = ("triage", "write", "maintain", "admin", "owner")
# The versions an approval covers, by name: {version: the first 12 characters of its commit}.
APPROVED = {}


def access_config():
    # [access] with its defaults; a wrong one is an error of the round, and everything waits for the maintainers.
    found, problems = configs.access(CONFIG)
    config_errors(problems)
    return found


def name_owner(name):
    # The owner of a name, as `allow` of [access] writes it: the host and the account for a name under the host of the
    # registry (github.com/anna), else the domain (acme.example).
    if name.startswith(HOST + "/"):
        return "/".join(name.split("/")[:2])
    return name.split("/")[0]


def needs_approval(kind, name):
    # kind: "register" or "versions". An official name never waits: only the owner of the registry publishes it.
    if official_name(name):
        return False
    access = access_config()
    return access[kind] == "approval" and name_owner(name) not in access["allow"]


def approval_line(name, version, commit):
    return f"waits for approval: {name} {version} (commit {commit[:12]})"


def register_waits(name, package):
    # What a register that waits for approval lists: its tags, when versions wait too, so one approval covers both.
    if not needs_approval("versions", name):
        return []
    directory = package.get("directory", "")
    prefix = directory.strip("/") + "/v" if directory else "v"
    found = []
    for tag, commit in remote_tags(package).items():
        version = tag[len(prefix):]
        if (tag.startswith(prefix) and version[:1].isdigit() and "/" not in version
                and semver_problem(version) is None):
            found.append((version, commit))
    return [approval_line(name, v, c) for v, c in sorted(found, key=lambda e: version_key(e[0]))]


def wait_for_approval(number, lines):
    # The request waits: its new lines and the neutral answer, once; the maintainers mentioned, once per request (not
    # fenced, so the host mails them); the label waiting. Nothing counts a try.
    said = said_lines(number)
    new = [line for line in lines if line not in said]
    if APPROVAL_WAITING not in said:
        new.append(APPROVAL_WAITING)
    if new:
        comment(number, "\n".join(new), close=False)
    mentions = " ".join(f"@{n}" for n in maintainers())
    if mentions and not any(APPROVAL_ASK in line for line in said):
        comment(number, f"For {mentions}: {APPROVAL_ASK}.", close=False, fence=False)
    try:
        set_label(number, WAITING_LABEL, True)
    except Exception as error:
        print(f"warning: the label {WAITING_LABEL} is not on issue {number}: {failure(error)}", file=sys.stderr)


def may_approve(user):
    # True when the account has triage or write on the registry repository, False when it has less, None when the host
    # does not say (the label then counts at a later run). GitHub: role_name, or permission; Forgejo and Gitea:
    # permission, or, when the bot is not an admin of the registry (403), its owner or a team that writes to it.
    path = f"/repos/{ORG}/{REGISTRY}/collaborators/{urllib.parse.quote(user)}/permission"
    try:
        found = api("GET", path)
        if found is None:
            return False
        return found.get("role_name") in TRIAGE or found.get("permission") in TRIAGE
    except HostError as error:
        if GITHUB or error.code != 403:
            print(f"warning: the permission of {user} cannot be read: {failure(error)}", file=sys.stderr)
            return None
    except Exception as error:
        print(f"warning: the permission of {user} cannot be read: {failure(error)}", file=sys.stderr)
        return None
    if user.lower() == ORG.lower():
        return True
    try:
        teams = api("GET", f"/repos/{ORG}/{REGISTRY}/teams") or []
        return any(team_writes(team) and in_team(team, user) for team in teams)
    except Exception as error:
        print(f"warning: the teams of the registry cannot be read: {failure(error)}", file=sys.stderr)
        return None


def approval_of(number, labels=None):
    # When the request was approved, or None. The label `approved` is on the issue, and the account that put it there
    # last (the timeline: GitHub "labeled" and its actor, Forgejo and Gitea the type "label" and its user) may approve.
    # A label put by anyone else is ignored, and taken off when the bot may.
    if labels is None:
        labels = (api("GET", f"/repos/{ORG}/{REGISTRY}/issues/{number}") or {}).get("labels") or []
    if not any(l.get("name") == APPROVED_LABEL for l in labels):
        return None
    last = None
    try:
        for event in api_list(f"/repos/{ORG}/{REGISTRY}/issues/{number}/timeline"):
            if (event.get("label") or {}).get("name") != APPROVED_LABEL or not event.get("created_at"):
                continue
            if event.get("event") == "labeled" or (event.get("type") == "label" and event.get("body") == "1"):
                when = moment(event["created_at"])
                if last is None or when >= last[0]:
                    last = (when, ((event.get("actor") or event.get("user")) or {}).get("login", ""))
    except Exception as error:
        print(f"warning: the timeline of issue {number} cannot be read: {failure(error)}", file=sys.stderr)
        return None
    if last is None or not last[1]:
        return None
    allowed = may_approve(last[1])
    if allowed is None:
        return None
    if not allowed:
        print(f"issue {number}: the label {APPROVED_LABEL} of {last[1]} is ignored: no triage or write on the registry")
        try:
            set_label(number, APPROVED_LABEL, False, labels)
        except Exception as error:
            print(f"warning: the label {APPROVED_LABEL} stays on issue {number}: {failure(error)}", file=sys.stderr)
        return None
    return last[0]


def covered(number, approved):
    # The versions an approval covers: the ones the bot listed as waiting on the issue before the label, each at its
    # commit. A version listed later, or a tag that moved, waits for another approval.
    found = {}
    for c in comments(number, every=True):
        if c.get("created_at") and moment(c["created_at"]) > approved:
            continue
        for line in (c.get("body") or "").splitlines():
            if match := APPROVAL_LINE.fullmatch(line.strip()):
                found.setdefault(match[1], {})[match[2]] = match[3]
    return found


def run_approved():
    # The round: every open request that waits and carries the label `approved` runs again, as its own run would.
    try:
        items = [i for i in open_requests()
                 if {WAITING_LABEL, APPROVED_LABEL} <= {l.get("name") for l in i.get("labels") or []}]
    except Exception as error:
        print(f"warning: the approved requests cannot be read: {failure(error)}", file=sys.stderr)
        return
    for item in items:
        try:
            request(str(item["number"]))
        except Exception as error:
            ERRORS.append(f"issue {item['number']}: {failure(error)}")


def release_of(archive, name):
    return api("GET", f"/repos/{ORG}/{archive}/releases/tags/{urllib.parse.quote(name.replace('/', '+'), safe='')}")


def zip_hash(data):
    # The content hash of a zip of the archive: its files, without the top folder.
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return content_hash({i.filename.split("/", 1)[1]: z.read(i) for i in z.infolist() if not i.is_dir()})


def upload(name, version, package):
    # Returns the archive the package lives in now, the address of the zip and its bytes. A version never goes in
    # twice: the zip is looked for in every archive that holds a release of the package.
    data = package["_data"]
    asset_name = f"{version}.zip"
    tag = urllib.parse.quote(name.replace("/", "+"), safe="+")
    empty = []  # releases of the package with no zip: left by a run that failed between the release and its zip
    for archive in archives():
        release = release_of(archive, name)
        if release is not None and not release.get("assets"):
            empty.append((archive, release))
        asset = next((a for a in (release or {}).get("assets") or [] if a["name"] == asset_name), None)
        if asset:
            # A run that stopped after the upload and before its commit, or another run of the same version: the
            # same commit gives the same files, so the version is taken from the archive, with the bytes that are
            # there, and nothing is uploaded. The files are compared, not the bytes of the zip: another zlib on the
            # runner deflates the same files to other bytes. Other files under the same name are refused.
            kept = asset_bytes(archive, release, asset)
            if zip_hash(kept) == package["_hash"]:
                return archive, f"{FORGE}/{ORG}/{archive}/releases/download/{tag}/{asset_name}", kept
            raise Refused(f"{name} {version} is already in the archive with other files: an archive is never written twice")
    archive = package.get("archive")
    if STORE == "registry":
        archive = REGISTRY
    elif not archive or archive in closed() or is_archived(archive) or full(archive, len(data)):
        archive = current_archive(len(data))  # a new package, or its archive is closed or full: the last archive
    release = release_of(archive, name)
    if release and len(release.get("assets") or []) >= RELEASE_FILES:
        if STORE == "registry":
            # GitHub keeps at most 1000 assets in a release, and the registry has no next archive.
            raise RuntimeError(f"the release of {name} in {REGISTRY} holds {RELEASE_FILES} zips, the most a release "
                               f"takes: a maintainer moves the registry to store = \"archives\"")
        archive = current_archive(len(data))  # the release of the package is full: the same release in the last archive
        release = release_of(archive, name)
    # An empty release in the archive chosen is taken; one in any other archive goes, so a package has its releases
    # in one archive and an archive counts no package that has no zip in it.
    for other, found in empty:
        if other != archive:
            drop_release(other, found)
    if release is None:
        try:
            release = new_release(archive, name)
        except Archived:
            # Archived while this run went on: it takes nothing more, as a full archive. The next one, or the wait.
            archive = current_archive(len(data))
            release = release_of(archive, name) or new_release(archive, name)
    # A refused upload fails the job, and the host mails the maintainers: an error code does not say whether the
    # archive is full, so a maintainer reads it and closes the archive in archives.toml. The tag stays, and the next
    # round of the tags publishes the version in the new archive.
    try:
        if GITHUB:
            kept = github_upload(archive, release, asset_name, data, package["_hash"])
            return archive, f"{FORGE}/{ORG}/{archive}/releases/download/{tag}/{asset_name}", kept
        else:
            boundary = "zerla" + hashlib.sha256(data).hexdigest()[:16]
            body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"attachment\"; filename=\"{asset_name}\"\r\n"
                    f"Content-Type: application/zip\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
            mine = api("POST", f"/repos/{ORG}/{archive}/releases/{release['id']}/assets?name={asset_name}", raw=body,
                       content_type=f"multipart/form-data; boundary={boundary}") or {}
    except Exception:
        # The release this run made, with no zip in it (the upload timed out, the host refused it): it goes, so the
        # next try, maybe in another archive, leaves no empty release behind. One that holds a zip stays.
        if release.get("id") in CREATED_RELEASES:
            drop_release(archive, release)
        raise
    # The address of the release, not of the attachment: the one a mirror or another storage can keep the same.
    url = f"{FORGE}/{ORG}/{archive}/releases/download/{tag}/{asset_name}"
    return archive, url, one_asset(archive, release, asset_name, mine, package["_hash"], data)


# The pauses before the release of a package is read again, after its creation failed: within TIMEOUT in all.
RELEASE_PAUSES = (1, 2, 4, 8, 16)
# The ids of the releases this run made: only these are deleted when the upload of their zip fails.
CREATED_RELEASES = set()


def github_upload(archive, release, asset_name, data, files_hash):
    # The zip to the upload host of GitHub, the bytes as they are (no form), at the upload_url of the release. GitHub
    # keeps one asset per name: a second upload of the name is a 422 already_exists, so two runs of one version never
    # leave two assets. The run that gets it reads the asset of the other: the same files, it is taken; other files,
    # this run fails, and the next read compares the files. An asset the other run left half uploaded (state not
    # "uploaded") is deleted, and the next round uploads again. Returns the bytes kept.
    target = (release.get("upload_url") or
              f"{UPLOADS}/repos/{ORG}/{archive}/releases/{release['id']}/assets").split("{")[0]
    try:
        api("POST", f"{target}?name={urllib.parse.quote(asset_name)}", raw=data, content_type="application/zip")
        return data
    except HostError as error:
        if error.code != 422:
            raise
        refused = error
    other = next((a for a in release_assets(archive, release) if a.get("name") == asset_name), None)
    if other is None:
        raise refused
    if other.get("state", "uploaded") != "uploaded":
        api("DELETE", asset_path(archive, release, other["id"]))
        raise RuntimeError(f"{asset_name} was left half uploaded ({other.get('state')}): it is deleted, the next "
                           f"round uploads it again")
    kept = asset_bytes(archive, release, other)
    if zip_hash(kept) != files_hash:
        raise RuntimeError(f"{asset_name} was uploaded by another run with other files at the same time: the next "
                           f"read compares the files")
    return kept


def release_assets(archive, release):
    # The assets of a release: GitHub gives them by pages of at most 100 (a release holds up to 1000).
    path = f"/repos/{ORG}/{archive}/releases/{release['id']}/assets"
    return list(api_list(path)) if GITHUB else api("GET", path) or []


def asset_path(archive, release, asset_id):
    # Forgejo and Gitea name an asset under its release, GitHub under the releases of the repository.
    if GITHUB:
        return f"/repos/{ORG}/{archive}/releases/assets/{asset_id}"
    return f"/repos/{ORG}/{archive}/releases/{release['id']}/assets/{asset_id}"


def drop_release(archive, release):
    # Deletes a release of the package that holds no zip, read again right before: a zip uploaded meanwhile keeps it.
    # A failure is logged: the next upload of the package tries again.
    try:
        if api("GET", f"/repos/{ORG}/{archive}/releases/{release['id']}/assets"):
            return
        api("DELETE", f"/repos/{ORG}/{archive}/releases/{release['id']}")
        print(f"the empty release {release.get('tag_name', '')} of {archive} is deleted")
    except Exception as error:
        print(f"warning: the empty release {release.get('tag_name', '')} of {archive} stays: {failure(error)}",
              file=sys.stderr)


def new_release(archive, name):
    # Runs of the same new package create its release together: the host takes one and answers the others with an
    # error (Forgejo a 500, GitHub a 422 "already_exists"). On any error the release is read again by its tag, after
    # a pause that doubles, for TIMEOUT seconds at most: there now, it is the release of this run too; still missing,
    # the run fails with the error of the host. A tag names one release on every host (Forgejo and Gitea keep one
    # release per tag in a repository, GitHub refuses a second): two releases of one package never exist, so there is
    # nothing to clean up, unlike two assets of one name (one_asset).
    body = {"tag_name": name.replace("/", "+"), "target_commitish": "main", "name": name, "body": ""}
    if GITHUB:
        body["make_latest"] = "false"  # the release of a package is never "Latest" of the repository
    try:
        made = api("POST", f"/repos/{ORG}/{archive}/releases", body)
        if isinstance(made, dict) and made.get("id") is not None:
            CREATED_RELEASES.add(made["id"])
        return made
    except Exception as error:
        refused = error
    # An archived archive refuses every release (Forgejo with a 500, GitHub a 403): read once, no waiting.
    if STORE != "registry" and is_archived(archive, again=True):
        raise Archived(f"{archive} is archived on the host: it takes nothing more")
    deadline = time.monotonic() + TIMEOUT
    for pause in RELEASE_PAUSES:
        left = deadline - time.monotonic()
        if left <= 0:
            break
        time.sleep(min(pause, left))
        try:
            release = release_of(archive, name)
        except Exception:
            release = None  # the host is still busy: the next pause, while time is left
        if release is not None:
            return release
    raise RuntimeError(f"the release of {name} in {archive} cannot be created, nor read after: {failure(refused)}")


def asset_bytes(archive, release, asset):
    # The bytes of one attachment, by its own address (/attachments/<uuid>): the address of the release names a file,
    # and with two of one name the host serves either. GitHub: the asset by its id in the API, as application/
    # octet-stream, a private repository too; the redirect to its storage goes without the token (SameHost).
    accept = None
    if GITHUB and asset.get("id") is not None:
        url, accept = f"{API}/repos/{ORG}/{archive}/releases/assets/{asset['id']}", "application/octet-stream"
    else:
        url = f"{FORGE}/attachments/{asset['uuid']}" if asset.get("uuid") else asset.get("browser_download_url") or (
            f"{FORGE}/{ORG}/{archive}/releases/download/{urllib.parse.quote(release['tag_name'], safe='+')}/"
            f"{asset['name']}")
    try:
        return fetch(forge_request(url, accept), 2 * MAX_ARCHIVE)
    except (TimeoutError, urllib.error.URLError) as error:
        if not timed_out(error) or isinstance(error, urllib.error.HTTPError):
            raise
        time.sleep(READ_PAUSE)  # a read: asked once more after a pause, as api() does
        return fetch(forge_request(url, accept), 2 * MAX_ARCHIVE)


def one_asset(archive, release, asset_name, mine, files_hash, data):
    # Two runs of the same version, both past the look before the upload, upload the zip twice under one name. The
    # assets are listed again after the upload: when an older one has the same name, this run takes it and deletes
    # its own, so a release never keeps two assets with one name; with other files, the older stays and this run
    # fails, and the next read compares the files. The older one is the lower id: the run that uploaded it keeps it.
    if "id" not in mine:
        return data
    assets = release_assets(archive, release)
    older = sorted((a for a in assets if a["name"] == asset_name and a["id"] < mine["id"]), key=lambda a: a["id"])
    if not older:
        return data
    kept = asset_bytes(archive, release, older[0])
    api("DELETE", asset_path(archive, release, mine["id"]))
    if zip_hash(kept) != files_hash:
        raise RuntimeError(f"{asset_name} was uploaded by another run with other files at the same time: this upload is "
                           f"deleted, the next read compares the files")
    return kept


def repository_info(repository):
    # The repository as the host knows it, or None: the API follows a rename, so the address typed may not be its
    # address now. Every check runs on what this returns, never on the address typed.
    owner, repo = repository.rstrip("/").split("/")[-2:]
    return api("GET", f"/repos/{urllib.parse.quote(owner)}/{urllib.parse.quote(repo)}")


def same_repository(name, package):
    # Why the tags of the package are not read, or None. The repository is the one with the id kept at register:
    # renamed, its new address goes to package.toml; deleted and made again by someone else, it is another id. A
    # package registered before the id is kept gets it now.
    if "repository_id" not in package:
        found = repository_info(package["repository"])
        if found is None:
            return f"{package['repository']} does not exist: its tags wait for it"
        package["repository_id"] = found["id"]
        write_package(name, package)
        commit_main(f"Repository id of {name}", again=lambda: reapply(name, {"repository_id": found["id"]}, True))
        return None
    found = api("GET", f"/repositories/{package['repository_id']}")
    if found is None:
        return (f"{package['repository']} (id {package['repository_id']}) does not exist any more, or the bot cannot "
                f"read it: its tags wait for it")
    address = f"{FORGE}/{found['full_name']}"
    changed = []
    if address != package["repository"]:
        if found["owner"]["login"].lower() != package["repository"].split("/")[-2].lower():
            return f"{package['repository']} moved to another owner, {address}: a maintainer binds the name again"
        package["repository"] = address
        changed.append(f"repository {address}")
    # The owner of a package is the owner of its repository, as the host writes it: a package registered before
    # kept the account that opened the issue.
    if package.get("owner") != found["owner"]["login"]:
        package["owner"] = found["owner"]["login"]
        changed.append(f"owner {package['owner']}")
    if changed:
        write_package(name, package)
        fields = {"repository": package["repository"], "owner": package["owner"]}
        commit_main(f"Package {name}: " + ", ".join(changed), again=lambda: reapply(name, fields))
    return None


def reapply(name, fields, missing_only=False):
    # main moved while the round pushed a change of package.toml (another round, a request): the change is written
    # again over package.toml as main has it now, never by a rebase that conflicts. The same change made by the other
    # run leaves nothing to commit.
    path = os.path.join(package_dir(name), "package.toml")
    if not os.path.exists(path):
        raise RuntimeError(f"{name} is not on main any more")
    package = read_toml(path)
    for key, value in fields.items():
        if not missing_only or key not in package:
            package[key] = value
    write_package(name, package)


def versions_state(name):
    # [versions], [refused] and [failed] of the package, read from the disk: after a rebase they hold what another
    # run wrote, and a write from an older copy would take it away.
    found = read_toml(os.path.join(package_dir(name), "versions.toml"))
    return found.get("versions", {}), found.get("refused", {}), found.get("failed", {})


def waits(tag, commit, refusals, failures, request):
    # In the round, a tag refused at this commit waits for a new commit, or, refused for a dependency not published
    # yet, for that dependency. A request reads every refused and failed tag again, and answers only what changed.
    # A tag failed MAX_TRIES times before refusals were kept waits in the round too.
    refusal = refusals.get(tag)
    if refusal and refusal.get("commit") == commit:
        return not request and not dependency_ready(refusal)
    failed = failures.get(tag, {})
    return not request and failed.get("commit") == commit and failed.get("tries", 0) >= MAX_TRIES


def dependency_ready(refusal):
    # The dependency a refusal waits for is published now.
    dep, _, req = refusal.get("waits_for", "").partition(" ")
    return bool(req) and valid_name(dep) and req in versions_of(dep)


def has_ready(name):
    try:
        return any(dependency_ready(entry) for entry in versions_state(name)[1].values())
    except Exception:
        return False  # a versions.toml that cannot be read: scan_package says so in the round


def readme_state(readme):
    # What the page can show of the README of a version: none, too big (the page links the repository), or yes.
    return "none" if readme is None else "large" if len(readme) > README_MAX else "yes"


def read_manifest(files):
    # The manifest of the version, [manifest] of zerla.toml, in the shape of maola.toml (tools/manifest.py).
    found = manifest_in_use()
    if found.file not in files:
        raise Refused(f"the folder of the package has no {found.file}")
    try:
        return nfc(found.read(files[found.file]))
    except manifests.Unreadable as error:
        raise Refused(str(error)) from None


def nfc(value):
    # Every string of maola.toml in Unicode NFC, before any check and what the page stores: "e" and U+0301 is "é", one
    # text however the editor of the author wrote it. A combining mark is no hidden character: it passes.
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    if isinstance(value, list):
        return [nfc(v) for v in value]
    if isinstance(value, dict):
        return {k: nfc(v) for k, v in value.items()}
    return value


def remote_tags(package):
    # The tags of the repository and the object each one names, peeled: an annotated tag gives its commit.
    tags = {}
    for line in git("ls-remote", "--tags", package["repository"]).splitlines():
        commit, ref = line.split("\t")
        if ref.endswith("^{}"):
            tags[ref[10:-3]] = commit
        else:
            tags.setdefault(ref[10:], commit)
    return tags


def new_result():
    # What a scan decided in this run: a request answers only these. notes are facts for the author (a tag that
    # moved), never a reason to keep a request open. others: the versions of other packages a request published,
    # whose refusal waited for its package.
    # waiting: the versions that wait for an archive (ArchiveWait); the author is told only WAITING.
    # unreadable: "<name>: <why>", the package whose repository cannot be read now (deleted, moved to another owner):
    # its tags wait for it, and a request waits with them.
    # approval: "<name> <version> <commit>", the versions that wait for the approval of the maintainers ([access]).
    return {"published": [], "refused": [], "failed": [], "notes": [], "others": [], "waiting": [], "unreadable": [],
            "approval": []}


def scan(only=None):
    # A package or a tag that fails for a reason that is not a refusal (a host that does not answer, a broken
    # repository) goes to ERRORS and the round goes on with the others; the command fails at the end. A request
    # (only) reads the new tags, the tags that moved, and every refused and failed tag of its package.
    result = new_result()
    if not only:
        check_archives()
    for name in registered():
        if not only or name == only:
            scan_package(name, bool(only), result)
    # app 1.0.0 and lib 1.0.0 tagged together, app read first: app is refused, lib is not published yet. Once lib
    # is, the refusals that wait for it are read again in this run, as the round reads them, until nothing more is
    # published. What a request finds this way is kept apart: its answer is about its own package.
    others = new_result() if only else result
    found = len(result["published"])
    while found:
        before = len(others["published"])
        for name in registered():
            if name != only and has_ready(name):
                scan_package(name, False, others)
        found = len(others["published"]) - before
    if only:
        result["others"] = others["published"]
    return result


def fail(result, line):
    result["failed"].append(line)
    ERRORS.append(line)


def scan_package(name, request, result):
    package = read_toml(os.path.join(package_dir(name), "package.toml"))
    directory = package.get("directory", "")
    tag_prefix = directory.strip("/") + "/v" if directory else "v"
    try:
        reason = same_repository(name, package)
        if reason:
            result["unreadable"].append(f"{name}: {reason}")
            return
        tags = remote_tags(package)
    except Exception as error:
        fail(result, f"{name}: the tags cannot be read: {failure(error)}")
        return
    if request:
        gone = folder_gone(package, directory)
        if gone:
            result["notes"].append(gone)
    try:
        versions, refusals, failures = versions_state(name)
    except Exception as error:
        # A versions.toml that cannot be read stops this package, never the round.
        fail(result, f"{name}: versions.toml cannot be read: {failure(error)}")
        return
    waiting = []
    for tag, seen in sorted(tags.items()):
        version = tag[len(tag_prefix):]
        # A tag that does not start with v and a digit is not meant as a version (vendor, very-old). A tag belongs to
        # the package whose folder is its longest prefix: the root reads only v<version>, a folder only
        # <folder>/v<version>, so a / after the prefix is the tag of a folder inside (v2/v1.0.0, a/v1/v1.0.0).
        if not tag.startswith(tag_prefix) or not version[:1].isdigit() or "/" in version:
            continue
        if version in versions:
            # A version never changes: a tag moved after it was published is ignored, and a request says so.
            if request and versions[version].get("commit") != seen:
                result["notes"].append(f"tag {tag} moved after {version} was published: the version stays at commit "
                                       f"{versions[version].get('commit', '')[:12]}")
        elif not waits(tag, seen, refusals, failures, request):
            waiting.append((tag, version, seen))
    # The lowest versions first, at most MAX_NEW_TAGS a round: the others wait for the next one.
    waiting.sort(key=lambda entry: version_key(entry[1]))
    mark = {key: len(lines) for key, lines in result.items()}
    for tag, version, seen in waiting[:MAX_NEW_TAGS]:
        publish(name, package, directory, tag, version, seen, result)
    if len(waiting) > MAX_NEW_TAGS:
        MORE_TAGS[name] = (f"{len(waiting) - MAX_NEW_TAGS} more tags of {name} wait for the next round of the tags: "
                           f"a round reads at most {MAX_NEW_TAGS} new tags of a package")
        result["notes"].append(MORE_TAGS[name])
    commit_package(name, result, mark)


# The note of the tags of a package left for the next round, by name: said on every request of the package this run
# tells, its own and the ones it reconciles, so the requests of one burst read the same.
MORE_TAGS = {}


def folder_gone(package, directory):
    # On a request: the folder of the package is not on the default branch of its repository any more (renamed or
    # moved). Its tags are read as before, the tags of another folder never are: the answer says so, else a request
    # after a rename would say only "nothing new". None when the folder is there, or the host cannot say.
    if not directory or "repository_id" not in package:
        return None
    try:
        found = api("GET", f"/repositories/{package['repository_id']}")
        if not found:
            return None
        owner, repo = found["full_name"].split("/")
        branch_name = found.get("default_branch", "")
        inside = api("GET", f"/repos/{urllib.parse.quote(owner)}/{urllib.parse.quote(repo)}/contents/"
                            f"{url_path(directory)}?ref={urllib.parse.quote(branch_name, safe='')}")
    except Exception:
        return None
    if isinstance(inside, list):
        return None
    return (f"the folder {directory} is not in {FORGE}/{found['full_name']} on its branch {branch_name} any more: "
            f"tags of another folder are not read; ask the maintainers to move the package")


def commit_package(name, result, mark):
    # One commit for what this run decided for the package, not one per tag. If it does not reach main, nothing of
    # it is said as done: the next round reads the tags again, and takes the zips already uploaded.
    decided = {key: result[key][mark[key]:] for key in ("published", "refused", "failed")}
    parts = [f"{key} " + ", ".join(line[len(name) + 1:].split(":")[0] for line in lines)
             for key, lines in decided.items() if lines]
    if not parts:
        return
    try:
        # When main moved, its versions.toml is taken as it is now and what this run decided is written over it
        # (merge_versions): a rebase that conflicts would drop a publish for a [failed] line of another run.
        commit_main(f"Versions of {name}: " + "; ".join(parts), again=lambda: merge_versions(name))
    except Exception as error:
        for key in decided:
            del result[key][mark[key]:]
        NEW_READMES.pop(name, None)
        # Two requests of the same version: the one that pushes second finds it on main, published by the other,
        # and says published, once, as the other does.
        there = main_versions(name)
        kept = [line for line in decided["published"] if line.rsplit(" ", 1)[1] in there]
        result["published"] += kept
        if len(kept) < sum(len(lines) for lines in decided.values()):
            fail(result, f"{name}: what this run decided is not on main, the next round reads it again: {failure(error)}")
    published_meanwhile(name, result)


def decisions(name):
    return DECISIONS.setdefault(name, {"versions": {}, "refused": {}, "failed": {}, "archive": None})


def merge_versions(name):
    # main moved while this run pushed: versions.toml of the package is the one of main now, with what this run
    # decided written over it, by entry, never by lines of text. A published version wins over a [refused] or
    # [failed] entry of its tag, from this run or another: those entries go. A version already on main stays as it
    # is (a version never changes). A refusal or a failure of this run is written only for a tag whose version is
    # not on main: a failure of the host never hides a publish of another run.
    if not os.path.exists(os.path.join(package_dir(name), "package.toml")):
        raise RuntimeError(f"{name} is not on main any more")
    mine = decisions(name)
    versions, refusals, failures = versions_state(name)
    for version, entry in mine["versions"].items():
        versions.setdefault(version, entry)
    for tag, (version, entry) in mine["refused"].items():
        if version not in versions:
            refusals[tag] = entry
            failures.pop(tag, None)
    for tag, (version, entry) in mine["failed"].items():
        before = failures.get(tag, {})
        if (version in versions or refusals.get(tag, {}).get("commit") == entry["commit"]
                or (before.get("commit") == entry["commit"] and before.get("tries", 0) > entry["tries"])):
            continue  # published, refused at the same commit, or failed more times, by another run
        failures[tag] = entry
        refusals.pop(tag, None)
    published_tags = {entry.get("tag") for entry in versions.values()}
    for table in (refusals, failures):
        for tag in [t for t in table if t in published_tags]:
            del table[tag]
    drop_superseded(refusals, mine["versions"].values())
    write_versions(name, versions, refusals, failures)
    if mine["archive"]:
        package = read_toml(os.path.join(package_dir(name), "package.toml"))
        if package.get("archive") != mine["archive"]:
            package["archive"] = mine["archive"]
            write_package(name, package)


def drop_superseded(refusals, published):
    # A refusal of another tag at the commit of a version this run published goes: the same files are published
    # (a package whose folder moved published json/v0.1.0 where v0.1.0 was refused, and kept the refusal).
    commits = {entry.get("commit") for entry in published if entry.get("commit")}
    for tag in [t for t, entry in refusals.items() if entry.get("commit") in commits]:
        del refusals[tag]


def published_meanwhile(name, result, fetch=False):
    # A version this run failed, published on main by another run of the same version: the answer of this run is
    # published, not failed then published, and the failure is not an error of the job. fetch: read main again
    # first (a request, right before its answer).
    lines = [line for line in result["failed"] if line.startswith(name + " ") and ": " in line]
    if not lines:
        return
    if fetch:
        try:
            git("fetch", "-q", "origin", "main")
        except Exception:
            return  # main cannot be read now: the answer says what this run knows
    there = main_versions(name)
    for line in lines:
        version = line[len(name) + 1:].split(":")[0]
        if version not in there:
            continue
        result["failed"].remove(line)
        if line in ERRORS:
            ERRORS.remove(line)
        if f"{name} {version}" not in result["published"]:
            result["published"].append(f"{name} {version}")


def main_versions(name):
    # [versions] of the package on main, as the last fetch saw it: not the files of this run.
    return state_at("origin/main", name)[0]


def state_at(rev, name):
    # [versions] and [refused] of the package at a commit of main, empty when the package has no versions.toml there.
    path = "/".join(["packages", *name.split("/"), "versions.toml"])
    try:
        found = tomllib.loads(git("show", f"{rev}:{path}"))
    except Exception:
        return {}, {}
    return found.get("versions", {}), found.get("refused", {})


def main_before(since):
    # The last commit of main older than the moment, "" when main has none. A commit of the same second counts as
    # after it: a version published in the second the issue was opened is said, never lost.
    try:
        return git("rev-list", "-1", f"--before=@{int(since.timestamp()) - 1}", "origin/main")
    except Exception:
        return ""


def owed(name, since, said, directory="", bases=None):
    # What the state of main owes a request opened at `since`: the versions of its package published on main since
    # then, and the tags refused since then, each as the line of an answer, without the lines the bot said on the
    # issue already. From main, never from what one run saw: a run cancelled, or a run that read main after another
    # published, changes nothing of it. bases: a cache of the commits of main before a moment, for the round.
    bases = {} if bases is None else bases
    key = int(since.timestamp())
    if key not in bases:
        bases[key] = main_before(since)
    then_versions, then_refused = state_at(bases[key], name) if bases[key] else ({}, {})
    now_versions, now_refused = state_at("origin/main", name)
    published = [f"published {name} {v}" for v in sorted(set(now_versions) - set(then_versions), key=version_key)]
    prefix = directory.strip("/") + "/v" if directory else "v"
    refused = [f"refused {name} {tag[len(prefix):] if tag.startswith(prefix) else tag}: {entry.get('reason', '')}"
               for tag, entry in sorted(now_refused.items()) if then_refused.get(tag) != entry]
    return [l for l in published if l not in said], [l for l in refused if l not in said]


def unread_tags(name, package):
    # How many tags of the package name a version main does not hold yet, and are not refused at their commit: what a
    # run or the round still publishes or refuses. The rules of a tag of scan_package: the longest prefix, v and a digit.
    directory = package.get("directory", "")
    prefix = directory.strip("/") + "/v" if directory else "v"
    versions, refusals = state_at("origin/main", name)
    count = 0
    for tag, seen in remote_tags(package).items():
        version = tag[len(prefix):]
        if not tag.startswith(prefix) or not version[:1].isdigit() or "/" in version or version in versions:
            continue
        if (refusals.get(tag) or {}).get("commit") != seen:
            count += 1
    return count


def said_lines(number):
    # Every line the bot wrote on the issue, before a reopen too: what it announced already.
    return {line for c in comments(number, every=True) for line in (c.get("body") or "").splitlines()}


def page_id(version):
    # The id of a version on the page (vidOf of site/app.js): lower case, a run of other characters one -.
    return re.sub(r"[^a-z0-9]+", "-", version.lower())


def read_tag(checkout, package, directory, name, tag, version):
    # The commit of the tag, its date and the zip of its folder, from the repository of the author. A failure here is
    # the repository's, and counts a try (Unreadable); a refusal stays a refusal.
    try:
        git("init", "-q", cwd=checkout)
        git("fetch", "-q", "--depth", "1", package["repository"], f"refs/tags/{tag}", cwd=checkout)
        kind = git("cat-file", "-t", "FETCH_HEAD^{}", cwd=checkout)
        if kind != "commit":
            raise Refused(f"the tag points to a {kind}, not a commit")
        commit = git("rev-parse", "FETCH_HEAD^{commit}", cwd=checkout)
        date = git("show", "-s", "--format=%cs", commit, cwd=checkout)
        return (commit, date, *pack(checkout, commit, directory, f"{name.split('/')[-1]}-{version}"))
    except Refused:
        raise
    except Exception as error:
        raise Unreadable(failure(error)) from error


def publish(name, package, directory, tag, version, seen, result):
    versions, refusals, failures = versions_state(name)
    try:
        if manifest_config() is None:
            # A wrong [manifest] of zerla.toml is the registry's, never the author's: the tag waits, nothing is
            # written for it, and the round after the fix publishes it.
            raise ArchiveWait("[manifest] of zerla.toml is wrong")
        problem = semver_problem(version)
        if problem:
            raise Refused(problem)
        twin = next((v for v in versions if page_id(v) == page_id(version)), None)
        if twin:
            raise Refused(f"{version} and the published {twin} differ only in case, or in . and -: the page and a "
                          f"disk that ignores case read them as one version. Tag another version")
        if needs_approval("versions", name) and APPROVED.get(name, {}).get(version) != seen[:12]:
            raise ApprovalWait("the approval of the maintainers, [access] versions")
        with tempfile.TemporaryDirectory() as checkout:
            commit, date, data, files_hash, files = read_tag(checkout, package, directory, name, tag, version)
            manifest = read_manifest(files)
            check(name, version, manifest, data)
            archive, url, kept = upload(name, version, {**package, "_data": data, "_hash": files_hash})
            if package.get("archive") != archive:
                package["archive"] = archive
                write_package(name, package)
                decisions(name)["archive"] = archive
        versions[version] = version_entry(tag, commit, files_hash, url, kept, date, manifest, files)
        refusals.pop(tag, None)
        failures.pop(tag, None)
        drop_superseded(refusals, [versions[version]])
        write_versions(name, versions, refusals, failures)
        mine = decisions(name)
        mine["versions"][version] = versions[version]
        mine["refused"].pop(tag, None)
        mine["failed"].pop(tag, None)
        result["published"].append(f"{name} {version}")
        NEW_READMES[name] = (version, files.get("README.md"))
    except Refused as reason:
        refuse(name, tag, version, seen, str(reason), result, reason.waits_for)
    except Unreadable as error:
        failed(name, tag, version, seen, str(error), result, counts=True)
    except ApprovalWait as wait:
        result["approval"].append(f"{name} {version} {seen[:12]}")
        print(f"{name} {version} waits: {wait}")
    except ArchiveWait as wait:
        # Not the author's: the maintainers have their issue (or, for a wrong [manifest], the error of the round),
        # and the round publishes it once the archive exists. Nothing is written for the tag, and no try is counted.
        result["waiting"].append(f"{name} {version}")
        print(f"{name} {version} waits: {wait}")
    except Exception as error:
        # The host or the registry (the API, an upload, the archive, a write): never the author's, so no try is
        # counted and every round tries again; a zip already uploaded is taken from its archive.
        failed(name, tag, version, seen, failure(error), result, counts=False)


def version_entry(tag, commit, files_hash, url, kept, date, manifest, files):
    package = manifest["package"]
    return {
        "tag": tag, "commit": commit, "hash": files_hash,
        "archive": url, "archive_sha256": hashlib.sha256(kept).hexdigest(), "size": len(kept),
        "maola_version": package.get("maola_version", ""),
        "date": date,
        "dependencies": [f"{n} {v if isinstance(v, str) else v.get('version', '')}"
                         for n, v in sorted(manifest.get("dependencies", {}).items())],
        "description": package.get("description", "").replace("\r\n", "\n"),
        "license": package.get("license", ""),
        # name, version and license of every C library, as its maola.toml declares them: shown, not checked.
        "c_dependencies": [f"{n} {v.get('version', '')} {v.get('license', '')}"
                           for n, v in sorted(manifest.get("c-dependencies", {}).items())],
        "keywords": package.get("keywords", []),
        # [build] targets of maola.toml; empty when the key is not there: every target (pacchetti.md).
        "targets": manifest.get("build", {}).get("targets", []),
        "readme": readme_state(files.get("README.md")),
        # The repository the manifest names, when it names one: the registered repository stays the source.
        **({"repository": package["repository"]} if package.get("repository") else {}),
        **about(manifest, files),
    }


# The longest reason kept and said: a refusal lists every problem of a manifest.
REASON_LONGEST = 1500


def refuse(name, tag, version, seen, reason, result, waits_for=""):
    versions, refusals, failures = versions_state(name)
    reason = cut(reason, REASON_LONGEST)
    before = refusals.get(tag, {})
    if before.get("commit") == seen and before.get("reason") == reason and tag not in failures:
        return  # the same refusal, on main and said before: a request with nothing new lists it once
    result["refused"].append(f"{name} {version}: {reason}")
    refusals[tag] = {"commit": seen, "reason": reason, **({"waits_for": waits_for} if waits_for else {})}
    failures.pop(tag, None)
    write_versions(name, versions, refusals, failures)
    decisions(name)["refused"][tag] = (version, refusals[tag])
    decisions(name)["failed"].pop(tag, None)


def failed(name, tag, version, seen, reason, result, counts):
    # counts: the repository of the author could not be read. Its tries at the same commit add up, and at MAX_TRIES
    # the tag is refused with the last reason, so a broken repository does not fail every round forever. Any other
    # failure keeps its tries: the host or the registry failed, not the author, and every round tries again.
    versions, refusals, failures = versions_state(name)
    before = failures.get(tag, {})
    tries = before.get("tries", 0) if before.get("commit") == seen else 0
    if counts:
        tries += 1
        if tries >= MAX_TRIES:
            ERRORS.append(f"{name} {version}: {reason}")
            refuse(name, tag, version, seen, f"the repository failed {tries} times at this commit, the last: {reason}",
                   result)
            return
    fail(result, f"{name} {version}: {reason}")
    entry = {"commit": seen, "reason": reason, "tries": tries}
    if failures.get(tag) == entry and tag not in refusals:
        return  # the same failure, already on main
    failures[tag] = entry
    refusals.pop(tag, None)  # a refused tag read again by a request: what it is now is this failure
    try:
        write_versions(name, versions, refusals, failures)
        decisions(name)["failed"][tag] = (version, entry)
        decisions(name)["refused"].pop(tag, None)
    except Exception as error:
        ERRORS.append(f"{name} {version}: the failure cannot be written: {failure(error)}")


def standing_refusals(name):
    # The tags refused before, in one short line each: the answer of a request with nothing new.
    _, refusals, _ = versions_state(name)
    lines = [f"{tag}: {cut(entry.get('reason', ''), 120)}" for tag, entry in sorted(refusals.items())]
    return lines[:20] + ([f"and {len(lines) - 20} more"] if len(lines) > 20 else [])


# A register whose commit is on main and that has no answer of the bot this long after it: its run was cancelled or
# died between the commit and the answer, and the round answers it. A run still going answers well before this.
REPAIR_AFTER = 15 * 60


def close_published(published=(), skip=None, refused=(), names=None):
    # The reconciliation of the answers with the state of main: every open request (of `names`, or of every package),
    # and every closed request still labelled waiting, gets what main owes it (owed): the versions of its package
    # published since it was opened, and, labelled waiting, the tags refused since then, minus what the bot said on it.
    # published and refused: the lines of this run, said too. The request of this run (skip) has its own answer. A
    # request ends once everything it asked is answered: published, or, waiting, refused (the author fixes the tag,
    # then reopens the request). A register closes this way only when the bot took it (its answer says
    # `registered <name>:`); a register whose `Register <name> (#<number>)` is on main for REPAIR_AFTER with no such
    # answer lost its run (cancelled) and gets the answer of its run now. A closed request labelled waiting (closed by
    # its author meanwhile) is told, stays closed, and loses the label. The round runs this at its start and at its end,
    # so a round cancelled half way is repaired by the next. An error of the host on an issue is logged, and the run
    # goes on: it never fails the request of this run, nor answers on it.
    by_name, refused_by_name = {}, {}
    for line in published:
        by_name.setdefault(line.rsplit(" ", 1)[0], []).append(f"published {line}")
    for line in refused:
        refused_by_name.setdefault(line.split(": ", 1)[0].rsplit(" ", 1)[0], []).append(f"refused {line}")
    try:
        subprocess.run(["git", "fetch", "-q", "origin", "main"], cwd=ROOT, capture_output=True, timeout=GIT_TIMEOUT)
    except Exception:
        pass  # main as this run holds it
    try:
        items = open_requests()
    except Exception as error:
        print(f"warning: the open requests cannot be read, none is answered: {failure(error)}", file=sys.stderr)
        return
    try:
        seen = {str(i["number"]) for i in items}
        items += [i for i in waiting_closed() if str(i["number"]) not in seen]
    except Exception as error:
        print(f"warning: the closed requests labelled waiting cannot be read: {failure(error)}", file=sys.stderr)
    try:
        packages = registered_packages()
    except Exception:
        packages = {}
    bases = {}
    for item in items:
        words = (item.get("title") or "").split()
        if len(words) != 2 or str(item["number"]) == str(skip) or (names is not None and words[1] not in names):
            continue
        try:
            reconcile(item, words[0].lower(), words[1], packages.get(words[1]), by_name, refused_by_name, bases)
        except Exception as error:
            print(f"warning: issue {item['number']} is not answered: {failure(error)}", file=sys.stderr)


def reconcile(item, word, name, package, by_name, refused_by_name, bases):
    number = item["number"]
    labels = item.get("labels") or []
    waiting = any(l.get("name") == WAITING_LABEL for l in labels)
    said = said_lines(number)
    head = []
    if word == "register" and not any(line.startswith(f"registered {name}:") for line in said):
        took = register_commit(name, number)
        if took is None or time.time() - took < REPAIR_AFTER or not package:
            return  # not taken by the bot, or its run is still to answer
        directory = package.get("directory", "")
        head = [f"registered {name}: {package['repository']}" + (f" {directory}" if directory else "")]
    since = moment(item["created_at"]) if item.get("created_at") else STARTED
    published, refused = owed(name, since, said, (package or {}).get("directory", ""), bases)
    published += [l for l in by_name.get(name, []) if l not in said and l not in published]
    refused += [l for l in refused_by_name.get(name, []) if l not in said and l not in refused]
    if not head and not waiting:
        refused = []  # a request not waiting: its refusals are the ones its own run said
    lines = head + published + refused
    more = [MORE_TAGS[name]] if name in MORE_TAGS else []
    unread = 0
    if head:
        # The repair answers as the run would have: it reads the tags. A tag not on main yet (another run or the
        # round publishes it) leaves the request waiting, labelled, so the publish is told; never "no new tag" next
        # to a tag that exists. Tags that cannot be read now: the next round repairs it.
        try:
            unread = unread_tags(name, package)
        except Exception as error:
            print(f"warning: issue {number} is repaired by the next round, the tags cannot be read: "
                  f"{failure(error)}", file=sys.stderr)
            return
    if unread:
        comment(number, "\n".join(lines + more + [WAITING]), close=False)
        set_label(number, WAITING_LABEL, True, labels)
        return
    if head and not published and not refused:
        directory = package.get("directory", "")
        lines.append(f"no new tag {directory + '/' if directory else ''}v<version> to read yet")
    if not published and not refused and not head:
        return
    # A repaired register stays open with refusals, as its run would have left it; any other request ends here.
    close = not (head and refused and not waiting)
    lines += more
    if item.get("state") == "closed":
        comment(number, "\n".join(lines), close=False, closed_ok=True)
    else:
        comment(number, "\n".join(lines), close=close)
    if waiting:
        set_label(number, WAITING_LABEL, False, labels)


def register_commit(name, number):
    # The time of the commit `Register <name> (#<number>)` on main, or None: the bot took the name for this request.
    try:
        lines = git("log", "origin/main", "-F", f"--grep=Register {name} (#{number})", "--format=%ct %s").splitlines()
    except Exception:
        return None
    for line in lines:
        when, _, subject = line.partition(" ")
        if subject == f"Register {name} (#{number})":
            return int(when)
    return None


def waiting_closed():
    # The closed requests that still have the label waiting: closed by their author while they waited.
    found = []
    for item in issue_list("closed", labels=WAITING_LABEL):
        words = (item.get("title") or "").split()
        if (len(words) == 2 and words[0].lower() in ("register", "version")
                and any(l.get("name") == WAITING_LABEL for l in item.get("labels") or [])):
            found.append({**item, "state": item.get("state") or "closed"})
    return found


def comments(number, every=False):
    # The comments the bot wrote on the issue: the only ones its answers and the closing of requests read, so a line
    # `published ...` written by anyone else is never taken for an answer. For the request of a run started by a
    # reopen, only those after the reopen: the answer of before does not stop the answer of now. every: all of them,
    # before the reopen too (what the bot announced, owed).
    me = bot_login()
    found = [c for c in issue_comments(number) if (c.get("user") or {}).get("login") == me]
    since = REOPENED.get(str(number))
    if since is None or every:
        return found
    return [c for c in found if not c.get("created_at") or moment(c["created_at"]) >= since]


def issue_comments(number):
    # Every comment of the issue: GitHub gives them by pages, Forgejo and Gitea all at once.
    path = f"/repos/{ORG}/{REGISTRY}/issues/{number}/comments"
    return list(api_list(path)) if GITHUB else api("GET", path) or []


# The request of this run, when a reopen started it: its number, and when it was reopened.
REOPENED = {}


def moment(text):
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))


def reopened_at(number):
    # When the issue was last reopened, from its timeline; the start of this run when the host does not say.
    # Forgejo and Gitea write a reopen as type "reopen", GitHub as event "reopened".
    last = None
    try:
        for event in api_list(f"/repos/{ORG}/{REGISTRY}/issues/{number}/timeline"):
            if (event.get("type") == "reopen" or event.get("event") == "reopened") and event.get("created_at"):
                last = max(last, moment(event["created_at"])) if last else moment(event["created_at"])
    except Exception as error:
        print(f"warning: the timeline of issue {number} cannot be read: {failure(error)}", file=sys.stderr)
    return last or STARTED


def open_requests(user=None):
    # The open issues of the registry titled register <name> or version <name>, of one user or of all.
    found = []
    for item in issue_list("open", creator=user or ""):
        words = item["title"].split()
        if (len(words) == 2 and words[0].lower() in ("register", "version")
                and (not user or (item.get("user") or {}).get("login") == user)):
            found.append(item)
    return found


def name_clash(name, repository_id=None, directory="", packages=None):
    # Why a name cannot be registered next to the packages of the registry, or None. A name that exists is refused
    # whoever asks, its owner too: a register never binds a name again, a maintainer moves a package (docs/publish.md).
    # packages: {name: package.toml}, the working tree by default; after a rebase, the packages of main only.
    packages = registered_packages() if packages is None else packages
    for other, entry in sorted(reserved().items()):
        if name == other or name.startswith(other + "/") or other.startswith(name + "/"):
            reason = entry.get("reason") if isinstance(entry, dict) else None
            return f"{other} is reserved: {reason or 'kept by the maintainers'}"
    if name in packages:
        return f"{name} is already registered{registered_by(name)}"
    if any(n.startswith(name + "/") or name.startswith(n + "/") for n in packages):
        return f"{name} is the start of another name, or another name is the start of it"
    # One folder of one repository is one package: two names on it would publish the same tags twice.
    if repository_id is not None:
        for other, package in sorted(packages.items()):
            if package.get("repository_id") == repository_id and package.get("directory", "") == directory:
                return f"this folder is already the package {other}"
    return None


def reserved():
    # reserved.toml at the root of the registry, written by the maintainers: the names nobody registers, with a reason
    # and a date (a package removed for malicious code). Read at every register, from the working tree: after a
    # rebase, the one of main. No file, no reserved name; a file that cannot be read fails the request, never lets a
    # name through.
    found = read_toml(os.path.join(ROOT, "reserved.toml")).get("names", {})
    if not isinstance(found, dict):
        raise RuntimeError("reserved.toml: `names` is not a table of names")
    return found


def registered_packages():
    # package.toml of every package of the working tree, by name.
    found = {}
    for here, _, files in os.walk(os.path.join(ROOT, "packages")):
        if "package.toml" in files:
            package = read_toml(os.path.join(here, "package.toml"))
            found[package["name"]] = package
    return found


def main_packages(ref="origin/main"):
    # package.toml of every package of main as the last fetch saw it, without the commit of this run.
    found = {}
    for path in git("ls-tree", "-r", "--name-only", ref, "--", "packages").splitlines():
        if path.endswith("/package.toml"):
            package = tomllib.loads(git("show", f"{ref}:{path}"))
            found[package["name"]] = package
    return found


def commit_main(message, register=None, again=None):
    # register: the package.toml a Register commit adds. Two requests opened together both pass the checks before
    # the commit; the one that comes second sees the other on main after its rebase, and gives up: the same name, a
    # name that starts the other, or the same folder of the same repository.
    # again: when main moved, no rebase: main is taken as it is, again() writes the files of this run over it, and
    # the commit is made anew; with nothing left to write, main holds it all already.
    git("add", "packages")
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT, timeout=GIT_TIMEOUT).returncode == 0:
        return False
    git("-c", "user.name=zerla-bot", "-c", "user.email=zerla-bot@localhost", "commit", "-q", "-m", message)
    for attempt in range(5):
        if subprocess.run(["git", "push", "-q", "origin", "HEAD:main"], cwd=ROOT, capture_output=True,
                          timeout=GIT_TIMEOUT).returncode == 0:
            return True
        if again:
            try:
                git("fetch", "-q", "origin", "main")
                git("reset", "-q", "--hard", "origin/main")
                again()
                git("add", "packages")
            except Exception:
                git("reset", "-q", "--hard", "origin/main")
                raise
            if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT, timeout=GIT_TIMEOUT).returncode == 0:
                return False
            git("-c", "user.name=zerla-bot", "-c", "user.email=zerla-bot@localhost", "commit", "-q", "-m", message)
            continue
        rebase = subprocess.run(["git", "-c", "user.name=zerla-bot", "-c", "user.email=zerla-bot@localhost", "pull", "-q",
                                 "--rebase", "origin", "main"], cwd=ROOT, capture_output=True, timeout=GIT_TIMEOUT)
        if rebase.returncode != 0:
            # Another run changed the same file: the rebase stops half way, and every later commit of this run would
            # fail on it. It is undone and main taken as it is; what this commit carried, the next round reads again.
            subprocess.run(["git", "rebase", "--abort"], cwd=ROOT, capture_output=True, timeout=GIT_TIMEOUT)
            git("reset", "-q", "--hard", "origin/main")
            if register and register["name"] in registered():
                raise Refused(f"{register['name']} is already registered{registered_by(register['name'])}")
            raise RuntimeError(f"{message}: the commit conflicts with main, the next round tries again")
        clash = register and name_clash(register["name"], register.get("repository_id"),
                                        register.get("directory", ""), main_packages())
        if clash:
            git("reset", "-q", "--hard", "origin/main")
            raise Refused(clash)
    # The commit stays out of main, and out of the next commit of this run too: it would ride with its push.
    git("reset", "-q", "--hard", "origin/main")
    raise RuntimeError("main moved five times while the bot pushed")


def downloads():
    counts = {}
    release_list = [r for archive in archives() for r in releases(archive)]
    for release in release_list:
        if STORE == "registry" and not zerla_release(release):
            continue  # a release of the registry that is not a package
        for asset in release.get("assets") or []:
            counts[(release["name"], asset["name"][:-4])] = asset["download_count"]
    return counts


def owner_of(login):
    found = api("GET", f"/users/{login}") or {}
    return {"login": login, "url": f"{FORGE}/{login}", "avatar": found.get("avatar_url", "")}


def url_path(directory):
    # A folder in an address, each part quoted: a % or a ? of a folder never reads as an escape or a query.
    return urllib.parse.quote(directory.strip("/"), safe="/")


def readme_links(repository, directory, commit):
    # The page fetches the README: through /forge/ of the pages host, the same origin, since the raw files of Forgejo
    # carry no CORS header. On GitHub the raw files have it, and the address is the raw one.
    # The proxy passes only that Markdown file (docs/setup.md): the images of the README come from the host itself,
    # readme_raw, which needs no CORS for an <img>.
    if GITHUB:
        sub = url_path(directory) + "/" if directory else ""
        base = repository.rstrip("/")
        raw = (base.replace(FORGE, "https://raw.githubusercontent.com", 1) + f"/{commit}/" if FORGE_HOST == "github.com"
               else f"{base}/raw/{commit}/") + sub
        return {"readme_url": raw + "README.md", "readme_raw": raw, "readme_page": f"{base}/tree/{commit}/{sub}"}
    inside = f"/raw/commit/{commit}/" + (url_path(directory) + "/" if directory else "")
    proxied = repository.rstrip("/").replace(FORGE, PAGES + "/forge", 1) + inside
    page = f"{repository.rstrip('/')}/src/commit/{commit}/" + (url_path(directory) + "/" if directory else "")
    return {"readme_url": proxied + "README.md", "readme_raw": repository.rstrip("/") + inside, "readme_page": page}


def owners(old_pages):
    # The accounts of the owners, kept on pages in owners.json: an index does not ask the host for every package
    # at every run, only for an owner it has not seen in OWNER_DAYS days.
    path = os.path.join(old_pages, "owners.json")
    cache = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    today = datetime.date.today()

    def owner(login):
        kept = cache.get(login)
        if not kept or (today - datetime.date.fromisoformat(kept["date"])).days >= OWNER_DAYS:
            cache[login] = {**owner_of(login), "date": today.isoformat()}
        return {k: v for k, v in cache[login].items() if k != "date"}
    return owner, cache


def branch(name):
    # A checkout of a branch of the registry, or an empty folder when the branch does not exist yet.
    folder = tempfile.mkdtemp()
    if subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", name, f"{FORGE}/{ORG}/{REGISTRY}.git", folder],
                      capture_output=True, timeout=GIT_TIMEOUT).returncode != 0:
        git("init", "-q", "-b", name, cwd=folder)
    return folder


def stats():
    # Downloads per day (proposal .7): download_count is a total, so a day is the difference with the last run.
    # One file per package on the branch "stats", the last 90 days; a second run on the same day adds to that day.
    today = os.environ.get("STATS_DATE") or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    # Two runs that push together (Forgejo runs a concurrency group in parallel): the one rejected reads the
    # downloads and the branch again and writes its totals over it, as a second run of the day does. A total is the
    # larger of the branch and the read, so it never goes down and a download is never counted twice. When the other
    # run wrote the same totals, there is nothing left to write: the downloads are on the branch, and the run ends well.
    for attempt in range(5):
        by_package = {}
        for (name, version), count in downloads().items():
            by_package.setdefault(name, {})[version] = count
        work = branch("stats")
        write_stats(work, by_package, today)
        git("add", ".", cwd=work)
        if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=work, timeout=GIT_TIMEOUT).returncode == 0:
            if attempt:
                print("stats: another run wrote these downloads meanwhile: nothing left to write")
            return
        git("-c", "user.name=zerla-bot", "-c", "user.email=zerla-bot@localhost", "commit", "-q", "-m",
            f"Downloads of {today}", cwd=work)
        if subprocess.run(["git", "push", "-q", f"{FORGE}/{ORG}/{REGISTRY}.git", "stats"], cwd=work,
                          capture_output=True, timeout=GIT_TIMEOUT).returncode == 0:
            return
        print("stats: the branch moved while the bot pushed: read again")
    raise RuntimeError("stats moved five times while the bot pushed")


def write_stats(work, by_package, today):
    for name, totals in by_package.items():
        path = os.path.join(work, *name.split("/")) + ".json"
        old = json.load(open(path)) if os.path.exists(path) else {"format": 1, "totals": {}, "days": []}
        day = {v: n - old["totals"].get(v, 0) for v, n in totals.items() if n > old["totals"].get(v, 0)}
        # A total never goes down: a run that read the host before another one wrote keeps the newer totals.
        totals = {**old["totals"], **{v: max(n, old["totals"].get(v, 0)) for v, n in totals.items()}}
        days = old["days"]
        if not os.path.exists(path):
            pass  # the first night: the totals so far, not of one day; the days start tomorrow
        elif not day and not days:
            pass  # the first night written already, by another run: nothing new since
        elif days and days[-1][0] == today:
            for v, n in day.items():
                days[-1][1][v] = days[-1][1].get(v, 0) + n
        else:
            days.append([today, day])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", newline="\n") as f:
            json.dump({"format": 1, "totals": totals, "days": days[-90:]}, f, separators=(",", ":"))


def zerla_version():
    # The version of Zerla this registry runs: the newest section of CHANGELOG.md, shown in the footer of the site.
    path = os.path.join(ROOT, "CHANGELOG.md")
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as f:
        found = re.search(r"^## v(\d+\.\d+\.\d+)", f.read(), re.M)
    return found[1] if found else ""


# The README.md of the template, as each version of Zerla shipped it: the sha256 of its text with LF line ends
# (text_hash). A registry made from the template starts with one of them; the round replaces it with the README of
# the registry (registry_readme). Every version is listed, not only the one this registry runs: the first merge of
# Zerla with --allow-unrelated-histories keeps the README the registry was made from (README.md merge=ours). A README
# the owner changed is none of these, and the bot never touches it again. A version of Zerla that changes README.md
# adds its hash here: tests/test_readme.py checks that the current one is listed.
TEMPLATE_READMES = {
    "2b7adf3a25ea3000a3f7efabe3ad93cb78db504796c98a108ca70c86e8796c24",  # v0.1.0
    "1ce7124827438eb55adc9b2097a466535fe63d2cb31dca11b389802db456ed0a",  # v0.2.0, v0.2.1
    "b2179a520216eac807525b56a7553bb5ceca360bb8674ed058e6d22e6b1f3047",  # v0.3.0, v0.3.1
    "79ae8daacf06d74e0be52360f4a8aee583be82bd14fda2cf2dced60d474b12db",  # v0.3.3
    "233c8d75ee1b841a8ec209bd1eab3bbe81cb4f1905e957aeab57ff63a131946f",  # v0.3.4 to v0.3.10
    "6f15009c4939f97b46bef1c95672622f3304158fd12f80b22582e3b3a28717cc",  # v0.3.11
    "27f7e5e4b4d586796917bd245aa59a2f4ad84dfd97fb9ee1e3ac1b3cf8147af5",  # v0.3.12
    "2061b13f3017ec1c3b5e0f4ea82c8867b229c1dbf4ec26bf88040f81eb61d0d3",  # v0.3.13, v0.3.14
    "4d55af88512c14f0624cbd1b428075f7d8d9d07101b8b6184fbe3f377ef4f2b1",  # v0.3.15
}
ZERLA_SOURCE = "https://github.com/maola-lang/zerla"


def text_hash(data):
    # The sha256 of a text whatever its line ends: a clone on Windows may hold CRLF.
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def readme_of_registry():
    # The README of the registry, from zerla.toml: its name, its site, how to publish, the commands of [use], who
    # runs it, and the version of Zerla it was made with.
    site = CONFIG.get("site", {})
    title = site.get("title") or CONFIG["registry"]["name"]
    owner = site.get("owner", {})
    version = zerla_version()
    source = CONFIG.get("update", {}).get("from") or ZERLA_SOURCE
    lines = [f"# {title}", ""]  # no SPDX header: the README belongs to the owner of the registry, not to Zerla
    if site.get("tagline"):
        lines += [site["tagline"], ""]
    spoken = language()
    lines += [f"A registry of packages for [{spoken['name']}]({spoken['url']}). The packages, their versions "
              f"and their documentation: <{PAGES}>.", "",
              "## Publish a package", "",
              "Register the name once with an issue `register <name>` of this repository, then tag each version, "
              "`v1.2.0`: the bot publishes it and answers on the issue. The names, the issues, "
              f"`{MF()}` and every refusal: [publish](docs/publish.md), and the site, <{PAGES}>.", "",
              "## Use it", ""]
    # [use] of zerla.toml: <name> and <version> stand for the package and its version, the site and the name of the
    # registry are filled in. The [registries] of maola only when a command is of maola.
    commands = use_commands()
    values = {"name": "<name>", "version": "<version>", "pages": PAGES, "registry": CONFIG["registry"]["name"]}
    maola = any(c["run"].startswith("maola ") for c in commands)
    if maola:
        lines += ["In the `config.toml` of `maola`, the owners whose names come from this registry, a domain or an "
                  "account of its host:", "",
                  "```toml", "[registries]", f'"<owner>" = "{PAGES}"', "```", ""]
    lines += [("Then add" if maola else "Add") + " a package to a project, `<name>` its name"
              + (", `<version>` one of its versions" if any("{version}" in c["run"] for c in commands) else "") + ":",
              ""]
    for command in commands:
        lines += [f"{command['label']}:", "", "```shell", fill_command(command["run"], values), "```", ""]
    if owner.get("name"):
        lines += [f"Run by [{owner['name']}]({owner['url']})." if owner.get("url") else f"Run by {owner['name']}.", ""]
    lines += [f"Made with [Zerla{' ' + version if version else ''}]({source}).", ""]
    return "\n".join(lines)


def registry_readme():
    # The round writes the README of the registry when main has none, or still the README of the template
    # (TEMPLATE_READMES): once written, or once the owner changed it, the bot never writes it again. A push that main
    # refuses (another run moved it) leaves it to the next round. True when it was written.
    path = os.path.join(ROOT, "README.md")
    if os.path.lexists(path):
        if not os.path.isfile(path) or os.path.islink(path):
            return False
        with open(path, "rb") as f:
            if text_hash(f.read()) not in TEMPLATE_READMES:
                return False
    write_file(path, readme_of_registry())
    git("add", "README.md")
    git("-c", "user.name=zerla-bot", "-c", "user.email=zerla-bot@localhost", "commit", "-q", "-m",
        "The README of the registry, from zerla.toml")
    if subprocess.run(["git", "push", "-q", "origin", "HEAD:main"], cwd=ROOT, capture_output=True,
                      timeout=GIT_TIMEOUT).returncode != 0:
        git("reset", "-q", "--hard", "HEAD~1")
        print("the README of the registry is written by the next round: main moved")
        return False
    print("the README of the registry is written")
    return True


def repository_fields():
    # The repository of the registry links its site: its website (homepage on GitHub) is pages when it differs, and
    # its description, when empty, the tagline. A token that may not change the repository (403, the token of a
    # workflow on GitHub) or does not see it (404) is not an error of the round: it is said, and the round goes on.
    info = api("GET", f"/repos/{ORG}/{REGISTRY}") or {}
    key = "homepage" if GITHUB else "website"
    change = {}
    if (info.get(key) or "").rstrip("/") != PAGES:
        change[key] = PAGES
    tagline = CONFIG.get("site", {}).get("tagline", "")
    if tagline and not (info.get("description") or "").strip():
        change["description"] = tagline
    if not change:
        return
    try:
        api("PATCH", f"/repos/{ORG}/{REGISTRY}", change)
    except HostError as error:
        if error.code not in (403, 404):
            raise
        print(f"note: the {' and the '.join(change)} of the repository are not set, the token may not: {error}")
        return
    print(f"the {' and the '.join(change)} of the repository are set")


def site_config(site):
    # [site] of zerla.toml: every key optional. The logo is a file of the registry, copied to pages as brand.<ext>.
    config = CONFIG.get("site", {})
    logo = ""
    if config.get("logo"):
        logo = "brand" + os.path.splitext(config["logo"])[1]
        shutil.copyfile(os.path.join(ROOT, config["logo"]), os.path.join(site, logo))
    return {"title": config.get("title", ""), "tagline": config.get("tagline", ""), "heading": config.get("heading", ""),
            "accent": config.get("accent", ""), "logo": logo,
            "banner": config.get("banner", ""), "banner_link": config.get("banner_link", ""),
            "links": [{"text": l.get("text", ""), "url": l.get("url", "")} for l in config.get("links", [])],
            "description": config.get("description", ""),
            "owner": {"name": config.get("owner", {}).get("name", ""), "url": config.get("owner", {}).get("url", "")},
            "contact": config.get("contact", ""), "security_contact": config.get("security_contact", ""),
            "policies": [n for n in POLICIES if os.path.exists(os.path.join(ROOT, "policies", n + ".md"))]}


POLICIES = ["security", "usage", "privacy"]


def policies(site):
    # The policies of the registry, policies/<name>.md: copied to pages with the names of this registry in place of
    # {{registry}}, {{owner}}, {{repository}}, {{contact}} and {{security}}.
    config = CONFIG.get("site", {})
    repository = f"{FORGE}/{ORG}/{REGISTRY}"
    issues = f"the issues of [{ORG}/{REGISTRY}]({repository}/issues)"
    contact = config.get("contact", "")
    contact = f"[{contact}](mailto:{contact})" if "@" in contact else (contact or issues)
    security = config.get("security_contact", "")
    # Without an address, a way that works: an issue that says nothing of the problem, to get a private channel.
    security = (f"[{security}](mailto:{security})" if "@" in security else security) or (
        f"a maintainer, privately. This registry has no address for it yet: open an issue of "
        f"[{ORG}/{REGISTRY}]({repository}/issues) titled `security`, with no details, and ask for a private channel")
    values = {"registry": CONFIG.get("site", {}).get("title") or CONFIG["registry"]["name"],
              "owner": config.get("owner", {}).get("name") or f"the maintainers of {ORG}/{REGISTRY}",
              "repository": f"[{ORG}/{REGISTRY}]({repository})", "contact": contact, "security": security}
    for name in POLICIES:
        path = os.path.join(ROOT, "policies", name + ".md")
        if not os.path.exists(path):
            continue
        text = re.sub(r"\{\{(\w+)\}\}", lambda m: values.get(m[1], m[0]), open(path, encoding="utf-8").read())
        os.makedirs(os.path.join(site, "policies"), exist_ok=True)
        with open(os.path.join(site, "policies", name + ".md"), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)


def readme_entry(package, version):
    # Where the page reads the README of a version: none when the version has none, or one too big to show (the page
    # links the repository). A version published before this was kept has no "readme", and the page tries.
    links = readme_links(package["repository"], package.get("directory", ""), version["commit"])
    state = version.get("readme")
    if state in ("none", "large"):
        links["readme_url"] = ""
    return {**links, "readme_large": state == "large"}


def readme_text(name, version, entry):
    # The README of the latest version: the one this run published, or the text from the repository.
    new = NEW_READMES.get(name)
    if new and new[0] == version:
        return new[1] if new[1] is not None and len(new[1]) <= README_MAX else None
    url = entry["readme_raw"] + "README.md"
    try:
        return fetch(url, README_MAX, PLAIN)  # without the token: a README is public, or not shown
    except TooBig:
        return None  # too big to show: the page links the repository
    except (urllib.error.URLError, OSError):
        return None  # cannot be read now: the page reads it through /forge/, the next index tries again


def latest_readme(site, name, version, latest, entry):
    # The latest version reads its README from pages, the same host: the text only, the links stay relative to
    # readme_raw and readme_page, the repository at the commit. readme/<name>.json says the version and commit of
    # readme/<name>.md: a pages written by a run that read an older pages (a round that published nothing, next to
    # a request that published) holds an older README, and the next index sees it and reads the right one.
    path = os.path.join(site, "readme", *name.split("/"))
    mark = {"version": version, "commit": latest["commit"]}
    if latest.get("readme") in ("none", "large"):
        remove(path + ".md", path + ".json")  # kept from an older latest version: never shown for this one
        return
    kept = json.load(open(path + ".json", encoding="utf-8")) if os.path.exists(path + ".json") else None
    if kept != mark:
        remove(path + ".md", path + ".json")
        text = readme_text(name, version, entry)
        if text is not None:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".md", "wb") as f:
                f.write(text)
            with open(path + ".json", "w", encoding="utf-8", newline="\n") as f:
                json.dump(mark, f)
    if os.path.exists(path + ".md"):
        entry["readme_url"] = f"{PAGES}/readme/{name}.md"


def remove(*paths):
    for path in paths:
        if os.path.exists(path):
            os.remove(path)


def latest_version(versions):
    # The version a project takes by default: the highest stable one not yanked, else the highest not yanked, else
    # the highest, by SemVer precedence.
    ordered = sorted(versions, key=version_key, reverse=True)
    live = [v for v in ordered if not versions[v].get("yanked")]
    return ([v for v in live if not prerelease(v)] or live or ordered)[0]


def repository_owner(package):
    # The owner shown for a package: the owner of its repository, from its address (the round keeps it the address
    # of the repository with the id), never the account that opened the register.
    return package["repository"].rstrip("/").split("/")[-2]


def index_registered(site, name, package, owner):
    # index/<name>.json of a name registered with no version yet: its page says so, and it is not in search.json.
    doc = {"format": 1, "name": name, "description": "", "license": "", "repository": package["repository"],
           "directory": package.get("directory", ""), "keywords": [], "homepage": "", "documentation": "",
           "issues": "", "company": None, "authors": [], "dev_dependencies": [], "dependencies": [],
           "c_dependencies": [], "used_by": [], "owners": [owner(repository_owner(package))],
           "deprecated": package.get("deprecated"), "versions": [], "downloads": 0}
    path = os.path.join(site, "index", *name.split("/")) + ".json"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="\n") as f:
        json.dump(doc, f, indent=1, allow_nan=False)


def index_package(site, name, package, versions, counts, used_by, owner):
    # The file index/<name>.json of a package, and its line of search.json.
    ordered = sorted(versions, key=version_key, reverse=True)
    latest = versions[ordered[0]]
    entries = []
    for v in reversed(ordered):  # oldest first, as the page reads them
        d = versions[v]
        entries.append({
            "version": v, "date": d.get("date", ""), "tag": d["tag"], "commit": d["commit"], "hash": d["hash"],
            "archive": {"url": d["archive"], "sha256": d["archive_sha256"], "size": d["size"]},
            "yanked": bool(d.get("yanked")), "maola_version": d["maola_version"],
            "repository": d.get("repository", ""),
            # The targets the package declares, [] for all; maola check on them does not run in this test.
            "targets": d.get("targets", []),
            "tools": [dict(zip(("command", "type"), t.split(" "))) for t in d.get("tools", [])],
            "source_generators": d.get("source_generators", []),
            "analyzers": d.get("analyzers", []),
            "downloads": counts.get((name, v), 0),
            **readme_entry(package, d),
        })
    latest_readme(site, name, ordered[0], latest, entries[-1])
    total = sum(e["downloads"] for e in entries)
    doc = {"format": 1, "name": name, "description": latest["description"], "license": latest["license"],
           "repository": package["repository"], "directory": package.get("directory", ""),
           "keywords": latest["keywords"],
           "homepage": latest.get("homepage", ""), "documentation": latest.get("documentation", ""),
           "issues": latest.get("issues", ""),
           "company": dict(zip(("name", "url"), latest["company"])) if latest.get("company") else None,
           "authors": latest.get("authors", []),
           "dev_dependencies": [{"name": dep.split(" ")[0], "req": dep.split(" ")[1] if " " in dep else ""}
                                for dep in latest.get("dev_dependencies", [])],
           "dependencies": [{"name": dep.split(" ")[0], "req": dep.split(" ")[1] if " " in dep else ""}
                            for dep in latest.get("dependencies", [])],
           "c_dependencies": [dict(zip(("name", "version", "license"), line.split(" ", 2)))
                              for line in latest.get("c_dependencies", [])],
           "used_by": used_by, "owners": [owner(repository_owner(package))],
           "deprecated": package.get("deprecated"), "versions": entries, "downloads": total}
    path = os.path.join(site, "index", *name.split("/")) + ".json"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="\n") as f:
        json.dump(doc, f, indent=1, allow_nan=False)
    dates = [versions[v].get("date", "") for v in ordered]
    return {"name": name, "description": latest["description"], "keywords": latest["keywords"],
            "version": ordered[0], "license": latest["license"], "updated": dates[0],
            "created": dates[-1], "used_by": len(used_by), "versions": len(ordered),
            "downloads": total,
            "gives": [k for k in ("tools", "source_generators", "analyzers") if latest.get(k)]}


def index():
    counts = downloads()
    site = tempfile.mkdtemp()
    old_pages = branch("pages")
    owner, owner_cache = owners(old_pages)
    # The READMEs kept from the last pages, each with its version: latest_readme replaces the ones that are not of
    # the latest version.
    if os.path.isdir(os.path.join(old_pages, "readme")):
        shutil.copytree(os.path.join(old_pages, "readme"), os.path.join(site, "readme"))
    stats_branch = branch("stats")
    for here, _, files in os.walk(stats_branch):
        if ".git" in here.split(os.sep):
            continue
        for file in files:
            if file.endswith(".json"):
                target = os.path.join(site, "downloads", os.path.relpath(os.path.join(here, file), stats_branch))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copyfile(os.path.join(here, file), target)
    search = []
    packages = {}
    waiting = {}  # registered, no version yet
    for name in registered():
        try:
            package = read_toml(os.path.join(package_dir(name), "package.toml"))
            versions = read_toml(os.path.join(package_dir(name), "versions.toml")).get("versions", {})
        except Exception as error:
            ERRORS.append(f"{name}: not in the index, its files cannot be read: {failure(error)}")
            continue
        if versions:
            packages[name] = (package, versions)
        else:
            waiting[name] = package
    # The READMEs of a package that is no longer registered, or has no version, go: only the latest of each package
    # with a version stays.
    for here, _, files in os.walk(os.path.join(site, "readme")):
        for file in files:
            stem = os.path.relpath(os.path.join(here, file), os.path.join(site, "readme")).replace(os.sep, "/")
            if stem.rsplit(".", 1)[0] not in packages:
                os.remove(os.path.join(here, file))
    # Used by: the packages whose latest version depends on it, not any version of them.
    used_by = {name: sorted(other for other, (_, vs) in packages.items() if other != name and any(
        dep.split(" ")[0] == name for dep in vs[latest_version(vs)].get("dependencies", []))) for name in packages}
    for name, (package, versions) in packages.items():
        # A package that cannot be written stops only itself: the others and the site go on.
        try:
            search.append(index_package(site, name, package, versions, counts, used_by[name], owner))
        except Exception as error:
            ERRORS.append(f"{name}: not in the index: {failure(error)}")
    for name, package in waiting.items():
        try:
            index_registered(site, name, package, owner)
        except Exception as error:
            ERRORS.append(f"{name}: not in the index: {failure(error)}")
    pages = PAGES
    with open(os.path.join(site, "config.json"), "w", newline="\n") as f:
        json.dump({"format": 1, "name": CONFIG["registry"]["name"], "index": pages + "/index/", "search": pages + "/search.json",
                   # For the site: where the registry lives, and [site] of zerla.toml.
                   "registry": {"repository": f"{FORGE}/{ORG}/{REGISTRY}", "path": f"{ORG}/{REGISTRY}",
                                "issues": f"{FORGE}/{ORG}/{REGISTRY}/issues/new", "official": OFFICIAL,
                                "pages": pages},
                   # [use] of zerla.toml: the commands, with their placeholders; the site fills them.
                   "use": {"commands": use_commands()},
                   # [registry] language and [manifest] of zerla.toml: what the site names, and the fields it shows.
                   "language": language(), "manifest": manifest_summary(),
                   "site": site_config(site), "zerla": zerla_version()}, f, indent=1)
    with open(os.path.join(site, "search.json"), "w", newline="\n") as f:
        # registered: the names with no version yet, out of the search; the page of each says so.
        json.dump({"format": 1, "packages": search, "registered": sorted(waiting)}, f, indent=1, allow_nan=False)
    with open(os.path.join(site, "owners.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(owner_cache, f, indent=1, sort_keys=True)
    # The page of Zerla, from site/ of the registry: it reads only the JSON written here.
    shutil.copytree(os.path.join(ROOT, "site"), site, dirs_exist_ok=True)
    policies(site)
    head = git("rev-parse", "HEAD")
    if newer_pages(old_pages, head):
        print("pages was written from a newer main: it stays")
        return
    git("init", "-q", "-b", "pages", cwd=site)
    git("add", ".", cwd=site)
    # The commit of main the pages is written from, read by the next index and by a request (pages_stale).
    git("-c", "user.name=zerla-bot", "-c", "user.email=zerla-bot@localhost", "commit", "-q", "-m",
        f"The index of main {head}", cwd=site)
    push_pages(site, head, pages_commit(old_pages))


def pages_commit(folder):
    # The commit of pages the checkout holds, "" when pages did not exist.
    found = subprocess.run(["git", "rev-parse", "-q", "--verify", "HEAD"], cwd=folder, capture_output=True, text=True,
                           timeout=GIT_TIMEOUT)
    return found.stdout.strip() if found.returncode == 0 else ""


def push_pages(site, head, lease):
    # pages has no history: the push replaces it, but only when pages is still the commit this run read (lease). Two
    # runs that write the site together: the second is rejected, reads pages again and, when it is written from a
    # main that holds this one, stops quietly; else pages is from an older main, and this site goes over it. Three
    # tries, then the job fails and the next request or round writes it.
    url = f"{FORGE}/{ORG}/{REGISTRY}.git"
    for attempt in range(3):
        push = subprocess.run(["git", "push", "-q", f"--force-with-lease=refs/heads/pages:{lease}", url, "pages"],
                              cwd=site, capture_output=True, timeout=GIT_TIMEOUT)
        if push.returncode == 0:
            return
        fetched = subprocess.run(["git", "fetch", "-q", "--depth", "1", url, "refs/heads/pages"], cwd=site,
                                 capture_output=True, timeout=GIT_TIMEOUT).returncode == 0
        lease = git("rev-parse", "FETCH_HEAD", cwd=site) if fetched else ""
        built = built_from(git("log", "-1", "--format=%B", "FETCH_HEAD", cwd=site)) if fetched else ""
        subprocess.run(["git", "fetch", "-q", "origin", "main"], cwd=ROOT, capture_output=True, timeout=GIT_TIMEOUT)
        if built and subprocess.run(["git", "merge-base", "--is-ancestor", head, built], cwd=ROOT,
                                    capture_output=True, timeout=GIT_TIMEOUT).returncode == 0:
            print("pages was written meanwhile from a main that holds this one: it stays")
            return
    why = failure(subprocess.CalledProcessError(push.returncode, ["git", "push"], stderr=push.stderr))
    raise RuntimeError(f"pages moved 3 times while the bot wrote it: {why}")


def built_from(message):
    found = re.search(r"The index of main ([0-9a-f]{40})", message or "")
    return found[1] if found else ""


def newer_pages(old_pages, head):
    # pages was written from a main that holds this one and more: a run that started before (a round, the stats)
    # does not put an older site over it. A main rewritten by hand is not newer: the site is written again.
    subprocess.run(["git", "fetch", "-q", "origin", "main"], cwd=ROOT, capture_output=True, timeout=GIT_TIMEOUT)
    message = subprocess.run(["git", "log", "-1", "--format=%B"], cwd=old_pages, capture_output=True, text=True,
                             timeout=GIT_TIMEOUT).stdout
    built = built_from(message)
    return bool(built) and built != head and subprocess.run(
        ["git", "merge-base", "--is-ancestor", head, built], cwd=ROOT, capture_output=True,
        timeout=GIT_TIMEOUT).returncode == 0


def open_pulls():
    # The first page of the open pull requests: the bot looks only for the branch of its update.
    return f"/repos/{ORG}/{REGISTRY}/pulls?state=open&" + ("per_page=100" if GITHUB else "limit=50")


def update():
    # A new version of Zerla for this registry (docs/update.md): the tags of [update] from, the newest not merged yet
    # becomes a branch zerla-<tag> with the merge, and a pull request with what changes from CHANGELOG.md. A conflict is
    # an issue for a maintainer; the bot never merges into main by itself.
    source = CONFIG.get("update", {}).get("from", "https://github.com/maola-lang/zerla")
    git("fetch", "-q", "--no-tags", source, "+refs/tags/v*:refs/tags/zerla/v*")
    tags = sorted((t[len("zerla/"):] for t in git("tag", "-l", "zerla/v*").splitlines() if SEMVER.fullmatch(t[len("zerla/v"):])),
                  key=lambda t: version_key(t[1:]))
    if not tags:
        print(f"no version of Zerla at {source}")
        return
    latest = tags[-1]

    def merged(tag):
        return subprocess.run(["git", "merge-base", "--is-ancestor", f"zerla/{tag}", "HEAD"], cwd=ROOT).returncode == 0

    if merged(latest):
        print(f"Zerla {latest}: up to date")
        return
    current = next((t for t in reversed(tags) if merged(t)), None)
    if current is None:
        raise SystemExit("this registry has no version of Zerla in its history: the first merge is by hand (docs/update.md)")
    branch = f"zerla-{latest}"
    if any(p["head"]["ref"] == branch for p in api("GET", open_pulls()) or []):
        print(f"Zerla {latest}: the pull request is already open")
        return
    bot = ["-c", "user.name=zerla-bot", "-c", "user.email=zerla-bot@localhost"]
    git("checkout", "-q", "-B", branch)
    git("config", "merge.ours.driver", "true")
    attributes = os.path.join(ROOT, ".gitattributes")
    if "README.md merge=ours" not in (open(attributes).read() if os.path.exists(attributes) else ""):
        with open(attributes, "a", newline="\n") as f:
            f.write("README.md merge=ours\n")
        git("add", ".gitattributes")
        git(*bot, "commit", "-q", "-m", "Keep the README of the registry in a merge of zerla")
    if subprocess.run(["git", *bot, "merge", "-q", "--no-edit", "-m", f"Zerla {latest}", f"zerla/{latest}"],
                      cwd=ROOT, capture_output=True).returncode != 0:
        files = git("diff", "--name-only", "--diff-filter=U").splitlines()
        git("merge", "--abort")
        title = f"Zerla {latest}: the merge conflicts"
        if not any(i["title"] == title for i in issue_list("open")):
            api("POST", f"/repos/{ORG}/{REGISTRY}/issues", {"title": title, "body":
                f"Merging Zerla {latest} conflicts in:\n\n" + "\n".join(f"- `{f}`" for f in files) +
                "\n\nMerge it by hand: docs/update.md."})
        print(title)
        return
    git("push", "-q", "-f", f"{FORGE}/{ORG}/{REGISTRY}.git", branch)
    # What changes: the sections of CHANGELOG.md newer than the version of this registry.
    changelog = git("show", f"zerla/{latest}:CHANGELOG.md")
    sections = []
    for part in changelog.split("\n## ")[1:]:
        head = part.split("\n")[0].strip()
        if head.startswith("v") and SEMVER.fullmatch(head[1:]) and version_key(head[1:]) > version_key(current[1:]):
            sections.append("## " + part.strip())
    body = (f"Zerla {current} to {latest}, from {source}.\n\n" + "\n\n".join(sections) +
            "\n\nMerging it changes `tools/` and `site/`: `scan.yml` writes the site again.")
    try:
        api("POST", f"/repos/{ORG}/{REGISTRY}/pulls", {"head": branch, "base": "main", "title": f"Zerla {latest}",
                                                        "body": body})
    except HostError:
        # Two runs of update together (Forgejo runs them in parallel): the other opened it, and the host refuses a
        # second pull request of the same branch. Any other refusal stays an error.
        if any(p["head"]["ref"] == branch for p in api("GET", open_pulls()) or []):
            print(f"Zerla {latest}: the pull request was opened by another run")
            return
        raise
    print(f"Zerla {latest}: pull request opened")


def prove(name, repository):
    # Who may take a name (proposal, .4): a name under the host of the registry is an account of it
    # (<host>/<account>/...); a name under a domain is of the accounts zerla.toml trusts for it, or of the
    # repositories the domain lists in https://<domain>/.well-known/maola or in the TXT record _maola.<domain>: one
    # prefix per line or per string, "github.com/Corsinvest/". Owners compare without case, as the hosts do.
    domain = name.split("/")[0]
    account = repository.split("/")[-2].lower()
    bare = re.sub(r"^[a-z]+://", "", repository).lower() + "/"
    if name.startswith(HOST + "/"):
        segment = name[len(HOST) + 1:].split("/")[0]
        if segment == account:
            return
        raise Refused(f"{name} is a name of the account {segment}, the repository is of {account}")
    trusted = CONFIG.get("owners", {}).get(domain)
    if trusted is not None:
        if account in (t.lower() for t in trusted):
            return
        raise Refused(f"{domain} belongs to {', '.join(trusted)} in this registry, not to {account}")
    # A domain of [owners] may be inside a network: a company writes its own. Any other is read from the internet only.
    if ("." + domain).endswith(INSIDE):
        raise Refused(f"{domain} is a name inside a network ({', '.join(INSIDE)}): the bot reads it only when "
                      f"[owners] of zerla.toml lists it")
    address = public_address(domain)
    listed = []
    try:
        if address:
            listed += well_known(domain, address).decode(errors="replace").splitlines()
    except TooBig:
        raise Refused(f"https://{domain}/.well-known/maola is over 64 KB: it lists prefixes, one per line")
    except Exception:
        pass
    try:
        query = urllib.request.Request(f"https://cloudflare-dns.com/dns-query?name=_maola.{domain}&type=TXT",
                                       headers={"Accept": "application/dns-json"})
        for answer in json.loads(fetch(query, PROOF_MAX, PLAIN)).get("Answer", []):
            listed += re.findall(r'"([^"]*)"', answer.get("data", ""))
    except Exception:
        pass
    prefixes = [re.sub(r"^[a-z]+://", "", p.strip().lower()) for p in listed if p.strip()]
    if not any(bare.startswith(p if p.endswith("/") else p + "/") for p in prefixes):
        raise Refused(f"{domain} does not list {repository}: write its prefix in https://{domain}/.well-known/maola "
                      f"or in the TXT record _maola.{domain}")


# The suffixes of names that lead inside a network, never to a site of the internet.
INSIDE = (".internal", ".local", ".localhost", ".lan", ".home.arpa")


def public_address(domain):
    # The address the bot connects to for the domain, or None when it has none (a TXT record still proves it). Every
    # address of the domain is of the public internet, or the name is refused: a register issue never makes the bot
    # read a machine inside the network of its runner (a metadata service, a router).
    try:
        found = in_time(lambda: socket.getaddrinfo(domain, 443, type=socket.SOCK_STREAM))
    except OSError:
        return None
    addresses = []
    for *_, sockaddr in found:
        ip = ipaddress.ip_address(sockaddr[0].split("%")[0])
        if ip.version == 6 and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if not ip.is_global or ip.is_multicast:
            raise Refused(f"{domain} has the address {ip}, not of the public internet: the bot reads only public "
                          f"addresses")
        addresses.append(ip)
    addresses.sort(key=lambda ip: ip.version)  # IPv4 first: a runner may have no IPv6
    return str(addresses[0]) if addresses else None


class Pinned(http.client.HTTPSConnection):
    # HTTPS to an address checked before: the name goes only to the certificate check and the Host header, so a DNS
    # that answers with another address the second time (rebinding) is never asked again.
    def __init__(self, domain, address):
        self.tls = ssl.create_default_context()
        super().__init__(domain, 443, timeout=TIMEOUT, context=self.tls)
        self.address = address

    def connect(self):
        sock = socket.create_connection((self.address, 443), self.timeout)
        self.sock = self.tls.wrap_socket(sock, server_hostname=self.host)


def well_known(domain, address):
    # https://<domain>/.well-known/maola, from the address checked. No redirect is followed: a domain lists its
    # prefixes at its own address.
    def work():
        connection = Pinned(domain, address)
        try:
            connection.request("GET", "/.well-known/maola")
            response = connection.getresponse()
            return read_capped(response, PROOF_MAX) if response.status == 200 else b""
        finally:
            connection.close()
    return in_time(work)


WRITE = ("write", "admin", "owner")


def team_writes(team):
    # A team writes to the code with its permission, or, on newer hosts, with the unit of the code.
    return team.get("permission") in WRITE or (team.get("units_map") or {}).get("repo.code") in WRITE


def in_team(team, user):
    try:
        return api("GET", f"/teams/{team['id']}/members/{user}") is not None
    except HostError as error:
        if error.code != 403:
            raise
        return False  # a team of an organization the bot is not in: not seen, so not trusted


def can_write(user, repository):
    owner, repo = repository.rstrip("/").split("/")[-2:]
    if GITHUB:
        return github_can_write(user, owner, repo, repository)
    try:
        permission = api("GET", f"/repos/{owner}/{repo}/collaborators/{user}/permission")
        return permission is not None and permission.get("permission") in WRITE
    except HostError as error:
        if error.code != 403:
            raise
    # Forgejo and Gitea answer 403 when the bot is not an admin of the repository: then the owner of the repository,
    # or a member of a team of its organization that writes to it. A member of the organization alone may only read.
    if user.lower() == owner.lower():
        return True
    # A repository of a user has no teams: Forgejo and Gitea answer 405 ("repo is not owned by an organization"), and
    # then only its owner writes to it, as far as the bot can see.
    try:
        teams = api("GET", f"/repos/{owner}/{repo}/teams") or []
    except HostError as error:
        if error.code not in (403, 404, 405):
            raise
        teams = []
    if any(team_writes(team) and in_team(team, user) for team in teams):
        return True
    raise Refused(f"{user} is not the owner of {repository} nor in a team that writes to it. A collaborator is seen "
                  f"only when the bot has Admin on the repository: give the bot Admin, or open the request as the owner")


def github_can_write(user, owner, repo, repository):
    # GitHub has no teams to read here: the permission of the user on the repository, admin, write (maintain too),
    # read or none, from the collaborators. GitHub shows it only to a token that writes to the repository: refused
    # (403), or not found, only the owner of the repository is seen to write to it.
    try:
        permission = api("GET", f"/repos/{urllib.parse.quote(owner)}/{urllib.parse.quote(repo)}/collaborators/"
                                f"{urllib.parse.quote(user)}/permission")
        if permission is not None:
            if permission.get("permission") in WRITE or user.lower() == owner.lower():
                return True
            return False
    except HostError as error:
        if error.code not in (401, 403):
            raise
    if user.lower() == owner.lower():
        return True
    raise Refused(f"{user} is not the owner of {repository}, and the bot cannot see who else writes to it: GitHub "
                  f"shows the permission of a collaborator only to an account that writes to the repository. Open "
                  f"the request as the owner, or give the account of the bot Write on the repository")


def fenced(text):
    # An answer quotes what the author wrote: names, paths, maola.toml, its errors. In a fenced block Markdown reads
    # none of it as a link or an @mention, and a fence longer than any run of backticks inside cannot be closed early.
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{text}\n{fence}"


def comment(number, text, close, fence=True, last=False, closed_ok=False):
    # The state of the issue is read again right before the answer: a run of another request may have closed it
    # meanwhile (it published the same version), and then this run says nothing. The same text is never said twice.
    # fence: False for a text of the bot alone, whose mentions must reach the maintainers. last: the text is not
    # said when it is the last comment of the bot, so it may be said again after another. closed_ok: said on a closed
    # issue too (a request closed by its author while it waited).
    found = api("GET", f"/repos/{ORG}/{REGISTRY}/issues/{number}")
    if found and found.get("state") == "closed" and not closed_ok:
        print(f"issue {number} was closed by another run: nothing to say")
        return False
    # Every text of the author an answer quotes (a title, a field of the body, maola.toml, an error of the host) shows
    # a control or invisible character as ?, as visible() does: only the newlines of the answer stay.
    text = "\n".join(visible(line) for line in text.split("\n"))
    body = fenced(text) if fence else text
    said = comments(number)
    if not any(c.get("body") == body for c in (said[-1:] if last else said)):
        mine = api("POST", f"/repos/{ORG}/{REGISTRY}/issues/{number}/comments", {"body": body})
        drop_twin(number, body, mine, last)
    if close and reopened_since(number):
        # Reopened after this run started (its author, while a tag was pushed): the run of that reopen answers it
        # with what main owes it then, and would stop on a closed issue. Left open for it.
        print(f"issue {number} was reopened after this run started: its own run closes it")
    elif close:
        api("PATCH", f"/repos/{ORG}/{REGISTRY}/issues/{number}", {"state": "closed"})
    return True


def reopened_since(number):
    # A reopen of the issue after the start of this run, or after the reopen that started it: a run of the reopen is
    # on its way. The host writes seconds: a reopen in the second this run started counts, the issue stays open, and
    # the run of the reopen closes it. A timeline that cannot be read: no reopen known.
    started = REOPENED.get(str(number))
    try:
        for event in api_list(f"/repos/{ORG}/{REGISTRY}/issues/{number}/timeline"):
            if (event.get("type") == "reopen" or event.get("event") == "reopened") and event.get("created_at"):
                when = moment(event["created_at"])
                if (when > started) if started else (when >= STARTED.replace(microsecond=0)):
                    return True
    except Exception as error:
        print(f"warning: the timeline of issue {number} cannot be read: {failure(error)}", file=sys.stderr)
    return False


def drop_twin(number, body, mine, last):
    # Two runs that answer together both look before either posts, and both post (seen: two comments of one text in
    # the same second). After the post the comments are read again: when the bot has the same text with a lower id,
    # the one just posted goes, so the oldest stays, whatever the order of the runs. last: only the comment of the bot
    # right before this one counts, since that note may be said again after another. A delete refused is logged.
    if not isinstance(mine, dict) or mine.get("id") is None:
        return
    try:
        older = sorted((c for c in comments(number) if c.get("id") is not None and c["id"] < mine["id"]),
                       key=lambda c: c["id"])
        if any(c.get("body") == body for c in (older[-1:] if last else older)):
            api("DELETE", f"/repos/{ORG}/{REGISTRY}/issues/comments/{mine['id']}")
    except Exception as error:
        print(f"warning: a second copy of an answer stays on issue {number}: {failure(error)}", file=sys.stderr)


def registered_by(name):
    # " by #<number>": the request whose Register commit is on main, or "" when main does not say (a register older
    # than v0.3.8, or a commit by hand).
    try:
        subjects = git("log", "origin/main", "-F", f"--grep=Register {name} (#", "--format=%s").splitlines()
    except Exception:
        return ""
    matches = (re.fullmatch(re.escape(f"Register {name} (#") + r"(\d+)\)", s) for s in subjects)
    found = next((m for m in matches if m), None)
    return f" by #{found[1]}" if found else ""


def register(name, official, fields, user, number="", dry=False):
    # dry: every check, nothing written; the package it would register.
    clash = name_clash(name)
    if clash:
        raise Refused(clash)
    repository = fields.get("repository", "")
    if not repository:
        raise Refused("the field `repository:` is missing")
    repository = repository.rstrip("/").removesuffix(".git")
    if not REPOSITORY.fullmatch(repository):
        raise Refused(f"the repository is `{FORGE}/<owner>/<repository>`: this registry reads packages from {FORGE}")
    found = repository_info(repository)
    if found is None:
        raise Refused(f"{repository} does not exist, or the bot cannot read it")
    # Every check runs on the repository as the host knows it: an address that leads to another one after a
    # rename is not the address checked. A difference of case only is the same address.
    address = f"{FORGE}/{found['full_name']}"
    if address.lower() != repository.lower():
        raise Refused(f"{repository} is now {address}: open the request again with that address")
    if official and found["owner"]["login"].lower() != ORG.lower():
        raise Refused(f"{name} is an official name: its repository is under {FORGE}/{ORG}/")
    if not can_write(user, address):
        raise Refused(f"{user} cannot write to {address}")
    if not official:
        prove(name, address)
    directory = fields.get("directory", "").strip("/")
    check_directory(directory, found)
    clash = name_clash(name, found["id"], directory)
    if clash:
        raise Refused(clash)
    # The id binds the name to this repository, not to its address (proposal, section 8.14). The owner of the
    # package is the owner of the repository, not the account that opened the issue (a member of its team).
    package = {"name": name, "repository": address, "repository_id": found["id"], "directory": directory,
               "owner": found["owner"]["login"]}
    if dry:
        return package
    write_package(name, package)
    commit_main(f"Register {name}" + (f" (#{number})" if number else ""), register=package)
    return package


# The folder of a package: it goes into addresses (the README the bot reads, the links of the page), so plain names.
FOLDER = re.compile(r"[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*")


def check_directory(directory, found):
    if not directory:
        return
    if not FOLDER.fullmatch(directory) or bad_path(directory):
        raise Refused(f"the field `directory:` is a folder of the repository, its names of A-Z, a-z, 0-9, ., _ and -, "
                      f"no `.` or `..`: `{directory}` is not")
    owner, repo = found["full_name"].split("/")
    branch_name = found.get("default_branch", "")
    inside = api("GET", f"/repos/{urllib.parse.quote(owner)}/{urllib.parse.quote(repo)}/contents/{url_path(directory)}"
                        f"?ref={urllib.parse.quote(branch_name, safe='')}")
    if not isinstance(inside, list):
        raise Refused(f"`{directory}` is not a folder of {FORGE}/{found['full_name']} on its branch {branch_name}")


def answer(number, name, result, registered_as=None):
    # A request answers only what this run decided, and stays open only when it refused or failed something new:
    # a refusal from before, at the same commit and for the same reason, is listed once when nothing is new, and
    # the request closes. A register says first what it bound, then what happened to the tags.
    lines = ([f"published {p}" for p in result["published"]] + [f"refused {r}" for r in result["refused"]] +
             [f"failed {e}" for e in result["failed"]])
    head = []
    if registered_as:
        directory = registered_as.get("directory", "")
        head = [f"registered {name}: {registered_as['repository']}" + (f" {directory}" if directory else "")]
        if not lines and not result["waiting"] and not result["unreadable"]:
            lines = [f"no new tag {directory + '/' if directory else ''}v<version> to read yet"]
    if result["unreadable"]:
        # The repository cannot be read: the author is told why, and the request waits, labelled, for the round that
        # reads the repository again and publishes or refuses.
        comment(number, "\n".join(head + lines + result["unreadable"] + result["notes"] + [REPOSITORY_WAITING]),
                close=False)
        try:
            set_label(number, WAITING_LABEL, True)
        except Exception as error:
            print(f"warning: the label {WAITING_LABEL} is not on issue {number}: {failure(error)}", file=sys.stderr)
        return
    if result["approval"]:
        # Versions of an owner not in `allow` of [access]: listed, each with its commit, for the maintainers to
        # approve; what this run published or refused is said with them.
        listed = [approval_line(*line.rsplit(" ", 2)) for line in result["approval"]]
        wait_for_approval(number, head + lines + result["notes"] + listed)
        return
    if result["waiting"]:
        # The author learns only that the request goes on by itself: one answer, the label, nothing of archives.
        said = any(WAITING in (c.get("body") or "") for c in comments(number))
        if not said or lines:
            comment(number, "\n".join(head + lines + result["notes"] + ([] if said else [WAITING])), close=False)
        try:
            set_label(number, WAITING_LABEL, True)
        except Exception as error:
            print(f"warning: the label {WAITING_LABEL} is not on issue {number}: {failure(error)}", file=sys.stderr)
        return
    if not lines:
        standing = standing_refusals(name)
        lines = [f"{name}: nothing new"] + (["refused before, until the tag moves:"] + standing if standing else [])
    comment(number, "\n".join(head + lines + result["notes"]), close=not result["refused"] and not result["failed"])
    try:
        set_label(number, WAITING_LABEL, False)
    except Exception as error:
        print(f"warning: the label {WAITING_LABEL} stays on issue {number}: {failure(error)}", file=sys.stderr)


def issue():
    number = os.environ["ISSUE_NUMBER"]
    # A request reopened runs again as a new one: its answer is said again, even when it is the one of before.
    if os.environ.get("ISSUE_ACTION") == "reopened":
        REOPENED[str(number)] = reopened_at(number)
    try:
        request(number)
    finally:
        # On every path, also a refusal or a failure: the site this run may owe to a run before it.
        refresh_pages(number)


def request(number):
    # A request already answered (closed by the run of another request that published its package) has nothing
    # left to say: its own run ends quietly.
    # The title, the body and the author come from the API, as they are now: never from the event, which holds what
    # the issue said when it was opened (an edit before the run is read), and never through the environment, where a
    # NUL byte of the body stops the job before the bot starts. A NUL is dropped.
    found = api("GET", f"/repos/{ORG}/{REGISTRY}/issues/{number}")
    if found is None:
        raise RuntimeError(f"issue {number} cannot be read")
    if found.get("state") == "closed":
        print(f"issue {number} is closed: nothing to do")
        return
    title = (found.get("title") or "").replace("\x00", "").split()
    body = (found.get("body") or "").replace("\x00", "")
    fields = dict(line.split(":", 1) for line in body.splitlines() if ":" in line)
    fields = {k.strip(): v.strip() for k, v in fields.items()}
    user = (found.get("user") or {}).get("login", "")
    # The word of the request in any case: `VERSION <name>` is a request too.
    word = title[0].lower() if title else ""
    if word not in ("register", "version"):
        # Not a request: a report, a yank, a question, a security contact. It is for the maintainers, and the bot
        # says nothing on it.
        print(f"issue {number} is not a request: for the maintainers")
        return
    older = [i for i in open_requests(user) if int(i["number"]) < int(number)]
    if len(older) >= MAX_OPEN_REQUESTS:
        comment(number, f"error: too many open requests: {user} has {len(older)} open requests older than this one, "
                        f"the most is {MAX_OPEN_REQUESTS}. Close the ones you no longer need, then reopen this one",
                close=True)
        return
    try:
        if len(title) != 2:
            raise Refused("the title is `register <name>` or `version <name>`")
        name = title[1]
        official = official_name(name)
        if not valid_name(name):
            raise Refused(f"`{name}` is not a name of the registry: a domain then its parts (`acme.example/db`), or "
                          f"an account of this host then its parts (`{HOST}/<account>/db`); the parts are a-z, 0-9 and _")
        registered_as = None
        # [access]: the approval of the maintainers, read only when this request may need it; the versions it covers
        # may be published by this run.
        approved = None
        if needs_approval("register", name) or needs_approval("versions", name):
            approved = approval_of(number, found.get("labels"))
            if approved:
                for listed, entries in covered(number, approved).items():
                    APPROVED.setdefault(listed, {}).update(entries)
        if word == "register" and registered_by(name) == f" by #{number}" and name in registered():
            pass  # the register that took the name, reopened: it reads the tags as a version request
        elif word == "register":
            access = access_config()
            if access["register"] == "members" and not official and name_owner(name) not in access["allow"]:
                raise Refused(f"only the owners in `allow` of [access] register names in this registry, and "
                              f"{name_owner(name)} is not one: ask the maintainers")
            if needs_approval("register", name) and not approved:
                # The checks first, so a request the bot would refuse is refused now; nothing is written.
                package = register(name, official, fields, user, number, dry=True)
                wait_for_approval(number, register_waits(name, package))
                return
            registered_as = register(name, official, fields, user, number)
        elif name not in registered():
            raise Refused(f"{name} is not registered: open `register {name}` first")
        result = scan(name)
        commit_main(f"Versions of {name}: " + ", ".join(result["published"]) if result["published"]
                    else f"Nothing new for {name}")
        # Another run may have published a version this one failed, after this run committed: its answer is published.
        published_meanwhile(name, result, fetch=True)
        # The versions it says published are the ones main owes it, not the ones this run saw: the versions of its
        # package published on main since the issue was opened, by this run or any other, and not said on it yet.
        try:
            git("fetch", "-q", "origin", "main")
        except Exception:
            pass  # main as this run holds it
        since = moment(found["created_at"]) if found.get("created_at") else STARTED
        directory = (registered_as or registered_packages().get(name) or {}).get("directory", "")
        result["published"] = [line[len("published "):] for line in owed(name, since, said_lines(number), directory)[0]]
        answer(number, name, result, registered_as)
        # The other open requests of the package, and of the packages that waited for it, get what main owes them.
        others = {line.rsplit(" ", 1)[0] for line in result["others"]}
        close_published(result["others"], skip=number, names={name} | others)
    except Refused as reason:
        # A refusal is an answer, not a failure of the bot: the job ends well, and only ERRORS fail it. A register of a
        # name another request took is closed: nothing of it changes by itself.
        taken = word == "register" and re.search(r" is already registered by #\d+$", str(reason)) is not None
        comment(number, f"error: {reason}", close=taken)
    except Exception as error:
        # Not a refusal: the request stays open, and the maintainers read the log of the job.
        comment(number, f"error: the bot failed, the maintainers see it: {failure(error)}", close=False)
        raise


def commit_message(found):
    # The message of the last commit of a branch as the API gives it: Forgejo and Gitea in commit.message, GitHub in
    # commit.commit.message.
    commit = found.get("commit") or {}
    return commit.get("message") or (commit.get("commit") or {}).get("message")


def refresh_pages(number):
    # A request writes the site only when main has changed since pages was written, and no newer request is still to
    # run: that one writes it at its end, so a burst of issues writes the site once, not once each. A request whose
    # run never ends leaves it to the round, every 30 minutes.
    try:
        waiting = [i["number"] for i in open_requests() if int(i["number"]) > int(number) and not i.get("comments")]
        if waiting:
            print(f"the site is written by the run of the newer request {waiting[0]}")
            return
        git("fetch", "-q", "origin", "main")
        git("reset", "-q", "--hard", "origin/main")
        pages = api("GET", f"/repos/{ORG}/{REGISTRY}/branches/pages") or {}
        if built_from(commit_message(pages)) != git("rev-parse", "HEAD"):
            index()
    except Exception as error:
        if timed_out(error):
            # The host did not answer in time, twice: the next request, or the round, writes the site.
            print(f"the site is not written now, the next request or round writes it: {failure(error)}")
            return
        ERRORS.append(f"the site is not written: {failure(error)}")


def finish():
    if ERRORS:
        print("\n".join("error: " + e for e in ERRORS), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    command = sys.argv[1]
    if FATAL:
        # zerla.toml cannot be run with: the round tells the maintainers, every command fails with the problems.
        if command == "scan":
            check_config()
        else:
            config_errors(FATAL)
        finish()
    if command == "issue":
        issue()
    elif command == "scan":
        # zerla.toml first: its problems are errors of the round, and in the issue for the maintainers.
        check_config()
        # Then what a cancelled run or round left: a request not told what main holds for it.
        close_published()
        # The requests the maintainers approved since: they run again ([access]).
        run_approved()
        try:
            registry_readme()
        except Exception as error:
            ERRORS.append(f"the README of the registry is not written: {failure(error)}")
        try:
            repository_fields()
        except Exception as error:
            ERRORS.append(f"the website of the repository is not set: {failure(error)}")
        result = scan(sys.argv[2] if len(sys.argv) > 2 else None)
        published = result["published"]
        print("\n".join(published + result["refused"] + result["unreadable"]))
        commit_main("Versions: " + ", ".join(published)) if published else None
        index()
        # Again at the end: what this round published and refused.
        close_published(published, refused=result["refused"])
    elif command == "stats":
        stats()
        index()
    elif command == "update":
        update()
    elif command == "index":
        index()
    finish()
