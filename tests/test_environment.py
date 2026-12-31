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
    def test_checked_rejects_windows_anchors(self):
        from pathlib import PureWindowsPath
        from unittest.mock import patch
        from project_init import environment

        with patch.object(environment, "Path", PureWindowsPath):
            for name in ("/Users", r"\Users", "C:Users", "C:/Users", "../Users"):
                with self.subTest(name=name), self.assertRaisesRegex(ValueError, "配置路径越界"):
                    environment.checked(PureWindowsPath("C:/project"), name)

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

    def test_controlled_slots_and_actions_cannot_be_replaced(self):
        for mutation in ("derive", "action", "business", "generation"):
            doc = fixture("startup.example")
            if mutation == "derive":
                doc["inputs"][0].pop("derive")
            elif mutation == "action":
                doc["actions"].remove("status")
            else:
                reserved = fixture("inputs.example")[10]
                if mutation == "business":
                    doc["business_inputs"].append(reserved)
                else:
                    reserved.pop("generate")
                    doc["inputs"].append(reserved)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                contract.parse(json.dumps(doc), "python-service", schema())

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
            "docs/feature-selection.md": "",
            "compose.yaml": 'services:\n  app:\n    ports:\n      - "127.0.0.1:15014:${SERVER_PORT:-15014}"\n',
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
        self.assertIn("127.0.0.1:15222:${SERVER_PORT:-15014}", (folder / "compose.yaml").read_text("utf8"))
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

    def test_root_git_diagnostics_are_actionable_and_redacted(self):
        folder = self.new()
        private = folder / ".env.local"
        private.write_text("SECRET=never-log-this")
        ignore = self.root / ".gitignore"
        original = ignore.read_bytes()

        def check(reason, message, path, **environment):
            index = git(self.root, "ls-files", "--stage")
            for action in ("update", "check", "start"):
                for output in (["--json"], []):
                    with self.subTest(action=action, reason=reason, output=output):
                        result = subprocess.run([sys.executable, "-B", self.root / "scripts/startup.py",
                                                 action, *output], cwd=self.root, env=dict(self.env, **environment),
                                                capture_output=True, encoding="utf8")
                        self.assertEqual(result.returncode, 1)
                        self.assertEqual(result.stderr, "")
                        text = result.stdout
                        if output:
                            data = json.loads(text)
                            self.assertEqual(data["error"], reason)
                            text = data["reason"]
                        self.assertIn(message, text)
                        if path:
                            self.assertIn(path, text)
                        self.assertNotIn("never-log-this", text)
                        self.assertNotIn(str(self.root), text)
            self.assertEqual(private.read_text(), "SECRET=never-log-this")
            self.assertEqual(index, git(self.root, "ls-files", "--stage"))

        check("git_unavailable", "Git 检查失败", None, PATH="")
        ignore.write_bytes(original + b"\n!.env.local\n")
        check("not_ignored", "未忽略", ".env.local")
        ignore.write_bytes(original)
        git(self.root, "add", "-f", ".env.local")
        check("tracked_private", "已跟踪", ".env.local")
        unknown = folder / ".env.0never-log-this"
        unknown.write_text("private")
        git(self.root, "add", "-f", unknown.name)
        with self.assertRaisesRegex(ValueError, "^私有路径 已跟踪") as blocked:
            from project_init.environment import guard
            guard(self.root, json.loads((self.root / "project-manifest.json").read_bytes()))
        self.assertNotIn("never-log-this", str(blocked.exception))

    def test_env_git_diagnostics_and_untrusted_names(self):
        folder = self.new("monorepo")
        private = folder / ".env.local"
        private.write_bytes(b"TOKEN=never-log-this\n")

        def check(*expected):
            for flag in ([], ["--apply"]):
                with self.subTest(expected=expected, flag=flag):
                    output = self.call("env", self.root, "--json", *flag, code=1)
                    for text in expected:
                        self.assertIn(text, output)
                    self.assertNotIn("never-log-this", output)

        self.env["PATH"] = ""
        check("Git 检查失败")
        self.env["PATH"] = os.environ["PATH"]
        ignore = folder / ".gitignore"
        original = ignore.read_bytes()
        ignore.write_bytes(original + b"\n!.env.local\n")
        check("未忽略", "services/backend/.env.local")
        ignore.write_bytes(original)
        for name, safe in ((".env.local", "services/backend/.env.local"), (".env.never-log-this", "私有路径"),
                           (".startup/never-log-this", "services/backend/.startup"),
                           (".runtime/never-log-this", "services/backend/.runtime")):
            path = folder / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("TOKEN=never-log-this")
            git(self.root, "add", "-f", str(path))
            check("已跟踪", safe)
            git(self.root, "reset", "-q", "--", str(path))
        private.write_bytes(b"TOKEN=never-log-this\xff")
        check("私有配置读取或写入失败")
        (self.root / ".git").rename(self.base / "detached-index")
        check("Git 根目录无效")

    def test_doctor_rejects_project_without_git(self):
        self.new()
        (self.root / ".git").rename(self.root.parent / "detached-index")
        self.assertIn("Git 根目录无效", self.call("doctor", self.root, code=1))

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
        from unittest.mock import patch
        with patch("secrets.token_urlsafe", side_effect=AssertionError("read-only must not generate")):
            preview = sync(self.root, plan, data)
        self.assertFalse(agent.exists())
        self.assertFalse((self.root / ".startup").exists())
        self.assertFalse(preview["agent"].blocked)
        result = sync(self.root, plan, data, True)
        for role in data:
            self.assertEqual(preview[role].events, result[role].events)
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
        self.assertTrue(sync(self.root, plan, data)["agent"].blocked)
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

    def test_finalize_reports_committed_metadata_on_local_conflict(self):
        folder = self.new()
        local = folder / ".env.local"
        original = local.read_bytes() + b"\nBIZ_TITLE=never-log-this\nBIZ_LABEL=custom\n"
        local.write_bytes(original)
        (self.tpl / "README.md").write_text("updated template")
        self.commit_source()
        sha = git(self.src, "rev-parse", "HEAD").strip()
        args = ["backend", "--target", self.root, "--sources", self.sources]
        self.call("template-sync", *args, "--to", sha)
        output = self.call("template-finalize", *args, "--commit", sha, code=1)
        self.assertNotIn("never-log-this", output)
        self.assertEqual(json.loads((self.root / "project-manifest.json").read_bytes())
                         ["components"]["backend"]["source_commit"], sha)
        result = json.loads(output)
        self.assertEqual(result["commit"], sha)
        self.assertTrue(result["doctor"]["ok"])
        self.assertIn("rename_conflict", {e["status"] for e in result["local_changes"]})
        self.assertEqual(local.read_bytes(), original)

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

    def dev(self, *args, code=0):
        proc = subprocess.run([sys.executable, "-B", self.root / "scripts/startup.py", *args, "--json"],
                              cwd=self.root, env=self.env, capture_output=True)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        return json.loads(proc.stdout)

    def test_development_entry_and_protocol(self):
        self.new()
        result = self.dev("help")
        self.assertEqual(set(result["commands"]), {"start", "stop", "restart", "status",
                                                  "logs", "check", "update", "help"})
        self.assertEqual(self.dev("check", "--services", "no-such-role", code=2)["status"], "failed")
        self.env["APP_ENV"] = "test"
        self.dev("start", "local", code=2)
        self.env["APP_ENV"] = ""
        self.dev("check", code=2)

    def test_idle_loopback_is_stopped_and_unresponsive_listener_is_conflict(self):
        import socket

        folder = self.new()
        (folder / "service.ps1").write_text('"Service is not running."\nexit 3\n')
        (folder / "service.sh").write_text('echo "Service is not running."\nexit 3\n')
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            self.env["SERVER_PORT"] = str(listener.getsockname()[1])
            self.assertEqual(self.dev("status")["services"]["backend"]["state"], "stopped")
            listener.listen()
            self.assertEqual(self.dev("status", code=1)["services"]["backend"]["state"], "conflict")

    def test_ide_identity_is_verified_and_never_stopped(self):
        import http.server
        import threading

        class IDE(http.server.BaseHTTPRequestHandler):
            project = "my-tool"

            def do_GET(self):
                self.send_response(200)
                self.send_header("X-App-Service", "python-service")
                self.send_header("X-App-Env", "local")
                self.send_header("X-App-Project", self.project)
                self.end_headers()
                self.wfile.write(b'{"status":"UP"}')

            def log_message(self, *args):
                pass

        folder = self.new()
        for ext in ("sh", "ps1"):
            (folder / ("service." + ext)).write_text(
                'if [ "$1" = status ]; then echo "Service is stopped."; else echo bad >> calls; fi\n'
                if ext == "sh" else
                'if ($args[0] -eq "status") { "Service is stopped." } else { "bad" >> calls }\n')
        with http.server.HTTPServer(("127.0.0.1", 0), IDE) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                self.env["SERVER_PORT"] = str(server.server_port)
                self.assertEqual(self.dev("start")["services"]["backend"]["source"], "external")
                self.dev("stop")
                IDE.project = "other"
                self.assertEqual(self.dev("start", code=1)["services"]["backend"]["state"], "conflict")
                self.assertFalse((folder / "calls").exists())
            finally:
                server.shutdown()
                thread.join()

    def test_update_installs_by_lock_and_reports_independent_failures(self):
        for ext, body in {
            "ps1": '''if ($args[0] -eq "install") {
    New-Item -Force -ItemType Directory .venv-windows/Scripts | Out-Null
    "python" > .venv-windows/Scripts/python.exe
    "install" >> calls
    "private-test-value"
    if ($PWD.Path.EndsWith("algorithm")) { exit 1 }
    exit 0
}
"Service is stopped."
''',
            "sh": '''if [ "$1" = install ]; then
  mkdir -p .venv/bin
  touch .venv/bin/python
  echo install >> calls
  echo private-test-value
  case "$PWD" in */algorithm) exit 1 ;; esac
else echo "Service is stopped."; fi
'''}.items():
            (self.tpl / ("service." + ext)).write_text(body)
        doc = fixture("startup.example")
        doc["tools"] = [{"name": "python", "version": "3.13.x"}]
        (self.tpl / "startup.json").write_text(json.dumps(doc))
        self.commit_source()
        folder = self.new("monorepo")
        self.call("add", "algorithm", "--target", self.root, "--sources", self.sources)
        self.dev("check", code=1)
        self.assertFalse((folder / "calls").exists())
        first = self.dev("update", code=1)
        self.assertEqual(first["services"]["algorithm"]["state"], "failed")
        self.assertNotIn("private-test-value", str(first))
        before = (folder / "calls").read_bytes()
        self.dev("update", "--services", "backend")
        self.assertEqual(before, (folder / "calls").read_bytes())
        (folder / "uv.lock").write_bytes((folder / "uv.lock").read_bytes() + b"# changed\n")
        self.dev("check", "--services", "backend", code=1)
        self.dev("update", "--services", "backend")
        self.assertNotEqual(before, (folder / "calls").read_bytes())

    def test_runtime_plan_tampering_is_rejected_offline(self):
        self.new()
        path = self.root / "scripts/startup.py"
        text = path.read_text("utf8")
        path.write_text(text.replace("'/health'", "'/wrong'"), "utf8")
        self.assertIn("startup.py", self.call("doctor", self.root, code=1))

    def test_real_launchers_scoped_help(self):
        import shutil
        self.new()
        shells = []
        if os.name == "nt":
            shells.append(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                           self.root / "scripts/dev.ps1", "help", "-services", "backend", "-json"])
        bash = os.getenv("TEST_BASH") if os.name == "nt" else shutil.which("bash")
        if bash:
            shells.append([bash, self.root / "scripts/dev.sh", "help", "--services", "backend", "--json"])
        for argv in shells:
            with self.subTest(shell=argv[0]):
                result = subprocess.run(argv, env=self.env, capture_output=True, cwd=self.base)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout)["services"], ["backend"])

    def test_external_selection_and_test_environment_never_written(self):
        folder = self.new()
        test = folder / ".env.test"
        test.unlink()
        self.env["APP_ENV"] = "test"
        self.env["APP_ENV_FILE"] = str(self.base / "missing")
        self.dev("check", code=1)
        self.assertFalse(test.exists())
        external = self.base / "outside"
        external.write_text("SERVER_HOST=192.0.2.1\nSERVER_PORT=15222\n")
        self.env["APP_ENV_FILE"] = str(external)
        result = self.dev("check", code=1)
        self.assertFalse(result["services"]["backend"]["missing"])
        self.assertFalse(test.exists())
        self.assertEqual(external.read_text(), "SERVER_HOST=192.0.2.1\nSERVER_PORT=15222\n")
