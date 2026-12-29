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
            ".gitignore": ".env*\n!.env.example\n",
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

    def test_private_plan_is_read_only_and_redacted(self):
        folder = self.new()
        path = folder / ".env.local"
        path.write_bytes(b"# user\r\nBIZ_TITLE='abc#secret=1'\r\nUNKNOWN=hidden\r\n")
        before = path.read_bytes()
        output = self.call("env", self.root, "--json")
        self.assertEqual(before, path.read_bytes())
        self.assertNotIn("secret=1", output)
        self.assertNotIn("hidden", output)
        self.assertIn("rename", output)
        self.assertIn("UNKNOWN", output)
        self.assertTrue(json.loads(output)["changes"])

    def test_clone_seed_rename_and_sync_twice(self):
        folder = self.new()
        for env in ("local", "test", "production"):
            self.assertTrue((folder / (".env." + env)).exists(), env)
        self.assertNotIn("127.0.0.1", (folder / ".env.production").read_text())
        clone = self.base / "clone"
        git(self.base, "clone", "-q", str(folder), str(clone))
        path = clone / ".env.local"
        self.assertFalse(path.exists())
        self.call("env", clone, "--apply")
        self.assertTrue(path.exists())
        path.write_bytes(b"# user\r\nBIZ_TITLE='abc#secret=1'\r\nSERVER_PORT=5000\r\n")
        output = self.call("env", clone, "--apply")
        self.assertNotIn("secret=1", output)
        first = path.read_bytes()
        self.assertTrue(first.startswith(b"# user\r\nBIZ_LABEL='abc#secret=1'\r\nSERVER_PORT=5000\r\n"))
        self.call("env", clone, "--apply")
        self.assertEqual(first, path.read_bytes())
        self.assertFalse(git(clone, "status", "--porcelain"))
        path.write_bytes(first + b"BIZ_TITLE=\r\n")
        self.assertIn("rename_conflict", self.call("env", clone, "--apply", code=1))
        self.assertEqual(first + b"BIZ_TITLE=\r\n", path.read_bytes())

    def test_shared_target_and_secret_lifecycle(self):
        from project_init.environment import sync
        from project_init.plan import project_plan, startup_plan
        self.root.mkdir()
        git(self.root, "init", "-q")
        (self.root / ".gitignore").write_text(".env*\n.startup/\n.runtime/\n")
        plan = project_plan(self.root, "Demo", "java-backend", ("agent",))
        plan["startup"] = startup_plan(plan)
        data = {}
        for role in ("backend", "agent"):
            doc = fixture("startup.example")
            doc["inputs"].extend(fixture("inputs.example"))
            data[role] = doc
        (self.root / "services/backend").mkdir(parents=True)
        backend = self.root / "services/backend/.env.local"
        agent = self.root / "services/agent/.env.local"
        backend.write_text("DATABASE_HOST=infra\nDATABASE_USERNAME=first\nDATABASE_PASSWORD='one#=%'\n")
        result = sync(self.root, plan, data, True)
        self.assertNotIn("one#=", repr([r.events for r in result.values()]))
        a = contract.parse_env(agent.read_text("utf8"))
        b = contract.parse_env(backend.read_text("utf8"))
        self.assertEqual(a["DATABASE_PASSWORD"], "one#=%")
        self.assertEqual(a["DATABASE_HOST"], "infra")
        self.assertEqual(a["AGENT_BRIDGE_TOKEN"], b["AGENT_BRIDGE_TOKEN"])
        self.assertNotEqual(b["TOKEN_SECRET"], b["AGENT_BRIDGE_TOKEN"])
        self.assertNotIn(b["AGENT_BRIDGE_TOKEN"], agent.with_name(".env.test").read_text("utf8"))
        self.assertNotIn(b["AGENT_BRIDGE_TOKEN"], (agent.parent / ".startup/sync-local.json").read_text())
        agent.write_text(agent.read_text("utf8").replace("first", "conflicting"), encoding="utf8")
        before = agent.read_bytes()
        self.assertTrue(sync(self.root, plan, data, True)["agent"].blocked)
        self.assertEqual(before, agent.read_bytes())
        agent.unlink()
        self.assertTrue(sync(self.root, plan, data, True)["agent"].blocked)
        self.assertFalse(agent.exists())

    def test_interrupted_write_resumes_preserving_manual_edits(self):
        folder = self.new()
        marker = folder / ".startup/pending.json"
        marker.write_text('[".env.local",".startup/sync-local.json"]')
        path = folder / ".env.local"
        path.write_bytes(b"SERVER_PORT=15000\n")
        self.assertIn("recovered", self.call("env", folder, "--apply"))
        self.assertFalse(marker.exists())
        self.assertIn("SERVER_PORT=15000", path.read_text("utf8"))

    def test_add_and_upgrade_preserve_local_and_business_inputs(self):
        parent = self.new("monorepo")
        local = parent / ".env.local"
        local.write_bytes(local.read_bytes() + b"\nBIZ_LABEL='mine#1'\n")
        original = local.read_bytes()
        self.call("add", "algorithm", "--target", self.root, "--sources", self.sources)
        self.assertTrue((self.root / "services/algorithm/.env.local").exists())
        self.assertEqual(original, local.read_bytes())
        path = parent / "startup.json"
        data = json.loads(path.read_bytes())
        data["business_inputs"][0]["purpose"] = "自定义标题"
        path.write_text(json.dumps(data), encoding="utf8")
        example = parent / ".env.example"
        example.write_text(example.read_text("utf8").replace("业务标签", "自定义标题"), encoding="utf8")
        incoming = fixture("startup.example")
        incoming["inputs"].append(dict(incoming["business_inputs"][0], key="REQUEST_TAG",
                                        purpose="请求标签", renamed_from="OLD_REQUEST_TAG"))
        (self.tpl / "startup.json").write_text(json.dumps(incoming))
        self.commit_source()
        sha = git(self.src, "rev-parse", "HEAD").strip()
        args = ["backend", "--target", self.root, "--sources", self.sources]
        self.call("template-sync", *args, "--to", sha)
        actual = json.loads(path.read_bytes())
        self.assertEqual(actual["business_inputs"], data["business_inputs"])
        self.assertIn("请求标签", example.read_text("utf8"))
        self.assertEqual(actual["inputs"][-1]["key"], "REQUEST_TAG")
        self.assertEqual(original, local.read_bytes())
        self.call("template-finalize", *args, "--commit", sha)
        self.assertIn(b"# REQUEST_TAG=", local.read_bytes())
        self.assertIn(b"BIZ_LABEL='mine#1'", local.read_bytes())

    def test_development_compose_and_production_isolation(self):
        folder = self.new()
        dev = (folder / "deploy/compose.dev.yaml").read_text("utf8")
        prod = (folder / "deploy/compose.yaml").read_text("utf8")
        self.assertIn("APP_ENV_FILE: /run/config/local.env", dev)
        self.assertIn("../.env.local", dev)
        self.assertIn("APP_ENV: production", prod)
        self.assertNotIn("env_file:", prod + dev)
        self.assertNotIn("DATABASE_", prod + dev)
        self.assertNotIn(".env.", prod)
        self.assertIn("APP_ENV_FILE", (folder / "deploy/compose.backend.file.yaml").read_text("utf8"))
