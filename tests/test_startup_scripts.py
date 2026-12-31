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
        if template == "agent":
            next(i for i in data["inputs"] if i["key"] == "DATABASE_TYPE")["choices"] = ["postgresql", "sqlite"]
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

    def generate(self, base, caps=(), inputs=None, database=None, *, separate=False, **options):
        plan = project_plan(self.root, "Demo", base, caps, project_id="demo", **options)
        plan["startup"] = startup_plan(plan, database, separate)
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

    def shared_fixture(self):
        self.generate("python-react", ["agent"], {
            "backend": [setting("AUTH_WEB_ORIGINS", sensitive=False, kind="string", derive="web_origins")],
            "agent": [setting("AGENT_BRIDGE_BASE_URL", sensitive=False, kind="url", derive="bridge_base_url")]})

    def test_external_backend_supplies_shared_inputs_without_writes(self):
        bridge = setting("AGENT_BRIDGE_TOKEN", generate="bridge")
        self.generate("python-react", ["agent"], {
            "backend": [bridge],
            "agent": [bridge, setting("AGENT_BRIDGE_BASE_URL", sensitive=False, kind="url",
                                      derive="bridge_base_url")]})
        backend = self.folders["backend"]
        external = backend / "config/backend.env"
        write_text(external, "SERVER_PORT=16700\nAGENT_BRIDGE_TOKEN=existing-token\n"
                   "DATABASE_HOST=infra\nDATABASE_PASSWORD=fixture-pass\n")
        write_text(backend / ".env.local", "SERVER_PORT=16000\n")
        before = external.read_bytes()
        os.environ["BACKEND_APP_ENV_FILE"] = "config/backend.env"
        with patch.dict(self.app, {"check_or_install": lambda *_: dict(state="ok")}):
            for roles in (("agent",), ("backend", "agent")):
                code, result = self.command("update", *roles)
                self.assertEqual(code, 0, result)
                self.assertNotRegex(str(result), "existing-token|fixture-pass")
                peer = self.record("agent")
                self.assertEqual(peer.value("AGENT_BRIDGE_TOKEN"), "existing-token")
                self.assertEqual(peer.value("DATABASE_HOST"), "infra")
                self.assertEqual(peer.value("DATABASE_PASSWORD"), "fixture-pass")
                self.assertEqual(peer.value("AGENT_BRIDGE_BASE_URL"), "http://127.0.0.1:16700")
            write_text(external, "AGENT_BRIDGE_TOKEN=different\n")
            self.assertEqual(self.command("update", "agent")[0], 1)
            self.assertEqual(peer.path.read_bytes(), peer.original)
            write_text(external, before.decode())
        rec = self.record("backend")
        rec.put("SERVER_PORT", "16799", "test")
        self.app["commit"](self.root, self.plan, [rec])
        self.assertEqual(external.read_bytes(), before)
        self.assertEqual((backend / ".env.local").read_text(), "SERVER_PORT=16000\n")
        self.assertFalse((backend / ".startup/sync-local.json").exists())
        self.assertFalse((backend / ".env.test").exists())

    def test_scoped_updates_preserve_peer_ports(self):
        self.shared_fixture()
        checks = []
        def verify(rec, _):
            checks.append(rec.role)
            return {"state": "ok"}
        with patch.dict(self.app, {"check_or_install": verify}):
            for role, port in (("backend", 16700), ("frontend", 16010)):
                write_text(self.folders[role] / ".env.local", f"SERVER_PORT={port}\n")
            self.command("update")
            checks.clear()
            for role in ("frontend", "backend", "agent"):
                before = {k: (f / ".env.local").read_bytes() for k, f in self.folders.items()}
                self.command("update", role)
                self.assertEqual(before, {k: (f / ".env.local").read_bytes() for k, f in self.folders.items()})
            self.assertEqual(checks, ["frontend", "backend", "agent"])
        self.assertIn(":16010", self.record("backend").value("AUTH_WEB_ORIGINS"))
        self.assertIn(":16700", self.record("frontend").value("API_PROXY_TARGET"))
        self.assertIn(":16700", self.record("agent").value("AGENT_BRIDGE_BASE_URL"))

    def test_scoped_update_compares_partial_peer_without_touching_it(self):
        self.shared_fixture()
        backend = self.folders["backend"] / ".env.local"
        peer = self.folders["agent"] / ".env.local"
        write_text(backend, "DATABASE_HOST=infra\nSERVER_PORT=16712\n")
        write_text(peer, "# hand edited\nSERVER_PORT=16713\n")
        original = peer.read_bytes()
        called = []
        with patch.dict(self.app, {"check_or_install": lambda r, _: called.append(r.role) or dict(state="ok")}):
            code, result = self.command("update", "backend")
        self.assertEqual(code, 0, result)
        self.assertEqual(called, ["backend"])
        self.assertEqual(peer.read_bytes(), original)
        self.assertFalse((peer.parent / ".startup/sync-local.json").exists())

    def test_first_interactive_scope_records_peer_baseline_once(self):
        self.shared_fixture()
        prompts = []
        def answer(label):
            prompts.append(label.split()[1])
            return "tester" if label.split()[1] == "DATABASE_USERNAME" else ""
        def invoke(rec, action, *args):
            self.assertEqual(rec.role, "backend")
            return 1, ""
        with patch.dict(self.app, {"status": lambda r: dict(state="stopped", source="unknown"),
                                   "invoke": invoke, "check_or_install": lambda *_: dict(state="ok")}), \
                patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True), \
                patch("builtins.input", side_effect=answer), patch("getpass.getpass", return_value="private"):
            self.app["run"](SimpleNamespace(action="start", roles=["backend"], env="local", json=False))
            with self.subTest("R06"):
                self.assertEqual(prompts.count("DATABASE_USERNAME"), 1)
            self.assertFalse((self.folders["frontend"] / ".env.local").exists())
            peer = self.record("agent")
            self.assertEqual(peer.value("DATABASE_PASSWORD"), "private")
            self.assertIn("AGENT_BRIDGE_BASE_URL", peer.previous["derived"])
            backend = self.record("backend")
            write_text(backend.path, backend.text.replace("SERVER_PORT=" + backend.value("SERVER_PORT"),
                                                          "SERVER_PORT=16700"))
            self.command("update", "agent")
            self.assertIn(":16700", self.record("agent").value("AGENT_BRIDGE_BASE_URL"))

    def test_login_inputs_follow_session_owner_only(self):
        items = [setting("AUTH_LOGIN_MODE", sensitive=False, kind="string", derive="login_mode"),
                 setting("XJ_ENTRY_ENABLED", sensitive=False, kind="boolean"),
                 setting("XJ_PUBLIC_KEY_FILE", sensitive=False, kind="file", required="optional")]
        os.environ.update(AUTH_LOGIN_MODE="xinjing", XJ_ENTRY_ENABLED="true", XJ_PUBLIC_KEY_FILE="key.pem")
        for mode in ("local", "xinjing"):
            self.generate("python-react", ["agent"], {
                "backend": items, "agent": [dict(i, when={"light": ["true"]}) for i in items]
            }, login_mode=mode)
            for role in ("backend", "agent", "frontend"):
                with self.subTest(mode=mode, role=role):
                    rec = self.record(role)
                    owner = role == "backend" and mode == "xinjing"
                    self.assertEqual("XJ_PUBLIC_KEY_FILE" in self.app["blockers"](rec), owner)
                    with patch("subprocess.run", return_value=SimpleNamespace(returncode=1, stdout=b"")) as run:
                        self.app["invoke"](rec, "start")
                    for key in ("AUTH_LOGIN_MODE", "XJ_ENTRY_ENABLED", "XJ_PUBLIC_KEY_FILE"):
                        self.assertEqual(key in run.call_args.kwargs["env"], owner)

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

    def test_java_service_requires_maven_inputs(self):
        self.generate("java-service")
        rec = self.record("backend")
        self.assertFalse(self.app["dependencies_present"](rec))
        folder = self.folders["backend"] / ".runtime"
        if os.name == "nt":
            folder /= "windows"
        write_text(folder / "maven-inputs", "fixture")
        self.assertTrue(self.app["dependencies_present"](rec))

    def test_config_files_reject_linked_paths(self):
        self.generate("python-react", login_mode="xinjing", inputs={"backend": [
            setting("AUTH_LOGIN_MODE", sensitive=False, kind="string", derive="login_mode"),
            setting("XJ_ENTRY_ENABLED", sensitive=False, kind="boolean"),
            setting("XJ_PUBLIC_KEY_FILE", sensitive=False, kind="file", required="optional"),
            setting("DATABASE_SSL_ROOT_CERT", sensitive=False, kind="file", required="optional")]})
        folder = self.folders["backend"]
        file = folder / "config/test"
        write_text(file, "PROJECT_ID=demo\n")
        os.environ.update(DATABASE_SSL_MODE="verify-full", XJ_PUBLIC_KEY_FILE="config/test",
                          DATABASE_SSL_ROOT_CERT="config/test")
        keys = {"XJ_PUBLIC_KEY_FILE", "DATABASE_SSL_ROOT_CERT"}
        rec = self.record("backend")
        self.assertTrue(keys.isdisjoint(self.app["blockers"](rec)))
        for check, linked in (("is_junction", file.parent), ("is_symlink", file)):
            with self.subTest(check=check), patch.object(Path, check, lambda path: path == linked):
                self.assertTrue(keys.issubset(self.app["blockers"](rec)))
                for path in ("config/test", str(file)):
                    os.environ["APP_ENV_FILE"] = path
                    with self.assertRaises(ValueError):
                        self.record("backend")

    def test_sqlite_is_local_only(self):
        self.generate("none", ["agent"], database="sqlite")
        self.assertEqual(self.plan["startup"]["storage"], {"agent": "sqlite"})
        data = read_json(self.folders["agent"] / "startup.json")
        storage = next(i for i in data["inputs"] if i["key"] == "DATABASE_TYPE")
        self.assertEqual(storage["defaults"], {"local": "sqlite", "test": "postgresql", "production": "postgresql"})
        # Explicit standalone SQLite Agent starts locally without prompting for PostgreSQL credentials.
        running = set()

        def fake_status(rec):
            return dict(state="healthy" if rec.role in running else "stopped", source="managed")

        def fake_invoke(rec, action, *args):
            if action == "start":
                running.add(rec.role)
            return 0, ""

        with patch.dict(self.app, {"status": fake_status, "invoke": fake_invoke,
                                   "tools": lambda _: [], "install": lambda *_: "installed"}):
            code, result = self.command("start")
        self.assertEqual(code, 0, result)
        self.assertEqual(result["services"]["agent"]["state"], "healthy")
        self.assertEqual(self.record("agent").values["DATABASE_TYPE"], "sqlite")
        # Non-local test environment still requires PostgreSQL and rejects SQLite override.
        test_code, test_result = self.command("check", env="test")
        self.assertEqual(test_code, 1)
        self.assertIn("DATABASE_PASSWORD", test_result["services"]["agent"]["missing"])
        os.environ["DATABASE_TYPE"] = "sqlite"
        conflict_code, conflict_result = self.command("check", env="test")
        self.assertEqual(conflict_code, 1)
        self.assertEqual(conflict_result["services"]["agent"]["state"], "conflict")
        self.assertIn("DATABASE_TYPE", conflict_result["services"]["agent"]["keys"])
        os.environ.pop("DATABASE_TYPE")
        # Switching to PostgreSQL without credentials never falls back to SQLite.
        os.environ["DATABASE_TYPE"] = "postgresql"
        pg_code, pg_result = self.command("check")
        self.assertEqual(pg_code, 1)
        self.assertIn("DATABASE_PASSWORD", pg_result["services"]["agent"]["missing"])
        os.environ.pop("DATABASE_TYPE")
        # SSL verify-full does not block local SQLite, only PostgreSQL.
        os.environ["DATABASE_SSL_MODE"] = "verify-full"
        self.assertEqual(self.app["blockers"](self.record("agent")), [])
        os.environ.pop("DATABASE_SSL_MODE")

    def test_default_postgresql_and_combinations_never_auto_switch_to_sqlite(self):
        for database in (None, "postgresql"):
            with self.subTest(database=database):
                self.generate("none", ["agent"], database=database)
                self.assertEqual(self.plan["startup"]["storage"], {"agent": "postgresql"})
                data = read_json(self.folders["agent"] / "startup.json")
                storage = next(i for i in data["inputs"] if i["key"] == "DATABASE_TYPE")
                self.assertEqual(storage["defaults"], {"local": "postgresql", "test": "postgresql", "production": "postgresql"})
                with patch.dict(self.app, {"status": lambda r: dict(state="stopped", source="unknown"),
                                           "invoke": lambda *_: self.fail("must not start without PG credentials")}):
                    code, result = self.command("start")
                self.assertEqual(code, 1)
                self.assertIn("DATABASE_PASSWORD", result["services"]["agent"]["missing"])
                self.assertEqual(self.record("agent").values["DATABASE_TYPE"], "postgresql")

        for base, caps in (("react-frontend", ["agent"]), ("java-react", ["agent"]),
                           ("python-react", ["agent"]), ("none", ["agent", "algorithm"]),
                           ("python-service", ["agent"])):
            with self.subTest(base=base, caps=caps):
                plan = project_plan(self.root, "Demo", base, caps, project_id="demo")
                self.assertEqual(startup_plan(plan)["storage"]["agent"], "postgresql")
                with self.assertRaisesRegex(ValueError, "SQLite|数据库类型不支持"):
                    startup_plan(plan, "sqlite")
                self.generate(base, caps)
                os.environ["DATABASE_TYPE"] = "sqlite"
                try:
                    code, result = self.command("check", "agent")
                    self.assertEqual(code, 1)
                    self.assertEqual(result["services"]["agent"]["state"], "conflict")
                    self.assertIn("DATABASE_TYPE", result["services"]["agent"]["keys"])
                finally:
                    os.environ.pop("DATABASE_TYPE", None)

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


class SharedTerminal(ScriptFixture):
    password = "fixture-password#="

    def seed(self, separate=False):
        bridge = setting("AGENT_BRIDGE_TOKEN", generate="bridge")
        self.generate("python-react", ["agent"], {
            "backend": [bridge],
            "agent": [bridge, setting("AGENT_BRIDGE_BASE_URL", sensitive=False, kind="url",
                                      derive="bridge_base_url")]
        }, separate=separate)
        # Match the database username suggestion used by both shipping templates.
        for role in ("backend", "agent"):
            folder = self.folders[role]
            data = read_json(folder / "startup.json")
            next(i for i in data["inputs"] if i["key"] == "DATABASE_USERNAME")["derive"] = "database_user"
            startup.apply_identity(folder, self.plan, role, data, write=True)
        startup.local(self.root, self.plan, apply=True)

    def start(self, answers=None, *, password=True, success=True, check_all=True):
        running = set()
        def status(rec):
            self.assertNotEqual(rec.role, "agent")
            return dict(state="healthy" if rec.role in running else "stopped", source="managed")

        def invoke(rec, action, *args):
            self.assertNotEqual(rec.role, "agent")
            if action == "start":
                running.add(rec.role)
            return 0, ""

        self.prompts = []
        def answer(label):
            key = label.split()[1]
            self.prompts.append(key)
            return (answers or {}).get(key, "")

        with patch.dict(self.app, {"status": status, "invoke": invoke,
                                   "tools": lambda _: [], "install": lambda *_: "installed"}), \
                patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True), \
                patch("builtins.input", side_effect=answer), patch("getpass.getpass", return_value=self.password) as ask:
            code, result = self.app["run"](SimpleNamespace(action="start", roles=["backend", "frontend"],
                                                           env="local", json=False))
            self.assertNotIn(self.password, str(result))
            self.assertEqual(ask.call_count, int(password))
            self.assertEqual(code, int(not success), result)
            self.assertEqual(running, {"backend", "frontend"} if success else set())
            if success and check_all:
                check, report = self.command("check")
                self.assertNotIn(self.password, str(report))
                self.assertEqual(check, 0, report)
            return result

    def test_preseeded_custom_connection(self):
        self.seed()
        peer = self.record("agent")
        write_text(peer.path, peer.text + "# preserve\nBIZ_LABEL=mine\n")
        backend = self.record("backend")
        write_text(backend.path, backend.text.replace("SERVER_PORT=" + backend.value("SERVER_PORT"),
                                                       "SERVER_PORT=16700"))
        answers = dict(DATABASE_HOST="10.20.30.40", DATABASE_PORT="5544", DATABASE_NAME="infra_db",
                       DATABASE_USERNAME="infra_user", DATABASE_SSL_MODE="require")
        self.start(answers)
        for role in ("backend", "agent"):
            rec = self.record(role)
            for key, value in answers.items():
                self.assertEqual(rec.values[key], value)
            self.assertEqual(rec.values["DATABASE_PASSWORD"], self.password)
            self.assertNotIn("DATABASE_PASSWORD", rec.previous["pending"])
            self.assertNotIn(self.password, str(rec.previous))
        self.assertTrue(rec.text.endswith("# preserve\nBIZ_LABEL=mine\n"))
        self.assertEqual(rec.value("AGENT_BRIDGE_BASE_URL"), peer.value("AGENT_BRIDGE_BASE_URL"))
        self.assertEqual(rec.previous["derived"]["AGENT_BRIDGE_BASE_URL"], peer.value("AGENT_BRIDGE_BASE_URL"))
        startup.local(self.root, self.plan, apply=True)
        self.assertIn(":16700", self.record("agent").value("AGENT_BRIDGE_BASE_URL"))

    def test_preseeded_password_only(self):
        self.seed()
        self.start()
        for role in ("backend", "agent"):
            rec = self.record(role)
            self.assertEqual(rec.values["DATABASE_PASSWORD"], self.password)
            self.assertNotIn("DATABASE_PASSWORD", rec.previous["pending"])
        self.start(password=False)

    def test_conflict_and_explicit_blank_do_not_write_or_prompt(self):
        self.seed()
        peer = self.record("agent")
        for mutation in ("DATABASE_HOST=private-infra", "DATABASE_PASSWORD="):
            with self.subTest(mutation=mutation):
                if mutation.endswith("="):
                    text = peer.text.replace("# DATABASE_PASSWORD=", mutation)
                else:
                    text = peer.text.replace("DATABASE_HOST=127.0.0.1", mutation)
                write_text(peer.path, text)
                def snapshot():
                    return {p: p.read_bytes() for d in self.folders.values()
                            for p in (d / ".env.local", d / ".startup/sync-local.json")}
                before = snapshot()
                result = self.start(password=False, success=False)
                self.assertEqual(result["services"]["backend"]["state"], "conflict")
                self.assertNotIn("private-infra", str(result))
                self.assertEqual(self.prompts, [])
                self.assertEqual(before, snapshot())

    def test_existing_custom_values_and_process_overrides_are_not_replaced(self):
        self.seed()
        for role in ("backend", "agent"):
            rec = self.record(role)
            write_text(rec.path, rec.text.replace("DATABASE_HOST=127.0.0.1", "DATABASE_HOST=custom"))
        os.environ["DATABASE_NAME"] = "process_only"
        self.start({"DATABASE_HOST": "wrong", "DATABASE_NAME": "wrong"})
        self.assertNotIn("DATABASE_HOST", self.prompts)
        self.assertNotIn("DATABASE_NAME", self.prompts)
        for role in ("backend", "agent"):
            rec = self.record(role)
            self.assertEqual(rec.values["DATABASE_HOST"], "custom")
            self.assertEqual(rec.values["DATABASE_NAME"], "demo_local")
            self.assertNotIn("process_only", rec.text)
            self.assertEqual(rec.values["DATABASE_PASSWORD"], self.password)

    def test_existing_shared_password_is_reused(self):
        self.seed()
        peer = self.record("agent")
        write_text(peer.path, peer.text.replace("# DATABASE_PASSWORD=", "DATABASE_PASSWORD=existing"))
        original = peer.path.read_bytes()
        self.start(password=False)
        self.assertEqual(peer.path.read_bytes(), original)
        self.assertEqual(self.record("backend").values["DATABASE_PASSWORD"], "existing")

    def test_process_password_is_never_persisted(self):
        self.seed()
        os.environ["DATABASE_PASSWORD"] = self.password
        self.start(password=False)
        for role in ("backend", "agent"):
            self.assertNotIn("DATABASE_PASSWORD", self.record(role).values)

    def test_separate_database_preserves_peer(self):
        self.seed(separate=True)
        peer = self.record("agent")
        self.start({"DATABASE_HOST": "infra"}, check_all=False)
        self.assertEqual(peer.path.read_bytes(), peer.original)
        self.assertEqual(peer.state_path.read_bytes(), peer.state_original)
        self.assertEqual(self.record("backend").values["DATABASE_PASSWORD"], self.password)

    def test_partial_peer_does_not_record_unwritten_generated_values(self):
        self.seed()
        peer = self.record("agent")
        peer.state_path.unlink()
        write_text(peer.path, "SERVER_PORT=16999\nBIZ_LABEL=mine\n")
        self.start(check_all=False)
        agent = self.record("agent")
        self.assertEqual(agent.values["SERVER_PORT"], "16999")
        self.assertEqual(agent.values["BIZ_LABEL"], "mine")
        self.assertNotIn("AGENT_BRIDGE_TOKEN", agent.values)
        self.assertNotIn("AGENT_BRIDGE_TOKEN", agent.previous["generated"])
        self.assertNotIn("AGENT_BRIDGE_BASE_URL", agent.previous["derived"])
        self.assertFalse(startup.local(self.root, self.plan, apply=True)["agent"].blocked)
