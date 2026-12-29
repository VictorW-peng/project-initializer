"""Exercise generated scripts in an isolated project without real services."""
import os
import json
from pathlib import Path
import sys
import runpy
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from project_init.common import read_json, write_json, write_text
from project_init.plan import project_plan, startup_plan
from project_init.source import git
from project_init import startup
from project_init.root_assets import render

def setting(key, **fields):
    spec = dict(key=key, kind="secret", sensitive=True, scope="runtime", when={}, required="blocking",
                sources={k: ["process", "environment_private"] for k in ("native", "compose", "deployment")},
                purpose="test", remedy="configure", defaults={}, empty_allowed=False)
    return {**spec, **fields}


def declaration(template, inputs):
    data = read_json(Path(__file__).resolve().parents[1] / "docs/startup/startup.example.json")
    data.update(template=template, tools=[{"name": "python", "version": "3.13.x"}],
                actions=["check", "install", "start", "stop", "status"])
    if template in ("java-backend", "python-backend", "agent"):
        data.update(profile="agent" if template == "agent" else "application",
                    database=dict(engine="postgresql", domains=["app"], revisions=[], privileges=[],
                                  timing="prepare", rollback="restore", dba="README.md"))
        data["actions"].append("prepare")
        data["inputs"] += json.loads((Path(__file__).resolve().parents[1] / "docs/startup/inputs.example.json").read_bytes())[:9]
    elif template == "react-frontend":
        data["profile"] = "frontend"
        from project_init.startup_contract import DERIVE
        for key in ("PUBLIC_PATH", "API_PROXY_TARGET", "AGENT_PROXY_TARGET"):
            data["inputs"].append(setting(key, kind="string", sensitive=False, derive=DERIVE[key]))
    data["inputs"].extend(inputs)
    return data


class ScriptFixture(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "project with spaces"
        self.root.mkdir()
        git(self.root, "init", "-q")
        self.environment = patch.dict(os.environ, {k: v for k, v in os.environ.items()
                                                  if k.upper() in {"PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME",
                                                                   "COMSPEC", "USERPROFILE", "PATHEXT"}}, clear=True)
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def generate(self, base, caps=(), inputs=None, database=None, **options):
        plan = project_plan(self.root, "Demo", base, caps, project_id="demo", **options)
        plan["startup"] = startup_plan(plan, database)
        self.plan = plan
        self.folders = {}
        for role, part in plan["components"].items():
            folder = self.folders[role] = self.root / part["dir"]
            data = declaration(part["template"], (inputs or {}).get(role, []))
            startup.apply_identity(folder, plan, role, data, write=True)
            for name in ("service.ps1", "service.sh", "uv.lock", "pyproject.toml", "package.json",
                         "package-lock.json", "pom.xml", ".npmrc"):
                write_text(folder / name, "# isolated fixture\n")
        write_json(self.root / "project-manifest.json", plan)
        render(self.root, plan)
        scripts = self.root / "scripts"
        with patch.object(sys, "path", [str(scripts), *sys.path]):
            self.app = runpy.run_path(str(scripts / "startup.py"))["run"].__globals__

    def command(self, action, *roles, env="local"):
        return self.app["run"](SimpleNamespace(action=action, roles=list(roles) or list(self.app["PLAN"]["components"]),
                                               env=env, json=True))

    def record(self, role):
        return self.app["resolve"](role, self.app["declarations"]()[role],
                                   SimpleNamespace(roles=[role], env="local"))


class GeneratedScripts(ScriptFixture):
    def test_versions_and_node_prefix(self):
        self.generate("react-frontend")
        for version, valid in (("v24.18.0", True), ("v22.5.1", True), ("v20.22.0", False),
                               ("v25.0.0", False), ("unknown 22.5.1", False)):
            result = SimpleNamespace(stdout=version.encode(), stderr=b"", returncode=0)
            with patch("shutil.which", return_value="node"), patch("subprocess.run", return_value=result):
                self.assertEqual(self.app["has_tool"]({"name": "node", "version": ">=22 <25"}), valid)
        self.assertTrue(self.app["matches"]("3.13.2", ">=3.13 <3.14"))
        self.assertFalse(self.app["matches"]("3.14.0", ">=3.13 <3.14"))

    def test_argv_no_secrets_and_admin_input_only_for_owner(self):
        self.generate("java-react", ["agent"])
        os.environ.update(DATABASE_PASSWORD="process-secret", FIRST_ADMIN_FILE="one-use",
                          OPENAI_API_KEY="agent-only", MAVEN_ARGS="--offline", PSMODULEPATH="other-shell")
        for role in ("agent", "backend", "frontend"):
            rec = self.record(role)
            for action in ("prepare", "start", "status", "install"):
                with patch("subprocess.run", return_value=SimpleNamespace(returncode=1, stdout=b"")) as runner:
                    self.app["invoke"](rec, action)
                argv = runner.call_args.args[0]
                env = runner.call_args.kwargs["env"]
                self.assertNotIn("PSMODULEPATH", env)
                self.assertNotIn("process-secret", str(argv))
                self.assertEqual("FIRST_ADMIN_FILE" in env, role == "backend" and action == "prepare")
                self.assertEqual("DATABASE_PASSWORD" in env, role != "frontend" and action in ("prepare", "start"))
                if role == "backend":
                    self.assertEqual(env["MAVEN_ARGS"], "--offline --settings .mvn/maven-settings.xml")
                if role != "agent":
                    self.assertNotIn("OPENAI_API_KEY", env)
        os.environ["MAVEN_ARGS"] = "--offline -Dunreviewed=true"
        rec = self.record("backend")
        with patch("subprocess.run", return_value=SimpleNamespace(returncode=1, stdout=b"")) as runner:
            self.app["invoke"](rec, "install")
        self.assertNotIn("MAVEN_ARGS", runner.call_args.kwargs["env"])

    def test_offline_check_and_start_do_not_install_when_missing(self):
        self.generate("python-backend")
        with patch.dict(self.app, {"status": lambda r: dict(state="stopped", source="unknown")}):
            calls = []
            with patch.dict(self.app, {"invoke": lambda r, a, *args: (calls.append(a) or 1, "")}):
                for action in ("check", "start"):
                    code, result = self.command(action)
                    self.assertEqual(code, 1)
                    self.assertIn("DATABASE_PASSWORD", result["services"]["backend"]["missing"])
                self.assertEqual(calls, [])

    def test_explicit_empty_process_and_external_selection(self):
        self.generate("python-service", ["algorithm"], {"backend": [setting("CUSTOM_SECRET")]})
        private = self.folders["backend"] / ".env.local"
        write_text(private, "CUSTOM_SECRET=file-only\n")
        os.environ["CUSTOM_SECRET"] = ""
        rec = self.record("backend")
        self.assertEqual(rec.value("CUSTOM_SECRET"), "")
        self.assertIn("CUSTOM_SECRET", self.app["blockers"](rec))
        self.assertNotIn("file-only", str(rec.events))
        os.environ["APP_ENV_FILE"] = str(private)
        with self.assertRaises(self.app["ProtocolError"]):
            self.command("check")
        os.environ.pop("APP_ENV_FILE")
        os.environ["ALGORITHM_APP_ENV_FILE"] = "not-present"
        self.command("check", "backend")
        with self.assertRaises(ValueError):
            self.command("check", "algorithm")

    def test_nonsecret_receipt_cannot_hide_removed_dependencies(self):
        self.generate("react-frontend")
        rec = self.record("frontend")
        folder = self.folders["frontend"] / "node_modules"
        marker = folder / (".windows-dependencies.json" if os.name == "nt" else ".linux-dependencies")
        write_text(marker, "installed")
        write_text(folder / "vite/bin/vite.js", "fixture")
        with patch.dict(self.app, {"invoke": lambda *_: (0, "")}):
            self.assertEqual(self.app["install"](rec, False), "installed")
            self.assertEqual(self.app["install"](rec, True), "installed")
            marker.unlink()
            self.assertEqual(self.app["install"](rec, True), "install_required")

    def test_sqlite_is_local_only(self):
        self.generate("none", ["agent"], database="sqlite")
        data = read_json(self.folders["agent"] / "startup.json")
        storage = next(i for i in data["inputs"] if i["key"] == "DATABASE_TYPE")
        self.assertEqual(storage["defaults"], {"local": "sqlite", "test": "postgresql", "production": "postgresql"})

    def test_tls_and_environment_only_approval(self):
        self.generate("python-backend", inputs={"backend": [setting("DATABASE_SSL_ROOT_CERT", sensitive=False,
                                                                   kind="file", required="optional")]})
        os.environ["DATABASE_SSL_MODE"] = "verify-full"
        self.assertIn("DATABASE_SSL_ROOT_CERT", self.app["blockers"](self.record("backend")))
        for env in ("test", "production"):
            with self.subTest(env=env):
                self.command("check", env=env)
                self.assertFalse((self.folders["backend"] / f".env.{env}").exists())
        with self.assertRaises(self.app["ProtocolError"]):
            self.command("start", env="production")
