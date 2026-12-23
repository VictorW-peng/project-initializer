"""Exercise the generated Node helper with a local npm stub, never the network."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest


HELPER = Path(__file__).resolve().parents[1] / "skills/biz-init/assets/templates/scripts/sync-agent-lock.cjs"
APP = Path(__file__).resolve().parents[2] / "app-service-platform"
MOCK_NPM = r"""
const fs = require('node:fs');
const assert = require('node:assert/strict');
fs.appendFileSync(process.env.CALLS, 'x');
assert.ok(process.argv.includes('--package-lock-only'));
assert.ok(process.argv.includes('--ignore-scripts'));
assert.equal(process.env.NPM_CONFIG_REGISTRY, undefined);
assert.equal(fs.readFileSync('.npmrc','utf8').trim(), 'registry=https://example.invalid/');
const lock = JSON.parse(fs.readFileSync('package-lock.json'));
const packages = lock.packages;
packages[''].dependencies = JSON.parse(fs.readFileSync('package.json')).dependencies;
packages['node_modules/react-markdown'] = { version: '10.1.0' };
if (process.env.MODE === 'version') packages['node_modules/react-markdown'].version = '10.0.0';
if (process.env.MODE === 'root') delete packages[''].dependencies.react;
if (process.env.MODE === 'upgrade') packages['node_modules/react'].version = '20.0.0';
if (process.env.MODE === 'redirect') packages['node_modules/react'].resolved = 'https://elsewhere.invalid/react';
if (process.env.MODE === 'reorder') lock.packages = Object.fromEntries(Object.entries(packages).reverse());
fs.writeFileSync('package-lock.json', JSON.stringify(lock));
if (process.env.MODE === 'failure') process.exit(1);
"""


@unittest.skipUnless(shutil.which("node") and shutil.which("git"), "需要 Node.js 和 Git")
class LockSyncTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "业务 项目"
        self.front = self.root / "services/frontend"
        self.front.mkdir(parents=True)
        self.calls = self.root / "calls"
        self.lock = self.front / "package-lock.json"
        self.package = self.front / "package.json"
        self.manifest = self.root / "project-manifest.json"
        self.manifest.write_text(json.dumps({"wiring": {"agent": True, "agent_lock": {
            "dependency": "react-markdown", "version": "10.1.0"}}}), encoding="utf8")
        self.package.write_text(json.dumps({"dependencies": {"react": "19.0.0", "react-markdown": "10.1.0"}}))
        self.lock.write_text(json.dumps({"packages": {"": {"dependencies": {"react": "19.0.0"}},
                                                      "node_modules/react": {"version": "19.0.0"}}}))
        (self.front / ".npmrc").write_text("registry=https://example.invalid/\n")
        (self.root / "mock.cjs").write_text(MOCK_NPM)
        (self.root / "npm.cmd").write_text('@node "%~dp0mock.cjs" %*\n')
        shim = self.root / "npm"
        shim.write_text('#!/bin/sh\nexec node "$(dirname "$0")/mock.cjs" "$@"\n', newline="\n")
        shim.chmod(0o755)
        self.git("init", "-q")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "-c", "commit.gpgSign=false", *args], cwd=self.root, check=True, capture_output=True,
                       env=dict(os.environ))

    def commit_lock(self):
        self.git("add", "services/frontend/package-lock.json")
        self.git("commit", "-qm", "test: initial lock")

    def sync(self, mode="ok", ok=True):
        env = dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ["PATH"],
                   NPM_CONFIG_REGISTRY="https://unused.invalid/", NPM_CONFIG_OFFLINE="true",
                   CALLS=str(self.calls), MODE=mode)
        before = self.lock.read_bytes()
        result = subprocess.run(["node", HELPER], cwd=self.front, env=env,
                                capture_output=True, encoding="utf8", timeout=20)
        self.assertEqual(result.returncode, 0 if ok else 1, result.stderr)
        if not ok:
            self.assertEqual(self.lock.read_bytes(), before)
        self.assertFalse(list(self.front.glob(".agent-lock-*")))
        return result

    def test_add_and_repeat_without_resolving_again(self):
        self.commit_lock()
        self.assertIn("提交", self.sync().stdout)
        lock = json.loads(self.lock.read_bytes())
        self.assertEqual(lock["packages"]["node_modules/react-markdown"]["version"], "10.1.0")
        self.sync()
        self.assertEqual(self.calls.read_text(), "x")

    def test_new_without_initial_commit(self):
        self.assertIn("首次提交", self.sync().stderr)
        self.assertEqual(self.calls.read_text(), "x")

    @unittest.skipUnless((APP / ".git").exists(), "需要同级 app-service-platform 仓库")
    def test_real_web_locks_allow_reordering_but_keep_package_sources(self):
        for template in ("java-react-template", "python-react-template"):
            with self.subTest(template=template):
                for file in (self.package, self.lock):
                    file.write_bytes(subprocess.check_output(
                        ["git", "show", f"HEAD:{template}/frontend/{file.name}"], cwd=APP, env=dict(os.environ)))
                package = json.loads(self.package.read_bytes())
                package["dependencies"]["react-markdown"] = "10.1.0"
                self.package.write_text(json.dumps(package))
                self.sync("redirect", ok=False)
                self.sync("reorder")
                self.assertIn("node_modules/react-markdown", json.loads(self.lock.read_bytes())["packages"])

    def test_reject_unconfirmed_changes_before_npm(self):
        self.commit_lock()
        self.lock.write_bytes(self.lock.read_bytes() + b" ")
        self.assertIn("未提交", self.sync(ok=False).stderr)
        self.git("add", "services/frontend/package-lock.json")
        self.assertIn("未提交", self.sync(ok=False).stderr)
        self.assertFalse(self.calls.exists())

    def test_legacy_top_level_frontend_manifest_resolution(self):
        legacy_front = self.root / "frontend"
        legacy_front.mkdir()
        shutil.copyfile(self.package, legacy_front / "package.json")
        shutil.copyfile(self.lock, legacy_front / "package-lock.json")
        shutil.copyfile(self.front / ".npmrc", legacy_front / ".npmrc")
        self.git("add", "frontend/package-lock.json")
        self.git("commit", "-qm", "test: legacy lock")
        env = dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ["PATH"],
                   NPM_CONFIG_REGISTRY="https://unused.invalid/", NPM_CONFIG_OFFLINE="true",
                   CALLS=str(self.calls), MODE="ok")
        result = subprocess.run(["node", HELPER], cwd=legacy_front, env=env,
                                capture_output=True, encoding="utf8", timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        lock = json.loads((legacy_front / "package-lock.json").read_bytes())
        self.assertEqual(lock["packages"]["node_modules/react-markdown"]["version"], "10.1.0")

    def test_unrelated_dependency_change_and_absent_marker(self):
        self.commit_lock()
        pkg = json.loads(self.package.read_bytes())
        pkg["devDependencies"] = {"example": "1.0.0"}
        self.package.write_text(json.dumps(pkg))
        self.assertIn("其他依赖", self.sync(ok=False).stderr)
        self.manifest.write_text('{"wiring":{"agent":true}}')
        self.sync()
        self.assertFalse(self.calls.exists())

    def test_preserve_original_on_invalid_output_or_failure(self):
        self.commit_lock()
        for mode in ("version", "root", "upgrade", "failure"):
            with self.subTest(mode=mode):
                self.sync(mode, ok=False)
        self.assertEqual(self.calls.read_text(), "xxxx")
