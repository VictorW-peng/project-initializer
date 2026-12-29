"""Contract vectors shared by the generator, project runner and template maintainers."""
from pathlib import Path
import json
import unittest

from project_init import startup_contract as contract
from project_init.startup import schema

DOCS = Path(__file__).resolve().parents[1] / 'docs/startup'


def fixture(name):
    return json.loads((DOCS / (name + '.json')).read_text('utf8'))


class StartupV2(unittest.TestCase):
    def test_reject_unavailable_or_unsafe_declarations(self):
        for change in fixture('invalid.cases'):
            doc = fixture('startup.example')
            target = doc
            for key in change['path'][:-1]:
                target = target[key]
            target[change['path'][-1]] = change['value']
            with self.subTest(change=change), self.assertRaises(ValueError):
                contract.parse(json.dumps(doc), 'python-service', schema())
        original = fixture('startup.example')
        self.assertEqual(original, contract.parse(json.dumps(original), 'python-service', schema()))

    def test_shared_loading_examples(self):
        cases = fixture('env.cases')
        for case in cases['valid']:
            self.assertEqual(contract.parse_env(case['text']), case['values'])
            for key, value in case['values'].items():
                self.assertEqual(contract.parse_env(contract.assignment(key, value)), {key: value})
        for text in cases['invalid']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                contract.parse_env(text)
        for arg, proc in [('', None), ('test', 'production'), (None, ''), ('staging', None)]:
            with self.assertRaises(ValueError):
                contract.environment(arg, proc)
        self.assertEqual(contract.environment(None, None), 'local')
        self.assertEqual(contract.effective('K', {'K': ''}, {'K': 'a'}, 'b'), '')
        self.assertEqual(contract.effective('K', {}, {'K': ''}, 'b'), '')


import os
import subprocess
import sys
from tempfile import TemporaryDirectory

CLI = DOCS.parents[1] / "skills/biz-init/scripts/cli.py"


def git(path, *args):
    return subprocess.check_output(["git", "-C", str(path), *args], stderr=subprocess.STDOUT).decode()


class Generated(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.base = Path(work.name)
        self.root = self.base / "my-tool"
        self.src = self.base / "app"
        self.src.mkdir()
        git(self.src, "init", "-q")
        self.sources = self.base / "sources.json"
        self.sources.write_text(json.dumps({"source_mode": "local", "app": {"local_path": "app"}}))
        self.env = dict(os.environ, GIT_AUTHOR_NAME="Test", GIT_COMMITTER_NAME="Test",
                        GIT_AUTHOR_EMAIL="test@example.org", GIT_COMMITTER_EMAIL="test@example.org")
        self.tpl = self.src / "python-service-template"
        pkg = 'name = "python-service-template"\nversion = "0.1.0"\n'
        files = {
            "startup.json": json.dumps(fixture("startup.example")),
            "template.json": '{"repository":"app","directory":"python-service-template","version":"1"}',
            "pyproject.toml": "[project]\n" + pkg,
            "uv.lock": "[[package]]\n" + pkg + 'source = { virtual = "." }\n',
            "src/service_app/application.py": 'app(title="python-service-template", version="0.1.0")',
            "scripts/package.py": 'archive = "python-service-template.tar.gz"',
            ".env.local": "INJECTED=must-never-export", ".env.example": "SERVER_PORT=15014",
            "Dockerfile": "FROM scratch\nCOPY . .", ".dockerignore": ".env*\n.startup\n.runtime\n",
            "service.sh": "exit 0\n", "service.ps1": "exit 0\n",
            "tests/test_service.py": "", "README.md": "# Service", "AGENTS.md": "# Rules",
            "docs/README.md": "# Docs", "docs/development.md": "", "docs/operations.md": "",
            "docs/feature-selection.md": "", "compose.yaml": "services: {}",
        }
        for name, body in files.items():
            dest = self.tpl / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_text(body, encoding="utf8")
        for name in ["python/README.md", "templates/service-feature-design.md"]:
            dest = self.src / "standards" / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_text("# 标准", encoding="utf8")
        self.commit_source()

    def commit_source(self):
        git(self.src, "add", ".")
        git(self.src, "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "fixture")

    def call(self, *args, code=0):
        proc = subprocess.run([sys.executable, "-B", CLI, *args], capture_output=True, env=self.env)
        result = (proc.stdout + proc.stderr).decode()
        self.assertEqual(proc.returncode, code, result)
        return result

    def new(self, layout="flat"):
        self.call("new", self.root, "--name", "Demo", "--base", "python-service", "--sources",
                  self.sources, "--layout", layout, "--port", "backend=15222")
        return self.root if layout == "flat" else self.root / "services/backend"

    def test_public_tree_and_git_guard(self):
        folder = self.new()
        tree = git(self.root, "ls-tree", "-r", "--name-only", "HEAD").splitlines()
        self.assertEqual([p for p in tree if p.startswith(".env")], [".env.example"])
        text = (folder / ".env.example").read_text("utf8")
        self.assertIn("PROJECT_ID=my-tool", text)
        self.assertIn("SERVER_PORT=15222", text)
        self.assertNotIn("must-never-export", text)
        (folder / ".env.local").write_text("SECRET=must-never-export")
        git(self.root, "add", "-f", ".env.local")
        result = self.call("doctor", self.root, code=1)
        self.assertIn("已跟踪", result)
        self.assertNotIn("must-never-export", result)

    def test_nested_ignore_failure_and_git_failure(self):
        folder = self.new("monorepo")
        self.assertIn("services/backend/.env.example", git(self.root, "ls-files"))
        (folder / ".gitignore").write_text("!.env.local\n")
        self.assertIn("未忽略", self.call("doctor", self.root, code=1))
        (folder / ".gitignore").write_text(".env.local\n")
        self.env["PATH"] = ""
        self.assertIn("Git 检查失败", self.call("doctor", self.root, code=1))

    def test_v1_mixed_source_does_not_create_target(self):
        doc = fixture("startup.example")
        doc["schema_version"] = 1
        (self.tpl / "startup.json").write_text(json.dumps(doc))
        self.commit_source()
        self.assertIn("v2", self.call("new", self.root, "--name", "Demo", "--base", "python-service",
                                      "--sources", self.sources, code=1))
        self.assertFalse(self.root.exists())
