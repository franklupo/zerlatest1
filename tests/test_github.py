# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The bot on GitHub (v0.3.12): every path of the API it uses on the GitHub flavour of the fake host, the two places
# of the zips (store = "registry" and "archives"), a registry of a user account, the wait on a rate limit, the
# workflows; and the calls on Forgejo as they were.
import io, os, urllib.error, zipfile

from support import REPO
from support.bot import BotTest, FakeHost, load
from support.gitkit import plain_repo
from support.host import GITHUB, GITHUB_API

FILES = {"maola.toml": b"[package]\n", "a.maola": b"y" * 100}


def zipped(files, level=6):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED, compresslevel=level) as z:
        for p, d in files.items():
            z.writestr("top/" + p, d)
    return b.getvalue()


def workflow(name):
    with open(os.path.join(REPO, ".github", "workflows", name + ".yml"), encoding="utf-8") as f:
        return f.read()


class GitHubTest(BotTest):
    STORE = None
    OWNER_KIND = "org"

    def setUp(self):
        super().setUp()
        self.r, _ = self.registry(forge=GITHUB)
        if self.STORE:
            self.r.STORE = self.STORE
        self.r.CONFIG["archives"] = {"max_packages": 10, "max_size_mb": 100}
        self.host = FakeHost(github=True, owner_kind=self.OWNER_KIND).install(self.r)
        self.hash = self.r.content_hash(FILES)
        self.data = zipped(FILES)

    def calls(self, method=None):
        return [p for m, p in self.host.log if method in (None, m)]

    def publish(self, name="x.dev/a", version="1.0.0", data=None, files_hash=None, **package):
        return self.r.upload(name, version, {"_data": data or self.data, "_hash": files_hash or self.hash, **package})


class Host(GitHubTest):
    def test_the_host_and_its_addresses(self):
        self.assertTrue(self.r.GITHUB)
        self.assertEqual((self.r.API, self.r.UPLOADS), (GITHUB_API, "https://uploads.github.com"))
        self.assertEqual(self.r.STORE, "registry", "the default on GitHub")

    def test_enterprise_hosts(self):
        cloud = load(plain_repo(), forge="https://acme.ghe.com")
        self.assertEqual((cloud.GITHUB, cloud.API), (True, "https://api.acme.ghe.com"))
        root = plain_repo()
        with open(os.path.join(root, "zerla.toml"), "a", newline="\n") as f:
            f.write("")
        server = load(root, forge="https://git.acme.example")
        self.assertFalse(server.GITHUB, "an address of its own says nothing: Forgejo, unless zerla.toml says github")
        with open(os.path.join(root, "zerla.toml"), encoding="utf-8") as f:
            text = f.read()
        with open(os.path.join(root, "zerla.toml"), "w", newline="\n") as f:
            f.write(text.replace('[registry]\n', '[registry]\napi = "github"\n'))
        server = load(root, forge="https://git.acme.example")
        self.assertEqual((server.GITHUB, server.API, server.UPLOADS),
                         (True, "https://git.acme.example/api/v3", "https://git.acme.example/api/uploads"))

    def test_a_bad_api_or_store_stops_the_bot(self):
        for line, word in (('api = "gitlab"', "`api`"), ('store = "s3"', "`store`")):
            with self.subTest(line):
                root = plain_repo()
                with open(os.path.join(root, "zerla.toml"), encoding="utf-8") as f:
                    text = f.read()
                table = "[archives]\n" if "store" in line else "[registry]\n"
                with open(os.path.join(root, "zerla.toml"), "w", newline="\n") as f:
                    f.write(text.replace(table, table + line + "\n"))
                # v0.3.16: the bot loads on what it can read, and stops in __main__ after the round told the
                # maintainers (check_config): FATAL names the key.
                r = load(root, forge=GITHUB)
                self.assertTrue(any(word in p for p in r.FATAL), r.FATAL)
                self.assertEqual((r.API_KIND, r.STORE), ("github", "registry"), "the default of the host")

    def test_the_headers_of_a_call(self):
        seen = []

        def fetch(request, most, opener=None):
            seen.append(request)
            return b'{"login": "bot"}'
        self.r.fetch = fetch
        self.r.api("GET", "/user")
        request = seen[0]
        self.assertEqual(request.full_url, "https://api.github.com/user")
        self.assertEqual(request.get_header("Authorization"), "Bearer SECRET-TOKEN")
        self.assertEqual(request.get_header("Accept"), "application/vnd.github+json")
        self.assertEqual(request.get_header("X-github-api-version"), "2022-11-28")

    def test_pages_by_the_link_header(self):
        for i in range(230):
            self.host.add_release("acme/reg", f"x.dev+p{i}")
        self.assertEqual(len(self.r.releases("reg")), 230)
        self.assertEqual(self.calls("GET"), ["/repos/acme/reg/releases?per_page=100",
                                             "/repos/acme/reg/releases?per_page=100&page=2",
                                             "/repos/acme/reg/releases?per_page=100&page=3"])

    def test_a_next_page_off_the_api_is_refused(self):
        def fetch(request, most, opener=None):
            found = self.r.Answer(b"[1]")
            found.headers = {"Link": '<https://evil.example/x?page=2>; rel="next"'}
            return found
        self.r.fetch = fetch
        with self.assertRaises(RuntimeError) as caught:
            list(self.r.api_list("/repos/acme/reg/labels"))
        self.assertIn("not on https://api.github.com", str(caught.exception))

    def test_the_redirect_of_a_zip_goes_without_the_token(self):
        import urllib.request
        handler = self.r.SameHost()
        request = urllib.request.Request(f"{GITHUB_API}/repos/acme/reg/releases/assets/1",
                                         headers=self.r.host_headers("application/octet-stream"))
        away = handler.redirect_request(request, None, 302, "Found", {},
                                        "https://objects.githubusercontent.com/x?sig=1")
        self.assertIsNone(away.get_header("Authorization"))
        same = handler.redirect_request(request, None, 301, "Moved", {}, f"{GITHUB_API}/repositories/7/releases")
        self.assertEqual(same.get_header("Authorization"), "Bearer SECRET-TOKEN")


class RateLimit(GitHubTest):
    def test_retry_after(self):
        self.host.fail("GET", r"^/user$", 429, headers={"Retry-After": "7"})
        self.assertEqual(self.r.api("GET", "/user"), {"login": "bot"})
        self.assertEqual(self.r.time.slept, [7.0])

    def test_until_the_reset(self):
        reset = int(self.r.time.time()) + 20
        self.host.fail("GET", r"^/user$", 403, headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": str(reset)})
        self.assertEqual(self.r.api("GET", "/user"), {"login": "bot"})
        self.assertEqual(len(self.r.time.slept), 1)
        self.assertTrue(19 <= self.r.time.slept[0] <= 22, self.r.time.slept)

    def test_a_write_limited_is_sent_again(self):
        self.host.fail("POST", r"/labels$", 403, headers={"Retry-After": "3"})
        self.assertIsNotNone(self.r.label_id("waiting"))
        self.assertEqual([l["name"] for l in self.host.labels], ["waiting"])
        self.assertEqual(self.r.time.slept, [3.0])

    def test_a_wait_too_long_fails_at_once(self):
        reset = int(self.r.time.time()) + 3600
        self.host.fail("GET", r"^/user$", 403, headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": str(reset)})
        with self.assertRaises(self.r.HostError) as caught:
            self.r.api("GET", "/user")
        self.assertIn("limits the calls of the bot", str(caught.exception))
        self.assertEqual(self.r.time.slept, [])

    def test_bounded_tries(self):
        self.host.fail("GET", r"^/user$", 429, times=10, headers={"Retry-After": "1"})
        with self.assertRaises(self.r.HostError):
            self.r.api("GET", "/user")
        self.assertEqual(len(self.r.time.slept), self.r.RATE_TRIES)

    def test_a_403_of_a_permission_is_not_a_rate_limit(self):
        self.host.fail("POST", r"/labels$", 403)
        with self.assertRaises(self.r.HostError) as caught:
            self.r.api("POST", "/repos/acme/reg/labels", {"name": "x", "color": "fff"})
        self.assertEqual(caught.exception.code, 403)
        self.assertEqual(self.r.time.slept, [])


class StoreRegistry(GitHubTest):
    # The default on GitHub: the releases of the registry itself, with the token of the workflow.
    def test_publish_in_the_registry(self):
        self.host.app_token = True
        self.host.can_create = False
        archive, url, kept = self.publish()
        self.assertEqual(archive, "reg")
        self.assertEqual(url, "https://github.com/acme/reg/releases/download/x.dev+a/1.0.0.zip")
        self.assertEqual(kept, self.data)
        self.assertEqual(self.host.assets("reg"), {"x.dev+a": ["1.0.0.zip"]})
        self.assertEqual(self.calls("POST"), ["/repos/acme/reg/releases",
                                              f"uploads:/repos/acme/reg/releases/{self.release()['id']}/assets"
                                              f"?name=1.0.0.zip"])
        self.assertEqual(self.release()["sent"]["make_latest"], "false")
        self.assertEqual(self.host.archive_repos(), [], "no archive repository")
        self.assertFalse([i for i in self.host.issues.values() if self.r.ARCHIVE_MARK in i["body"]])

    def release(self):
        return next(r for r in self.host.repos["acme/reg"]["releases"] if r["tag_name"] == "x.dev+a")

    def test_the_zip_uploaded_as_it_is(self):
        self.publish()
        stored = self.release()["assets"][0]
        self.assertEqual(self.host.attachments[stored["_data"]], self.data, "the bytes, not a form")

    def test_a_second_version_in_the_same_release(self):
        self.publish()
        other = {"maola.toml": b"[package]\n", "b.maola": b"z"}
        self.publish(version="1.1.0", data=zipped(other), files_hash=self.r.content_hash(other))
        self.assertEqual(self.host.assets("reg"), {"x.dev+a": ["1.0.0.zip", "1.1.0.zip"]})
        self.assertEqual(len(self.host.repos["acme/reg"]["releases"]), 1)

    def test_published_again_takes_the_zip_there(self):
        self.publish()
        self.host.log.clear()
        self.assertEqual(self.publish()[2], self.data)
        self.assertEqual(self.calls("POST"), [])
        self.assertIn(f"/repos/acme/reg/releases/assets/{self.release()['assets'][0]['id']}", self.calls("GET"),
                      "the bytes by the id of the asset")

    def test_the_round_makes_no_archive(self):
        self.r.check_archives()
        self.assertEqual(self.r.current_archive(10 ** 12), "reg")
        self.assertEqual(self.host.log, [])

    def test_two_runs_upload_together(self):
        # Another run uploaded the same version between the look and the upload: 422 already_exists.
        self.publish(version="0.1.0")  # the release exists
        release = self.release()
        other = zipped(FILES, 1)  # the same files, other bytes: another zlib
        self.host.on("POST", r"^uploads:.*name=1\.0\.0\.zip$",
                     lambda *a: self.host._asset(self.host.repos["acme/reg"], release, "1.0.0.zip", other))
        self.assertEqual(self.publish()[2], other, "the zip of the other run is taken")
        self.assertEqual(self.host.assets("reg")["x.dev+a"], ["0.1.0.zip", "1.0.0.zip"])

    def test_two_runs_with_other_files(self):
        self.publish(version="0.1.0")
        release = self.release()
        self.host._asset(self.host.repos["acme/reg"], release, "1.0.0.zip", zipped({"maola.toml": b"other"}))
        with self.assertRaises(RuntimeError) as caught:
            self.r.github_upload("reg", release, "1.0.0.zip", self.data, self.hash)
        self.assertIn("other files", str(caught.exception))

    def test_a_half_upload_is_deleted(self):
        self.publish(version="0.1.0")
        release = self.release()
        self.host._asset(self.host.repos["acme/reg"], release, "1.0.0.zip", b"", state="starter")
        with self.assertRaises(RuntimeError):
            self.r.github_upload("reg", release, "1.0.0.zip", self.data, self.hash)
        self.assertEqual(self.host.assets("reg")["x.dev+a"], ["0.1.0.zip"])
        self.assertTrue(any(p.startswith("/repos/acme/reg/releases/assets/") for p in self.calls("DELETE")))

    def test_two_runs_make_the_release_together(self):
        self.host.on("POST", r"/releases$", lambda m, p, b: self.host.add_release("acme/reg", "x.dev+a")
                     if not any(r["tag_name"] == "x.dev+a" for r in self.host.repos["acme/reg"]["releases"]) else None)
        archive, _, _ = self.publish()
        self.assertEqual(archive, "reg")
        self.assertEqual(len(self.host.repos["acme/reg"]["releases"]), 1, "422 already_exists: read by its tag")

    def test_a_failed_upload_drops_the_release_it_made(self):
        self.host.fail("POST", r"^uploads:", 500)
        with self.assertRaises(self.r.HostError):
            self.publish()
        self.assertEqual(self.host.repos["acme/reg"]["releases"], [])

    def test_a_full_release_is_an_error(self):
        self.host.add_release("acme/reg", "x.dev+a", [f"0.{k}.0.zip" for k in range(self.r.RELEASE_FILES)])
        with self.assertRaises(RuntimeError) as caught:
            self.publish(version="9.0.0")
        self.assertIn("store = \"archives\"", str(caught.exception))

    def test_downloads_only_of_packages(self):
        self.publish()
        self.release()["assets"][0]["download_count"] = 4
        self.host.add_release("acme/reg", "v1.0", [{"name": "notes.txt"}])
        self.assertEqual(self.r.downloads(), {("x.dev/a", "1.0.0"): 4})


class StoreArchives(GitHubTest):
    # store = "archives" on GitHub: the repositories <name>-archive-NNN, as on Forgejo.
    STORE = "archives"

    def test_the_archive_of_an_organization(self):
        archive, url, _ = self.publish()
        self.assertEqual(archive, "acme-archive-001")
        self.assertEqual(url, "https://github.com/acme/acme-archive-001/releases/download/x.dev+a/1.0.0.zip")
        self.assertIn("/orgs/acme/repos", self.calls("POST"))
        self.assertNotIn("default_branch", self.host.created_with, "GitHub takes it from the owner")
        self.assertEqual(self.host.assets("acme-archive-001"), {"x.dev+a": ["1.0.0.zip"]})

    def test_no_permission_to_create_asks_the_maintainers(self):
        self.host.can_create = False
        self.r.CONFIG["registry"]["maintainers"] = ["anna"]
        self.r.ERRORS.clear()
        with self.assertRaises(self.r.ArchiveWait):
            self.publish()
        issue = next(i for i in self.host.issues.values() if self.r.ARCHIVE_MARK in i["body"])
        self.assertEqual(issue["title"], "needs acme-archive-001")
        self.assertIn("Resource not accessible by integration", issue["body"])
        self.assertEqual([l["name"] for l in issue["labels"]], ["archive needed"])
        self.assertEqual(self.host.labels[0]["color"], "d93f0b", "a color without #")
        self.assertEqual(self.r.ERRORS, [])

    def test_a_name_taken_meanwhile_is_a_422(self):
        self.host.on("POST", r"^/orgs/acme/repos$", lambda *a: self.host.repo("acme/acme-archive-001"))
        self.assertEqual(self.publish()[0], "acme-archive-001")

    def test_an_empty_repository_is_no_archive(self):
        self.host.repo("acme/acme-archive-001", empty=True)
        self.assertIn("no commit", self.r.archive_problem("acme-archive-001", []))
        self.host.repo("acme/acme-archive-002", files=("README.md", "src.py"))
        self.assertIn("src.py", self.r.archive_problem("acme-archive-002", []))
        self.host.repo("acme/acme-archive-003")
        self.assertIsNone(self.r.archive_problem("acme-archive-003", []))

    def test_the_archives_listed_by_pages(self):
        for i in range(120):
            self.host.repo(f"acme/other-{i}")
        self.host.repo("acme/acme-archive-001")
        self.assertEqual(self.r.archives(), ["acme-archive-001"])
        self.assertEqual(self.calls("GET")[-1], "/orgs/acme/repos?per_page=100&page=2")


class UserAccount(GitHubTest):
    # A registry of a user account: its archives under the user, with the token of that user.
    STORE = "archives"
    OWNER_KIND = "user"

    def setUp(self):
        super().setUp()
        self.host.bot = "acme"  # the token is the user's own

    def test_listed_and_created_as_the_user(self):
        archive, _, _ = self.publish()
        self.assertEqual(archive, "acme-archive-001")
        self.assertIn("/users/acme", self.calls("GET"))
        self.assertIn("/user/repos?affiliation=owner&per_page=100", self.calls("GET"))
        self.assertIn("/user/repos", self.calls("POST"))
        self.assertFalse([p for p in self.calls() if p.startswith("/orgs/")])
        self.assertEqual(self.host.repos["acme/acme-archive-001"]["owner_kind"], "user")

    def test_another_token_reads_the_public_repositories(self):
        self.host.bot = "zerla-bot"
        self.host.repo("acme/acme-archive-001", owner_kind="user")
        self.assertEqual(self.r.archives(), ["acme-archive-001"])
        self.assertIn("/users/acme/repos?type=owner&per_page=100", self.calls("GET"))

    def test_the_registry_store_needs_no_owner_kind(self):
        self.r.STORE = "registry"
        self.assertEqual(self.publish()[0], "reg")
        self.assertNotIn("/users/acme", self.calls("GET"))


class Issues(GitHubTest):
    def test_the_open_requests_without_pull_requests(self):
        self.host.pulls.append({"head": {"ref": "zerla-v1"}, "title": "version x.dev/a"})
        self.host.issue("version x.dev/a", user="anna")
        self.host.issue("register x.dev/b", user="bob")
        self.assertEqual([i["title"] for i in self.r.open_requests()], ["version x.dev/a", "register x.dev/b"])
        self.assertEqual([i["title"] for i in self.r.open_requests("anna")], ["version x.dev/a"])
        self.assertIn("/repos/acme/reg/issues?state=open&creator=anna&per_page=100", self.calls("GET"))
        self.assertFalse([p for p in self.calls() if "type=issues" in p or "created_by" in p])

    def test_the_closed_requests_labelled_waiting(self):
        n = self.host.issue("version x.dev/a", state="closed", labels=["waiting"])
        self.host.issue("version x.dev/b", state="closed")
        self.assertEqual([i["number"] for i in self.r.waiting_closed()], [n])
        self.assertIn("/repos/acme/reg/issues?state=closed&labels=waiting&per_page=100", self.calls("GET"))

    def test_the_comments_by_pages(self):
        n = self.host.issue("version x.dev/a")
        for k in range(150):
            self.host.comment(n, f"note {k}", "anna")
        self.host.comment(n, "published x.dev/a 1.0.0")
        self.assertEqual([c["body"] for c in self.r.comments(n)], ["published x.dev/a 1.0.0"])
        self.assertIn(f"/repos/acme/reg/issues/{n}/comments?per_page=100&page=2", self.calls("GET"))

    def test_answer_dedup_and_delete(self):
        n = self.host.issue("version x.dev/a")
        self.host.comment(n, "```text\nhello\n```")
        twin = []
        self.host.on("POST", rf"issues/{n}/comments$", lambda *a: twin or twin.append(1))
        self.assertTrue(self.r.comment(n, "hello", close=True))
        self.assertEqual(self.host.bodies(n), ["```text\nhello\n```"], "said once")
        self.assertEqual(self.host.state(n), "closed")
        mine = self.host.comment(n, "x")
        self.r.api("DELETE", f"/repos/acme/reg/issues/comments/{mine['id']}")
        self.assertNotIn("x", self.host.bodies(n))

    def test_the_reopen_from_the_timeline(self):
        n = self.host.issue("version x.dev/a")
        self.host.reopen(n, at="2026-12-01T10:00:00Z")
        self.host.issues[n]["timeline"].append({"event": "labeled", "created_at": "2026-12-02T10:00:00Z"})
        self.assertEqual(self.r.reopened_at(n).isoformat(), "2026-12-01T10:00:00+00:00")
        self.assertIn(f"/repos/acme/reg/issues/{n}/timeline?per_page=100", self.calls("GET"))

    def test_labels_by_name(self):
        n = self.host.issue("version x.dev/a")
        self.r.set_label(n, "waiting", True)
        self.assertEqual(self.host.label_names(n), ["waiting"])
        self.assertEqual(self.host.labels[0]["color"], "fbca04")
        self.r.set_label(n, "waiting", True)
        self.assertEqual(self.host.label_names(n), ["waiting"], "once")
        self.r.set_label(n, "waiting", False)
        self.assertEqual(self.host.label_names(n), [])
        self.assertIn(f"/repos/acme/reg/issues/{n}/labels/waiting", self.calls("DELETE"))
        self.r.set_label(n, "archive needed", True)
        self.r.set_label(n, "archive needed", False)
        self.assertIn(f"/repos/acme/reg/issues/{n}/labels/archive%20needed", self.calls("DELETE"))

    def test_a_label_made_by_another_run_meanwhile(self):
        self.host.on("POST", r"/labels$", lambda *a: self.host.label("waiting", "fbca04"))
        self.assertEqual(self.r.label_id("waiting"), self.host.labels[0]["id"])
        self.assertEqual(len(self.host.labels), 1)

    def test_the_bot_of_a_personal_token_and_of_the_workflow(self):
        self.assertEqual(self.r.bot_login(), "bot")
        self.r.BOT.clear()
        self.host.app_token = True
        self.assertEqual(self.r.bot_login(), "github-actions[bot]")

    def test_the_branch_pages(self):
        self.host.branches["pages"] = "The index of main " + "a" * 40
        found = self.r.api("GET", "/repos/acme/reg/branches/pages")
        self.assertEqual(self.r.built_from(self.r.commit_message(found)), "a" * 40)


class Repositories(GitHubTest):
    def test_a_repository_by_its_id_and_a_rename(self):
        repo = self.host.repo("anna/lib")
        self.host.rename("anna/lib", "anna/lib2")
        package = {"name": "github.com/anna/lib", "repository": "https://github.com/anna/lib",
                   "repository_id": repo["id"], "directory": "", "owner": "anna"}
        self.r.commit_main = lambda *a, **k: True
        self.r.write_package = lambda *a: None
        self.assertIsNone(self.r.same_repository("github.com/anna/lib", package))
        self.assertEqual(package["repository"], "https://github.com/anna/lib2")
        self.assertIn(f"/repositories/{repo['id']}", self.calls("GET"))

    def test_who_writes_to_a_repository(self):
        self.host.repo("anna/lib", admin=True, permissions={"bob": "write", "carl": "read"})
        self.assertTrue(self.r.can_write("bob", "https://github.com/anna/lib"))
        self.assertFalse(self.r.can_write("carl", "https://github.com/anna/lib"))
        self.assertIn("/repos/anna/lib/collaborators/bob/permission", self.calls("GET"))

    def test_without_push_access_only_the_owner(self):
        self.host.repo("anna/lib")
        self.assertTrue(self.r.can_write("anna", "https://github.com/anna/lib"))
        with self.assertRaises(self.r.Refused) as caught:
            self.r.can_write("bob", "https://github.com/anna/lib")
        self.assertIn("cannot see who else writes", str(caught.exception))
        self.assertFalse([p for p in self.calls() if "/teams" in p], "GitHub has no teams here")

    def test_a_folder_of_a_repository(self):
        repo = self.host.repo("anna/lib", folders={"json"})
        found = self.r.repository_info("https://github.com/anna/lib")
        self.assertEqual(found["id"], repo["id"])
        self.r.check_directory("json", found)
        with self.assertRaises(self.r.Refused):
            self.r.check_directory("xml", found)

    def test_the_owner_avatar(self):
        self.assertEqual(self.r.owner_of("anna"), {"login": "anna", "url": "https://github.com/anna",
                                                   "avatar": "https://github.com/avatars/anna"})

    def test_the_links_of_a_readme(self):
        links = self.r.readme_links("https://github.com/anna/lib", "json", "c" * 40)
        self.assertEqual(links["readme_url"], f"https://raw.githubusercontent.com/anna/lib/{'c' * 40}/json/README.md")
        self.assertEqual(links["readme_raw"], f"https://raw.githubusercontent.com/anna/lib/{'c' * 40}/json/")
        self.assertEqual(links["readme_page"], f"https://github.com/anna/lib/tree/{'c' * 40}/json/")

    def test_the_pull_request_of_an_update(self):
        self.host.pulls.append({"head": {"ref": "zerla-v1"}, "title": "Zerla v1"})
        found = self.r.api("GET", self.r.open_pulls())
        self.assertEqual([p["head"]["ref"] for p in found], ["zerla-v1"])
        self.assertEqual(self.calls("GET"), ["/repos/acme/reg/pulls?state=open&per_page=100"])


class Forgejo(BotTest):
    # Forgejo and Gitea as before: /api/v1, the token header, limit and page, the archives the default store.
    def test_the_calls_as_before(self):
        r, _ = self.registry()
        self.assertFalse(r.GITHUB)
        self.assertEqual((r.API, r.STORE), ("http://x:3000/api/v1", "archives"))
        seen = []

        def fetch(request, most, opener=None):
            seen.append(request)
            return b"[]"
        r.fetch = fetch
        r.open_requests("anna")
        self.assertEqual(seen[0].full_url,
                         "http://x:3000/api/v1/repos/acme/reg/issues?state=open&type=issues&created_by=anna&limit=50&page=1")
        self.assertEqual(seen[0].get_header("Authorization"), "token SECRET-TOKEN")
        self.assertIsNone(seen[0].get_header("Accept"))

    def test_a_429_is_not_waited_on_forgejo(self):
        r, _ = self.registry()
        host = FakeHost().install(r)
        host.fail("GET", r"^/user$", 429, headers={"Retry-After": "1"})
        with self.assertRaises(r.HostError):
            r.api("GET", "/user")
        self.assertEqual(r.time.slept, [])


class Workflows(BotTest):
    def test_the_token_of_the_workflow_when_no_secret(self):
        for name in ("request", "scan", "stats", "update"):
            with self.subTest(name):
                text = workflow(name)
                self.assertIn("ZERLA_BOT_TOKEN: ${{ secrets.ZERLA_BOT_TOKEN || github.token }}", text)
                self.assertIn("permissions:\n  contents: write\n  issues: write\n", text)
                self.assertIn("runs-on: ubuntu-latest", text)
        self.assertIn("pull-requests: write", workflow("update"))
        self.assertIn("permissions:\n  contents: read\n", workflow("tests"))

    def test_the_header_github_accepts(self):
        for name in ("request", "scan", "stats", "update"):
            self.assertIn("printf 'x-access-token:%s' \"$ZERLA_BOT_TOKEN\" | base64 -w0", workflow(name))
