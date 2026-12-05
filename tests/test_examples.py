# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# examples/ (v0.3.15): the zerla.toml of a registry of Maola, of Rust crates and of npm packages. Each one is read as the
# bot reads it, with no error, and a package in its format is registered and published on the fake host, from a
# real git repository of its author: the answer, versions.toml on main, the zip in the archive.
import io, json, os, subprocess, tomllib, zipfile

from support import REPO, slow
from support.bot import BotTest, FakeHost
from support.gitkit import PackageRepo, route

NAME = "x/anna/pkg"
ADDRESS = "http://x:3000/anna/pkg"


def example(kind):
    with open(os.path.join(REPO, "examples", kind, "zerla.toml"), "rb") as f:
        return tomllib.load(f)


class Examples(BotTest):
    def bot(self, kind):
        config = example(kind)
        origin, (r,) = self.bots(1)
        self.route_registry(origin)
        r.CONFIG["registry"]["language"] = config["registry"]["language"]
        r.CONFIG["use"] = config["use"]
        r.CONFIG["manifest"] = config["manifest"]
        r.MANIFEST, r.MANIFEST_PROBLEMS = r.manifests.config(config["manifest"])
        self.assertEqual(r.MANIFEST_PROBLEMS, [])
        self.assertEqual(r.language(), config["registry"]["language"])
        self.assertEqual(r.use_commands(), config["use"]["commands"])
        self.assertEqual(r.ERRORS, [])
        return origin, r

    def publish(self, kind, files, description):
        origin, r = self.bot(kind)
        host = FakeHost().install(r)
        host.repo("anna/pkg", owner_kind="user")
        package = PackageRepo()
        route(ADDRESS, package.path)
        package.tag("v1.0.0", files)
        number = host.issue(f"register {NAME}", f"repository: {ADDRESS}", user="anna")
        r.request(str(number))
        self.assertEqual(r.ERRORS, [])
        body = host.bodies(number)[-1]
        self.assertIn(f"registered {NAME}: {ADDRESS}", body)
        self.assertIn(f"published {NAME} 1.0.0", body)
        self.assertEqual(host.state(number), "closed")
        versions = tomllib.loads(subprocess.run(
            ["git", "show", f"main:packages/{NAME}/versions.toml"], cwd=origin, capture_output=True,
            check=True).stdout.decode())["versions"]
        self.assertEqual(versions["1.0.0"]["description"], description)
        self.assertEqual(versions["1.0.0"]["license"], "MIT")
        self.assertEqual(versions["1.0.0"]["repository"], "https://code.example/anna/pkg")
        zips = [(archive, release, assets) for archive in host.archive_repos()
                for release, assets in host.assets(archive).items()]
        self.assertEqual([(release, assets) for _, release, assets in zips], [("x+anna+pkg", ["1.0.0.zip"])])
        repo = host.repos[f"acme/{zips[0][0]}".lower()]
        asset = repo["releases"][0]["assets"][0]
        data = host.attachments[asset.get("uuid") or asset.get("_data")]
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = sorted(n.split("/", 1)[1] for n in z.namelist())
        return names

    @slow
    def test_maola(self):
        files = {"maola.toml": b'[package]\nname = "x/anna/pkg"\nversion = "1.0.0"\nlicense = "MIT"\n'
                               b'description = "A Maola package"\nrepository = "https://code.example/anna/pkg"\n',
                 "src/lib.maola": b"pub fn f() {}\n", "sub/maola.toml": b"[package]\n", "sub/x.maola": b"x"}
        self.assertEqual(self.publish("maola", files, "A Maola package"), ["maola.toml", "src/lib.maola"])

    @slow
    def test_cargo(self):
        files = {"Cargo.toml": b'[package]\nname = "x/anna/pkg"\nversion = "1.0.0"\nlicense = "MIT"\n'
                               b'description = "A crate"\nkeywords = ["k"]\n'
                               b'repository = "https://code.example/anna/pkg"\n[dependencies]\nserde = "1"\n',
                 "src/lib.rs": b"pub fn f() {}\n", "helper/Cargo.toml": b"[package]\n", "helper/src/lib.rs": b""}
        self.assertEqual(self.publish("cargo", files, "A crate"), ["Cargo.toml", "src/lib.rs"])

    @slow
    def test_npm(self):
        manifest = {"name": "x/anna/pkg", "version": "1.0.0", "license": "MIT", "description": "An npm package",
                    "keywords": ["k"], "repository": {"type": "git", "url": "https://code.example/anna/pkg"},
                    "dependencies": {"left-pad": "^1.3.0"}}
        files = {"package.json": json.dumps(manifest).encode(), "index.js": b"module.exports = 1\n",
                 "packages/inner/package.json": b"{}", "packages/inner/index.js": b""}
        self.assertEqual(self.publish("npm", files, "An npm package"), ["index.js", "package.json"])

    def test_the_maola_example_is_the_default(self):
        config = example("maola")
        _, r = self.bot("maola")
        self.assertTrue(r.MANIFEST.default())
        self.assertEqual(config["registry"]["language"], r.LANGUAGE_DEFAULT)
        self.assertEqual(config["use"]["commands"], r.USE_DEFAULT)
