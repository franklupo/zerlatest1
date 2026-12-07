# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# zerla.toml: what each key of each table may be. problems() lists every problem of a configuration, one line each,
# naming the key and the value; the bot fails its round on them and tells the maintainers, and
# `python tools/registry.py check [path]` prints them before a change of zerla.toml is merged. Standard library only:
# no network, no token, nothing of the host.
import os, re, sys, tomllib, unicodedata

import manifest as manifests

# The characters no page should show: controls (tab too), the format characters of Unicode (the bidi controls, the
# zero width space U+200B, U+FEFF and the others) and the separators of lines and paragraphs. A page that shows such a
# value can show another text than the one read: a name, an address.
HIDDEN = ("Cc", "Cf", "Zl", "Zp")
# The format characters a text needs: the zero width non-joiner and joiner of Persian, of the Indic scripts and of
# the sequences of emoji. They join or part letters, they never turn the text.
JOINERS = {"\u200c", "\u200d"}
# The most characters a refusal names in one field; the others are counted.
MAX_MARKS = 5


def hidden_character(text, allowed=frozenset()):
    # Every distinct character of the text no page should show, as U+XXXX in the order met, at most MAX_MARKS and
    # then how many more; None when there is none. One fix then removes them all.
    found = list(dict.fromkeys(c for c in text if unicodedata.category(c) in HIDDEN and c not in JOINERS
                               and c not in allowed))
    if not found:
        return None
    marks = ", ".join(f"U+{ord(c):04X}" for c in found[:MAX_MARKS])
    return marks + (f" and {len(found) - MAX_MARKS} more" if len(found) > MAX_MARKS else ""), len(found)


def visible(text):
    # A text of the author quoted in an answer, each hidden character a ?: the answer never carries one.
    return "".join("?" if unicodedata.category(c) in HIDDEN else c for c in text)


def shown_value(value):
    # A value of zerla.toml quoted in an error: as Python writes it, at most 80 characters.
    text = repr(value)
    return text if len(text) <= 80 else text[:77] + "..."


# The tables of zerla.toml, and the keys of each.
TABLES = {
    "registry": ("name", "pages", "official", "api", "language", "maintainers"),
    "manifest": manifests.KEYS,
    "packages": ("max_size_mb",),
    "owners": None,  # domains, each a key
    "archives": ("store", "max_packages", "max_size_mb"),
    "site": ("title", "tagline", "heading", "description", "owner", "accent", "logo", "banner", "banner_link", "links",
             "contact", "security_contact"),
    "use": ("commands",),
    "update": ("from",),
    "access": ("register", "versions", "allow"),
}
APIS = ("github", "forgejo", "gitea")
STORES = ("archives", "registry")
# A name of the host: an account, an archive (<name>-archive-001), a repository.
USER_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
REPOSITORY_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
DOMAIN = re.compile(r"[a-z0-9.-]+\.[a-z]+")
OFFICIAL = re.compile(r"[a-z0-9_]+(/[a-z0-9_]+)*/")
ACCENT = re.compile(r"#[0-9A-Fa-f]{3}([0-9A-Fa-f]{3})?")
ADDRESS = re.compile(r"https?://[^\s\x00-\x1f\x7f]+")

# [access]: who registers a name and publishes a version without waiting for the maintainers.
REGISTER = ("open", "approval", "members")
VERSIONS = ("open", "approval")
# An owner of names, as a name writes it: a domain (acme.example), or the host and an account (github.com/anna).
OWNER = re.compile(r"[a-z0-9][a-z0-9.-]*(/[a-z0-9][a-z0-9.-]*)?")
ACCESS_DEFAULT = {"register": "open", "versions": "open", "allow": []}

# [use] commands: the commands that add a package of this registry to a project. Without [use], the command of Maola.
USE_DEFAULT = [{"label": "Maola", "run": "maola deps add {name}"}]
USE_MOST = 10
# The placeholders of a command: the name of the package, a version of it, the site and the name of the registry.
USE_PLACEHOLDERS = ("name", "version", "pages", "registry")
PLACEHOLDER = re.compile(r"\{(" + "|".join(USE_PLACEHOLDERS) + r")\}")

LANGUAGE_DEFAULT = {"name": "Maola", "url": "https://github.com/maola-lang/maola"}


def use_problems(use):
    # What is wrong in [use] of zerla.toml: one line each, nothing when it is right.
    if not isinstance(use, dict):
        return [f"[use] is a table, not {shown_value(use)}"]
    commands = use.get("commands")
    if not isinstance(commands, list) or not commands:
        return [f"`commands` of [use] is a list of 1 to {USE_MOST} tables with `label` and `run`, not "
                f"{shown_value(commands)}"]
    if len(commands) > USE_MOST:
        return [f"`commands` of [use] has {len(commands)} commands, at most {USE_MOST}"]
    problems = []
    names = ", ".join(f"{{{p}}}" for p in USE_PLACEHOLDERS[:-1]) + f" and {{{USE_PLACEHOLDERS[-1]}}}"
    for number, command in enumerate(commands, 1):
        where = f"`commands` {number} of [use]"
        if not isinstance(command, dict):
            problems.append(f"{where} is a table with `label` and `run`, not {shown_value(command)}")
            continue
        other = sorted(set(command) - {"label", "run"})
        if other:
            problems.append(f"{where} has a key other than `label` and `run`: {', '.join(map(visible, other))}")
            continue
        for key in ("label", "run"):
            value = command.get(key)
            if not isinstance(value, str) or not value.strip():
                problems.append(f"`{key}` of {where} is a non-empty text, not {shown_value(value)}")
            elif key == "run" and ("\n" in value or "\r" in value):
                problems.append(f"`{key}` of {where} is one line, not {shown_value(value)}")
            elif mark := hidden_character(value):
                marks, count = mark
                what = "a control or invisible character" if count == 1 else "control or invisible characters"
                problems.append(f"`{key}` of {where} has {what}, {marks}: write it without")
            elif key == "run" and (bad := re.search(r"\{[^{}]*\}|[{}][^{}\s]*", PLACEHOLDER.sub("", value))):
                problems.append(f"`{key}` of {where} has {bad[0]}: the placeholders are {names}")
    return problems


def language_problems(value):
    if not isinstance(value, dict):
        return [f"`language` of [registry] is a table with `name` and `url`, not {shown_value(value)}"]
    problems = []
    other = sorted(set(value) - {"name", "url"})
    if other:
        problems.append(f"`language` of [registry] has a key other than `name` and `url`: {', '.join(map(visible, other))}")
    name = value.get("name")
    if not isinstance(name, str) or not name.strip() or hidden_character(name) or len(name) > 50:
        problems.append(f"`name` of `language` of [registry] is a text of one line, at most 50 characters, not "
                        f"{shown_value(name)}")
    url = value.get("url")
    if (not isinstance(url, str) or not url.startswith("https://") or re.search(r"[\s\x00-\x1f\x7f]", url)
            or len(url) > 300):
        problems.append(f"`url` of `language` of [registry] is an https:// address, not {shown_value(url)}")
    return problems


def maintainers_problems(names):
    # [registry] maintainers: user names of the host, mentioned by the issues for the maintainers.
    if not isinstance(names, list):
        return ["`maintainers` of [registry] is not a list of user names"]
    bad = [n for n in names if not isinstance(n, str) or not USER_NAME.fullmatch(n)]
    if bad:
        return [f"`maintainers` of [registry] has what is not a user name (no @, no space): {', '.join(map(str, bad))}"]
    return []


def access_problems(access):
    # [access]: register open, approval or members; versions open or approval; allow the owners that never wait.
    if not isinstance(access, dict):
        return [f"[access] is a table, not {shown_value(access)}"]
    problems = []
    for key, values in (("register", REGISTER), ("versions", VERSIONS)):
        value = access.get(key, "open")
        if value not in values:
            problems.append(f"`{key}` of [access] is " + ", ".join(f'"{v}"' for v in values[:-1])
                            + f' or "{values[-1]}", not {shown_value(value)}')
    allow = access.get("allow", [])
    if not isinstance(allow, list):
        problems.append(f"`allow` of [access] is a list of owners, not {shown_value(allow)}")
    else:
        for entry in allow:
            if not isinstance(entry, str) or not OWNER.fullmatch(entry):
                problems.append(f"`allow` of [access] has {shown_value(entry)}: an owner is a domain "
                                f"(\"acme.example\") or a host and an account (\"github.com/anna\"), in lower case")
    return problems


def access(config):
    # [access] with its defaults, and its problems. A wrong [access] waits for the maintainers on everything: register
    # and versions "approval", nobody in allow; the bot never opens what it cannot read.
    table = config.get("access", {})
    found = access_problems(table)
    if found:
        return {"register": "approval", "versions": "approval", "allow": []}, found
    return {**ACCESS_DEFAULT, **table, "allow": list(table.get("allow", []))}, []


def text_problem(where, value, address=False, one_line=True):
    if not isinstance(value, str):
        return f"{where} is a text, not {shown_value(value)}"
    if address and value and not ADDRESS.fullmatch(value):
        return f"{where} is an https:// or http:// address, not {shown_value(value)}"
    if one_line and ("\n" in value or "\r" in value):
        return f"{where} is one line, not {shown_value(value)}"
    return None


def positive(where, value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        return f"{where} is a whole number above 0, not {shown_value(value)}"
    return None


def registry_problems(table):
    problems = []
    for key in ("name", "pages"):
        if key not in table:
            problems.append(f"`{key}` of [registry] is required")
    name = table.get("name")
    if name is not None and (not isinstance(name, str) or not REPOSITORY_NAME.fullmatch(name)):
        problems.append(f"`name` of [registry] is a name of a repository (A-Z, a-z, 0-9, ., _ and -), not "
                        f"{shown_value(name)}")
    pages = table.get("pages")
    if pages is not None and (not isinstance(pages, str) or not ADDRESS.fullmatch(pages)):
        problems.append(f"`pages` of [registry] is an https:// or http:// address, not {shown_value(pages)}")
    official = table.get("official", "")
    if not isinstance(official, str) or (official and not OFFICIAL.fullmatch(official)):
        problems.append(f"`official` of [registry] is \"\" or a prefix of names that ends with / (\"maola/pkg/\"), "
                        f"not {shown_value(official)}")
    if "api" in table and table["api"] not in APIS:
        problems.append(f"`api` of [registry] is \"github\", \"forgejo\" or \"gitea\", not {shown_value(table['api'])}")
    if "language" in table:
        problems += language_problems(table["language"])
    problems += maintainers_problems(table.get("maintainers", []))
    return problems


def owners_problems(table):
    problems = []
    for domain, accounts in table.items():
        if not DOMAIN.fullmatch(domain):
            problems.append(f"[owners] has {shown_value(domain)}: a key is a domain in lower case (\"acme.example\")")
        if (not isinstance(accounts, list) or not accounts
                or any(not isinstance(a, str) or not USER_NAME.fullmatch(a) for a in accounts)):
            problems.append(f"`{visible(domain)}` of [owners] is a list of accounts or organizations, not "
                            f"{shown_value(accounts)}")
    return problems


def archives_problems(table):
    problems = []
    if "store" in table and table["store"] not in STORES:
        problems.append(f"`store` of [archives] is \"archives\" or \"registry\", not {shown_value(table['store'])}")
    for key in ("max_packages", "max_size_mb"):
        if key in table and (problem := positive(f"`{key}` of [archives]", table[key])):
            problems.append(problem)
    return problems


def site_problems(table, root):
    problems = []
    for key in ("title", "tagline", "heading", "banner", "contact", "security_contact"):
        if key in table and (problem := text_problem(f"`{key}` of [site]", table[key])):
            problems.append(problem)
    if "description" in table and (problem := text_problem("`description` of [site]", table["description"],
                                                           one_line=False)):
        problems.append(problem)
    if "banner_link" in table and (problem := text_problem("`banner_link` of [site]", table["banner_link"], True)):
        problems.append(problem)
    accent = table.get("accent", "")
    if not isinstance(accent, str) or (accent and not ACCENT.fullmatch(accent)):
        problems.append(f"`accent` of [site] is a color, \"#0b6bcb\", not {shown_value(accent)}")
    logo = table.get("logo", "")
    if not isinstance(logo, str):
        problems.append(f"`logo` of [site] is a file of the registry, not {shown_value(logo)}")
    elif logo:
        parts = logo.replace("\\", "/").split("/")
        if logo.startswith("/") or ".." in parts or ":" in logo:
            problems.append(f"`logo` of [site] is a file inside the registry, not {shown_value(logo)}")
        elif root is not None and not os.path.isfile(os.path.join(root, logo)):
            problems.append(f"`logo` of [site] is {shown_value(logo)}, a file the registry does not have")
    owner = table.get("owner", {})
    if not isinstance(owner, dict) or set(owner) - {"name", "url"}:
        problems.append(f"`owner` of [site] is a table with `name` and `url`, not {shown_value(owner)}")
    else:
        for key in ("name", "url"):
            if key in owner and (problem := text_problem(f"`{key}` of `owner` of [site]", owner[key], key == "url")):
                problems.append(problem)
    links = table.get("links", [])
    if not isinstance(links, list):
        problems.append(f"`links` of [site] is a list of tables with `text` and `url`, not {shown_value(links)}")
    else:
        for number, link in enumerate(links, 1):
            if not isinstance(link, dict) or set(link) != {"text", "url"}:
                problems.append(f"`links` {number} of [site] is a table with `text` and `url`, not {shown_value(link)}")
                continue
            for key in ("text", "url"):
                if problem := text_problem(f"`{key}` of `links` {number} of [site]", link[key], key == "url"):
                    problems.append(problem)
    return problems


def problems(config, root=None):
    # Every problem of a zerla.toml read as a table, one line each with the key and the value; [] when it is right.
    # root: the folder of the registry, to find the logo of [site]; None does not look.
    found = []
    other = sorted(set(config) - set(TABLES))
    if other:
        found.append(f"the tables are {', '.join(f'[{t}]' for t in TABLES)}, not "
                     f"{', '.join(f'[{visible(t)}]' for t in other)}")
    if "registry" not in config:
        found.append("[registry] is required, with `name` and `pages`")
    for table, keys in TABLES.items():
        if table not in config:
            continue
        value = config[table]
        if not isinstance(value, dict):
            found.append(f"[{table}] is a table, not {shown_value(value)}")
            continue
        if keys is not None and table not in ("manifest", "use", "access"):
            extra = sorted(set(value) - set(keys))
            if extra:
                found.append(f"[{table}] has a key other than {', '.join(f'`{k}`' for k in keys)}: "
                             f"{', '.join(map(visible, extra))}")
        if table == "registry":
            found += registry_problems(value)
        elif table == "manifest":
            found += manifests.config(value)[1]
        elif table == "packages" and "max_size_mb" in value:
            if problem := positive("`max_size_mb` of [packages]", value["max_size_mb"]):
                found.append(problem)
        elif table == "owners":
            found += owners_problems(value)
        elif table == "archives":
            found += archives_problems(value)
        elif table == "site":
            found += site_problems(value, root)
        elif table == "use":
            found += use_problems(value)
        elif table == "update" and "from" in value:
            if problem := text_problem("`from` of [update]", value["from"]):
                found.append(problem)
        elif table == "access":
            extra = sorted(set(value) - set(keys))
            if extra:
                found.append(f"[access] has a key other than {', '.join(f'`{k}`' for k in keys)}: "
                             f"{', '.join(map(visible, extra))}")
            found += access_problems(value)
    return found


def fatal(config):
    # The problems the bot cannot run with: [registry] without a right name or pages, an unknown api or store. With
    # any of them the round tells the maintainers and fails, and nothing else runs.
    registry = config.get("registry")
    if not isinstance(registry, dict):
        return ["[registry] is required, with `name` and `pages`"]
    found = [p for p in registry_problems(registry)
             if p.startswith(("`name` of [registry]", "`pages` of [registry]", "`api` of [registry]"))]
    archives = config.get("archives", {})
    if not isinstance(archives, dict):
        found.append(f"[archives] is a table, not {shown_value(archives)}")
    elif "store" in archives and archives["store"] not in STORES:
        found += [p for p in archives_problems(archives) if p.startswith("`store`")]
    return found


def standing(config, repository):
    # What the bot stands on when fatal() found problems: the keys it can read, a default for the others, so the
    # round can still open the issue for the maintainers.
    registry = config.get("registry") if isinstance(config.get("registry"), dict) else {}
    name, pages = registry.get("name"), registry.get("pages")
    registry = {**registry,
                "name": name if isinstance(name, str) and REPOSITORY_NAME.fullmatch(name) else repository,
                "pages": pages if isinstance(pages, str) and ADDRESS.fullmatch(pages) else "https://invalid.example"}
    if registry.get("api") not in APIS:
        registry.pop("api", None)
    archives = config.get("archives") if isinstance(config.get("archives"), dict) else {}
    if archives.get("store") not in STORES:
        archives = {k: v for k, v in archives.items() if k != "store"}
    return {**config, "registry": registry, "archives": archives}


def check(path="zerla.toml"):
    # `python tools/registry.py check [path]`: every problem of the file, one line each; 1 when there is one.
    try:
        with open(path, "rb") as f:
            config = tomllib.load(f)
    except OSError as error:
        print(f"{path}: cannot be read: {error.strerror or error}")
        return 1
    except tomllib.TOMLDecodeError as error:
        print(f"{path}: not TOML: {error}")
        return 1
    found = problems(config, os.path.dirname(os.path.abspath(path)))
    for problem in found:
        print(f"{path}: {visible(problem)}")
    if not found:
        print(f"{path}: no problem")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(check(*sys.argv[1:2]))
