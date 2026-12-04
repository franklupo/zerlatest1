# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# Real git repositories for the tests. The objects of a package are written by hand (zlib, sha1): any path git can
# hold, a name Windows refuses, a path that is not UTF-8, a link, a submodule, without a checkout and without one git
# process per file. The registry and its clones are copied from a template made once: a git command costs a tenth of
# a second on Windows.
import hashlib, os, shutil, subprocess, zlib

from . import scratch

ID = ["-c", "user.name=t", "-c", "user.email=t@t"]
# The time of every commit written by hand: the same files give the same commit.
WHEN = b"1700000000 +0000"
ZERLA_TOML = '[registry]\nname = "acme"\npages = "http://pages.test"\n[archives]\n'


def run(args, cwd, data=None):
    return subprocess.run(args, cwd=cwd, input=data, check=True, capture_output=True, timeout=120).stdout


def sh(*args, cwd):
    return run(list(args), cwd).decode("utf-8", "replace").strip()


def posix(path):
    return path.replace(os.sep, "/")


# ---- objects written by hand

def write_object(gitdir, kind, data):
    raw = f"{kind} {len(data)}\0".encode() + data
    sha = hashlib.sha1(raw).hexdigest()
    path = os.path.join(gitdir, "objects", sha[:2], sha[2:])
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(zlib.compress(raw))
    return sha


def _tree(gitdir, node):
    entries = []
    for name, value in node.items():
        if isinstance(value, dict):
            entries.append((name + b"/", b"40000", name, bytes.fromhex(_tree(gitdir, value))))
        else:
            mode, sha = value
            entries.append((name, mode, name, bytes.fromhex(sha)))
    entries.sort(key=lambda e: e[0])
    return write_object(gitdir, "tree", b"".join(mode + b" " + name + b"\0" + sha for _, mode, name, sha in entries))


def write_tree(gitdir, files):
    # files: {path (str or bytes): bytes, or ("link", target bytes), or ("submodule", sha)}; returns the tree id.
    root = {}
    for path, data in files.items():
        raw = path if isinstance(path, bytes) else path.encode("utf-8")
        parts = raw.split(b"/")
        node = root
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        if isinstance(data, tuple) and data[0] == "submodule":
            node[parts[-1]] = (b"160000", data[1])
        elif isinstance(data, tuple):
            node[parts[-1]] = (b"120000", write_object(gitdir, "blob", data[1]))
        else:
            node[parts[-1]] = (b"100644", write_object(gitdir, "blob", data))
    return _tree(gitdir, root)


def write_commit(gitdir, tree, message="t", parent=None):
    head = f"tree {tree}\n" + (f"parent {parent}\n" if parent else "")
    body = head.encode() + b"author t <t@t> " + WHEN + b"\ncommitter t <t@t> " + WHEN + b"\n\n" + message.encode() + b"\n"
    return write_object(gitdir, "commit", body)


def write_tag_object(gitdir, target, kind, name):
    body = (f"object {target}\ntype {kind}\ntag {name}\n").encode() + b"tagger t <t@t> " + WHEN + b"\n\nannotated\n"
    return write_object(gitdir, "tag", body)


def set_ref(gitdir, ref, sha):
    path = os.path.join(gitdir, *ref.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="\n") as f:
        f.write(sha + "\n")


# ---- templates, made once per run

_TEMPLATES = {}


def _template(kind):
    if kind in _TEMPLATES:
        return _TEMPLATES[kind]
    base = scratch("template-")
    if kind == "bare":
        path = os.path.join(base, "bare")
        run(["git", "init", "-q", "--bare", "-b", "main", path], base)
    elif kind == "plain":
        path = os.path.join(base, "plain")
        run(["git", "init", "-q", "-b", "main", path], base)
        # A case-sensitive repository on every system: Doc.md and doc.md are two paths, as on Linux.
        run(["git", "config", "core.ignorecase", "false"], path)
        with open(os.path.join(path, "zerla.toml"), "w", newline="\n") as f:
            f.write(ZERLA_TOML)
    else:  # "registry": a bare origin with zerla.toml on main, and two clones of it
        path = base
        origin = os.path.join(base, "origin")
        run(["git", "init", "-q", "--bare", "-b", "main", origin], base)
        seed = os.path.join(base, "seed")
        run(["git", "clone", "-q", posix(origin), seed], base)
        with open(os.path.join(seed, "zerla.toml"), "w", newline="\n") as f:
            f.write(ZERLA_TOML)
        run(["git", "add", "."], seed)
        run(["git", *ID, "commit", "-q", "-m", "seed"], seed)
        run(["git", "push", "-q", "origin", "HEAD:main"], seed)
        for i in range(2):
            run(["git", "clone", "-q", posix(origin), os.path.join(base, f"clone{i}")], base)
        shutil.rmtree(seed, onerror=_writable)
    for here, dirs, _ in os.walk(path):
        if os.path.basename(here) == "hooks":
            shutil.rmtree(here, onerror=_writable)
            dirs[:] = []
    _TEMPLATES[kind] = path
    return path


def _writable(function, path, _):
    os.chmod(path, 0o666)
    function(path)


def bare_repo():
    target = os.path.join(scratch("bare-"), "repo.git")
    shutil.copytree(_template("bare"), target)
    return target


def plain_repo():
    # A work tree with zerla.toml, not committed, and no origin: the registry of a test that needs no push.
    target = os.path.join(scratch("reg-"), "registry")
    shutil.copytree(_template("plain"), target)
    return target


def bare_with_clones(n):
    # A bare origin with zerla.toml on main, and n clones of it (n at most 2).
    template = _template("registry")
    base = scratch("origin-")
    origin = os.path.join(base, "origin")
    shutil.copytree(os.path.join(template, "origin"), origin)
    clones = []
    for i in range(n):
        clone = os.path.join(base, f"clone{i}")
        shutil.copytree(os.path.join(template, f"clone{i}"), clone)
        config = os.path.join(clone, ".git", "config")
        with open(config, encoding="utf-8") as f:
            text = f.read()
        with open(config, "w", encoding="utf-8", newline="\n") as f:
            f.write(text.replace(posix(os.path.join(template, "origin")), posix(origin)))
        clones.append(clone)
    return posix(origin), clones


def clone_like(clone):
    # Another clone of the same origin, at the same commit: a copy of the folder, cheaper than a clone or a pull.
    target = os.path.join(scratch("clone-"), "clone")
    shutil.copytree(clone, target)
    return target


def copy_world(origin, clones):
    # The origin and its clones copied together, each clone pointing to the new origin: a state built once by a test
    # class, given to each of its tests.
    base = scratch("world-")
    new_origin = posix(os.path.join(base, "origin"))
    shutil.copytree(origin, new_origin)
    found = []
    for i, clone in enumerate(clones):
        target = os.path.join(base, f"clone{i}")
        shutil.copytree(clone, target)
        config = os.path.join(target, ".git", "config")
        with open(config, encoding="utf-8") as f:
            text = f.read()
        with open(config, "w", encoding="utf-8", newline="\n") as f:
            f.write(text.replace(posix(origin), new_origin))
        found.append(target)
    return new_origin, found


# ---- the repository of a package

_OBJECTS = {}


def commit_of(files, message="t"):
    # One commit of the files, in a repository shared by the whole run: (checkout, commit) for pack() and tree().
    if "repo" not in _OBJECTS:
        _OBJECTS["repo"] = plain_repo()
    checkout = _OBJECTS["repo"]
    gitdir = os.path.join(checkout, ".git")
    return checkout, write_commit(gitdir, write_tree(gitdir, files), message)


class PackageRepo:
    # A bare repository of an author, its tags written by hand: tag(name, files) points a tag at a commit of the files.
    def __init__(self):
        self.path = posix(bare_repo())
        self.head = None

    def commit(self, files, message="t"):
        self.head = write_commit(self.path, write_tree(self.path, files), message, self.head)
        set_ref(self.path, "refs/heads/main", self.head)
        return self.head

    def tag(self, name, files=None, commit=None, annotated=False):
        commit = commit or self.commit(files)
        target = write_tag_object(self.path, commit, "commit", name) if annotated else commit
        set_ref(self.path, f"refs/tags/{name}", target)
        return commit

    def tag_object(self, name, kind, files=None, data=b"x"):
        # A tag on a tree or a blob, not on a commit.
        target = write_tree(self.path, files or {"a": b"a"}) if kind == "tree" else write_object(self.path, "blob", data)
        set_ref(self.path, f"refs/tags/{name}", target)


def route(url, path):
    # git reads `url` from the folder `path`: an insteadOf in the environment, as the workflows give the token.
    count = int(os.environ.get("GIT_CONFIG_COUNT") or 0)
    os.environ[f"GIT_CONFIG_KEY_{count}"] = f"url.{posix(path)}.insteadOf"
    os.environ[f"GIT_CONFIG_VALUE_{count}"] = url
    os.environ["GIT_CONFIG_COUNT"] = str(count + 1)


def commit_all(cwd, message, date=None):
    run(["git", "add", "-A"], cwd)
    env = dict(os.environ, **({"GIT_COMMITTER_DATE": date, "GIT_AUTHOR_DATE": date} if date else {}))
    subprocess.run(["git", *ID, "commit", "-q", "-m", message], cwd=cwd, check=True, capture_output=True,
                   timeout=120, env=env)


def push(cwd, ref="HEAD:main"):
    run(["git", "push", "-q", "origin", ref], cwd)
