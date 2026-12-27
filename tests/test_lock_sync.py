"""Verify paired metadata without npm, lock refreshes or application installation."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from project_init.common import write_json
from project_init.frontend import CHAT_PACKAGES, chat_pair, named_pair
from project_init.source import git, snapshot
from template_sources import require_repo


class AgentLockTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.sources = {key: Path(directory.name) / key for key in ("app", "agent")}
        self.host = self.sources["app"] / "react-frontend-template"
        self.combo = self.sources["app"] / "combinations/react-agent"
        self.reference = self.sources["agent"] / "test-host/package.json"
        base = dict(name="host", version="1.2.0", dependencies={"react": "19", "react-dom": "19"},
                    devDependencies={"typescript": "6"}, scripts={"build": "keep"})
        root = {k: v for k, v in base.items() if k != "scripts"}
        self.lock = dict(name="host", version="1.2.0", packages={"": root})
        write_json(self.host / "package.json", base)
        write_json(self.host / "package-lock.json", self.lock)
        self.package = deepcopy(base)
        for group, names in CHAT_PACKAGES.items():
            for name in names:
                self.package[group][name] = root[group][name] = "^1.0"
                self.lock["packages"]["node_modules/" + name] = {"version": "1.0.2"}
        write_json(self.reference, self.package)
        write_json(self.combo / "package.json", self.package)
        write_json(self.combo / "package-lock.json", self.lock)

    def test_pair_only_renames_root(self):
        plain, pair = chat_pair(self.sources)
        self.assertNotIn("mermaid", plain[0]["dependencies"])
        _, lock = named_pair(pair, {"id": "demo", "version": "2.0.0", "name": "Demo"})
        for item in (self.lock, self.lock["packages"][""]):
            item.update(name="demo-frontend", version="2.0.0")
        self.assertEqual(self.lock, lock)
        self.assertNotIn("react-markdown", self.package["dependencies"])

    def test_mismatch_fails_closed(self):
        for path, value, key in (
            (self.reference, self.package, "dependencies"),
            (self.reference, self.package, "devDependencies"),
            (self.combo / "package-lock.json", self.lock, "name"),
            (self.combo / "package.json", self.package, "scripts"),
        ):
            with self.subTest(path=path.name, key=key):
                changed = deepcopy(value)
                changed.pop(key)
                write_json(path, changed)
                with self.assertRaises(ValueError):
                    chat_pair(self.sources)
                write_json(path, value)
        self.lock["packages"].pop("node_modules/mermaid")
        write_json(self.combo / "package-lock.json", self.lock)
        with self.assertRaisesRegex(ValueError, "mermaid"):
            chat_pair(self.sources)

    def test_committed_host_pair_when_available(self):
        app, agent = require_repo("app"), require_repo("agent")
        if not git(app, "ls-tree", "--name-only", "HEAD", "--", "combinations/react-agent/package-lock.json"):
            self.skipTest("app HEAD 尚未交付组合锁")
        sources = {key: path / "head" for key, path in self.sources.items()}
        snapshot(app, "HEAD", sources["app"], ["react-frontend-template/package.json",
                 "react-frontend-template/package-lock.json", "combinations/react-agent"])
        snapshot(agent, "HEAD", sources["agent"], ["test-host/package.json"])
        chat_pair(sources)
