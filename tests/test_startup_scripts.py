"""Exercise generated scripts in an isolated project without real services."""
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from project_init.common import read_json, write_json, write_text
from project_init.plan import project_plan
from project_init.root_assets import render

WINDOWS = os.name == "nt"
POWERSHELL = shutil.which("powershell.exe")
BASH = os.environ.get("TEST_BASH") if WINDOWS else shutil.which("bash")


def setting(key, *, agent=False, **fields):
    spec = dict(key=key, kind="secret", sensitive=True, scope="runtime", when={}, required="blocking",
                sources={"native": ["process", "environment_private"] + ([] if agent else ["private"])},
                purpose="test", remedy="setup")
    return {**spec, **fields}


def declaration(template, inputs):
    data = read_json(Path(__file__).resolve().parents[1] / "docs/startup/startup.example.json")
    data.update(template=template, inputs=inputs, tools=[{"name": "python", "version": "3.13.x"}],
                actions=["check", "install", "start", "stop", "status"])
    if template in ("java-backend", "python-backend", "agent"):
        data.update(profile="agent" if template == "agent" else "application",
                    database=dict(engine="postgresql", domains=["app"], revisions=[], privileges=[],
                                  timing="prepare", rollback="restore", dba="README.md"))
        data["actions"].append("prepare")
    elif template == "react-frontend":
        data["profile"] = "frontend"
    return data


class GeneratedScripts(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "demo with spaces"
        self.generate("python-backend", inputs={"backend": [setting("DATABASE__URL")]})

    def generate(self, base, caps=(), inputs=None, **opts):
        self.plan = project_plan(self.root, "demo", base, caps, project_id="widget", **opts)
        self.plan["startup"] = {"schema_version": 1}
        self.folders = {}
        for role, part in self.plan["components"].items():
            directory = self.root / part["dir"]
            self.folders[role] = directory
            data = declaration(part["template"], (inputs or {}).get(role, []))
            write_json(directory / "startup.json", data)
            write_text(directory / "service.ps1", """
param($action, $environment)
if ($action -eq 'check') {
    if (-not (Test-Path installed)) { exit 1 }
    exit 0
}
if ($action -eq 'install') {
    if ($env:DATABASE__URL) { exit 1 }
    Set-Content installed yes
}
Add-Content events "$action $environment"
if (Test-Path "fail-$action") { exit 1 }
""")
            write_text(directory / "service.sh", """#!/usr/bin/env bash
if [[ $1 == check ]]; then test -f installed; exit $?; fi
if [[ $1 == install ]]; then test -z "$DATABASE__URL" || exit 1; touch installed; fi
echo "$1 ${2-}" >>events
if [[ -f fail-$1 ]]; then exit 1; fi
""")
        write_json(self.root / "project-manifest.json", self.plan)
        render(self.root, self.plan)
        self.backend = self.folders.get("backend")

    def invoke(self, script, *args, code=0, bash=not WINDOWS, **env):
        prefix = [BASH] if bash else [POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File"]
        path = self.root / "scripts" / (script + (".sh" if bash else ".ps1"))
        result = subprocess.run([*prefix, path, *args], cwd=self.root.parent, env=dict(os.environ, **env),
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=25)
        output = (result.stdout + result.stderr).decode("utf8", "replace")
        self.assertNotIn("DO_NOT_PRINT", output)
        self.assertEqual(result.returncode, code, output)
        return output

    def test_node_version_uses_major_after_v(self):
        self.generate("react-frontend")
        frontend = self.folders["frontend"]
        data = declaration("react-frontend", [])
        data["actions"].remove("check")
        data["tools"] = [{"name": "node", "version": ">=22 <25"}]
        write_json(frontend / "startup.json", data)
        receipt = ".windows-dependencies.json" if WINDOWS else ".linux-dependencies"
        write_text(frontend / "node_modules" / receipt, "{}")
        tool = self.root.parent / ("node.cmd" if WINDOWS else "node")
        path = str(tool.parent) + os.pathsep + os.environ["PATH"]
        shells = [False, True] if WINDOWS and BASH else [not WINDOWS]
        if node := shutil.which("node"):
            actual = subprocess.check_output([node, "--version"], text=True).strip()
            self.assertRegex(actual, r"^v[0-9]+\.[0-9]+\.[0-9]+$")
            supported = 22 <= int(actual[1:].split(".")[0]) < 25
            for bash in shells:
                with self.subTest(bash=bash, installed=actual):
                    out = self.invoke("check", "local", code=0 if supported else 1, bash=bash)
                    self.assertEqual("tool_version node" in out, not supported)
        for bash in shells:
            for version, code in (("v24.18.0", 0), ("v22.5.1", 0), ("v20.22.0", 1),
                                  ("v25.0.0", 1), ("unknown 22.5.1", 1)):
                with self.subTest(bash=bash, version=version):
                    write_text(tool, ("@echo " if WINDOWS else "#!/bin/sh\necho ") + version + "\n")
                    tool.chmod(0o755)
                    out = self.invoke("check", "local", code=code, bash=bash, PATH=path)
                    self.assertEqual("tool_version node" in out, bool(code))

    def test_tool_range_and_special_inputs(self):
        path = self.backend / "startup.json"
        data = read_json(path)
        data["tools"][0]["version"] = ">=3.13 <3.14"
        write_json(path, data)
        write_text(self.backend / "installed", "yes")
        self.invoke("check", DATABASE__URL="DO_NOT_PRINT")
        for key in ("FIRST_ADMIN_FILE", "DATABASE_MIGRATION_CREDENTIAL_FILE"):
            data["inputs"] = [setting(key)]
            write_json(path, data)
            self.invoke("check", code=2, **{key: "DO_NOT_PRINT"})

    def test_read_only_precedence_and_install(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        for bash in ([False, True] if WINDOWS and BASH else [not WINDOWS]):
            output = self.invoke("check", code=1, bash=bash)
            self.assertIn("DATABASE__URL", output)
            self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.invoke("install", DATABASE__URL="DO_NOT_PRINT")
        write_text(self.backend / ".env.private", "DATABASE__URL=DO_NOT_PRINT")
        self.invoke("check")
        write_text(self.backend / ".env.local.local", "DATABASE__URL=REPLACE_WITH_URL")
        self.invoke("check", code=1)
        self.invoke("check", DATABASE__URL="DO_NOT_PRINT")
        self.invoke("check", "test")

    def test_setup_noninteractive_is_idempotent_and_scoped(self):
        self.generate("java-backend", inputs={"backend": [
            setting("DATABASE_PASSWORD"), setting("TOKEN_SECRET", generate="token"),
            setting("REDIS_PASSWORD", when={"cache": ["redis"]}),
            setting("CACHE_TYPE", kind="enum", sensitive=False, required="optional"),
        ]})
        private = self.backend / ".env.local.local"
        self.assertIn("DATABASE_PASSWORD", self.invoke("setup", code=1))
        self.assertFalse(private.exists())
        self.invoke("setup", DATABASE_PASSWORD="DO_NOT_PRINT")
        before = private.read_bytes()
        self.assertIn(b"TOKEN_SECRET=", before)
        self.assertNotIn(b"DO_NOT_PRINT", before)
        self.invoke("setup", DATABASE_PASSWORD="DO_NOT_PRINT")
        self.assertEqual(before, private.read_bytes())
        output = self.invoke("check", CACHE_TYPE="redis", DATABASE_PASSWORD="DO_NOT_PRINT", code=1)
        self.assertIn("REDIS_PASSWORD", output)
        self.assertNotIn("start", (self.backend / "events").read_text())

    def test_prepare_failure_stops_every_start_and_recovery_rechecks(self):
        self.generate("python-react", inputs={"backend": [setting("DATABASE__URL")]})
        for folder in self.folders.values():
            write_text(folder / "installed", "yes")
        write_text(self.backend / "fail-prepare", "pending")
        env = dict(DATABASE__URL="DO_NOT_PRINT")
        self.assertIn("prepare", self.invoke("dev", "start", "test", code=1, **env))
        self.assertFalse((self.folders["frontend"] / "events").exists())
        self.assertEqual((self.backend / "events").read_text().splitlines(), ["prepare test"])
        (self.backend / "fail-prepare").unlink()
        self.invoke("dev", "start", "test", **env)
        self.assertEqual((self.backend / "events").read_text().splitlines(), ["prepare test", "prepare test", "start test"])
        self.assertEqual((self.folders["frontend"] / "events").read_text().splitlines(), ["start test"])

    def test_bridge_single_secret_scoped_and_conflicting_sources(self):
        key = "AGENT_BRIDGE_TOKEN"
        items = {"backend": [setting(key, generate="bridge")],
                 "agent": [setting(key, agent=True, generate="bridge"), setting("OPENAI_API_KEY", agent=True)]}
        self.generate("java-react", ["agent"], items)
        option = "-Services" if WINDOWS else "--services"
        self.assertIn("backend,agent", self.invoke("setup", option, "agent", code=1))
        self.invoke("setup", code=0)
        left = self.backend / ".env.local.local"
        right = self.folders["agent"] / ".env.local"
        self.assertTrue(left.is_file() and right.is_file())
        self.assertTrue(left.read_bytes() == right.read_bytes())
        self.assertFalse((self.folders["frontend"] / ".env.local.local").exists())
        write_text(right, key + "=DO_NOT_PRINT")
        self.assertIn("conflict", self.invoke("check", AGENT_BRIDGE_TOKEN="DO_NOT_PRINT", code=1))
        self.assertNotEqual(left.stat().st_size, right.stat().st_size)

    def test_light_private_url_login_channel_and_no_model(self):
        self.generate("react-frontend", ["agent"], {"agent": [
            setting("POSTGRESQL_DATABASE_URL", agent=True, when={"light": ["true"]}),
            setting("XJ_PUBLIC_KEY_FILE", kind="file", agent=True, when={"login_mode": ["xinjing"]}),
            setting("OPENAI_API_KEY", agent=True),
        ]}, login_mode="xinjing", public_path="/site")
        agent = self.folders["agent"]
        write_text(agent / ".env.local", "POSTGRESQL_DATABASE_URL=DO_NOT_PRINT")
        for folder in self.folders.values():
            write_text(folder / "installed", "yes")
        deploy = (self.root / "deploy/compose.dev.yaml").read_text("utf8")
        self.assertNotIn("XJ_PUBLIC_KEY_FILE:", deploy)
        self.assertIn("XJ_PUBLIC_KEY_FILE", self.invoke("check", XJ_PUBLIC_KEY_FILE="missing.pem", code=1))
        write_text(agent / "fixture.pem", "fixture")
        self.assertIn("deferred", self.invoke("check", XJ_PUBLIC_KEY_FILE="fixture.pem",
                                             XJ_KID="test", XJ_AUDIENCE="test", XJ_RESOURCE_CODE="test"))
        self.assertIn("light_app", (self.root / "docs/STATUS.md").read_text("utf-8"))

    def test_standalone_agent_uses_sqlite_without_bridge_or_light(self):
        keys = ("AGENT_ID", "AGENT_API_PREFIX", "AGENT_LIGHT_ENABLED", "AGENT_BRIDGE_ENABLED", "AGENT_AUTH_MODE")
        inputs = [setting(key, kind="string", sensitive=False, agent=True) for key in keys]
        inputs.append(setting("POSTGRESQL_DATABASE_URL", agent=True, when={"storage": ["postgresql"]}))
        self.generate("none", ["agent"], {"agent": inputs})
        folder = self.folders["agent"]
        write_text(folder / "installed", "yes")
        self.invoke("dev", "start", "local")
        self.invoke("dev", "start", "test")
        self.assertEqual((folder / "events").read_text().splitlines(), ["start local", "start test"])
        self.assertIn('AGENT_AUTH_MODE: "required"', (self.root / "deploy/compose.yaml").read_text("utf8"))

    def test_external_frontend_uses_the_checked_container_endpoint(self):
        self.generate("react-frontend")
        compose = (self.root / "deploy/compose.dev.yaml").read_text("utf8")
        self.assertIn("services/frontend/.env.local.compose.local", compose)
        self.assertNotIn("host.docker.internal", compose)
        self.assertNotIn("API_PROXY_TARGET:", compose)

    def test_container_override_and_production_isolation(self):
        database = setting("DATABASE__URL", kind="url")
        database["sources"]["compose"] = ["container_process", "container_private"]
        proxy = setting("API_PROXY_TARGET", kind="url", sensitive=False, scope="public",
                        sources={"compose": ["container_process", "container_private"]})
        self.generate("python-react", inputs={"backend": [database], "frontend": [proxy]})
        private = self.backend / ".env.local.compose.local"
        write_text(private, "DATABASE__URL=postgresql+psycopg://db@127.0.0.1/demo")
        flag = "-Target" if WINDOWS else "--target"
        out = self.invoke("check", flag, "compose", code=1)
        self.assertIn("container_address", out)
        self.assertNotIn("API_PROXY_TARGET", out)
        dev = (self.root / "deploy/compose.dev.yaml").read_text("utf8")
        self.assertNotIn(".env.local.local", dev)
        self.assertIn('PROJECT_ID: "widget"', dev)
        production = (self.root / "deploy/compose.yaml").read_text("utf8")
        self.assertIn("DATABASE_MIGRATION_MODE", production)
        self.assertIn("validate", production)
        for text in (production, dev):
            self.assertNotIn("DATABASE_MIGRATION_CREDENTIAL_FILE", text)
            self.assertNotIn("FIRST_ADMIN_FILE", text)
        self.assertIn("auto", (self.root / "deploy/README.md").read_text("utf8"))

    @unittest.skipUnless(WINDOWS, "Windows service entry")
    def test_windows_environment_and_native_common(self):
        from project_init.source import git
        from template_sources import require_repo
        common = git(require_repo("app"), "show", "HEAD:java-backend-template/scripts/windows/common.ps1")
        write_text(self.backend / "scripts/windows/common.ps1", common)
        script = self.backend / "service.ps1"
        write_text(script, script.read_text().replace("param($action, $environment)", """
param($action, $environment)
. "$PSScriptRoot/scripts/windows/common.ps1"
if ($env:FIRST_ADMIN_FILE -or $env:DATABASE_MIGRATION_CREDENTIAL_FILE -or $env:OTHER_SECRET) { exit 3 }
"""))
        env = dict(DATABASE__URL="DO_NOT_PRINT", FIRST_ADMIN_FILE="DO_NOT_PRINT",
                   DATABASE_MIGRATION_CREDENTIAL_FILE="DO_NOT_PRINT", OTHER_SECRET="DO_NOT_PRINT")
        self.invoke("install", **env)
        self.invoke("setup", **env)
        self.invoke("check", **env)
        self.invoke("dev", "start", **env)
        self.assertIn("prepare local", (self.backend / "events").read_text())

    @unittest.skipUnless(WINDOWS, "Windows launcher")
    def test_unavailable_py_falls_back_to_path(self):
        shutil.copyfile(shutil.which("where.exe"), self.root.parent / "py.exe")
        write_text(self.backend / "installed", "yes")
        self.invoke("check", PATH=str(self.root.parent) + os.pathsep + os.environ["PATH"], DATABASE__URL="fixture")

    @unittest.skipUnless(WINDOWS and os.environ.get("JAVA_HOME"), "JDK via JAVA_HOME")
    def test_java_home_without_path(self):
        import sys
        data = declaration("java-backend", [])
        data["tools"] = [{"name": "java", "version": "17"}]
        self.generate("java-backend")
        write_json(self.backend / "startup.json", data)
        write_text(self.backend / "installed", "yes")
        self.invoke("check", PATH=os.pathsep.join([str(Path(sys.executable).parent), str(Path(POWERSHELL).parent),
                                                  os.environ["SystemRoot"] + "/System32"]))

    def test_python_service_custom_http_receipt(self):
        self.generate("python-service")
        path = self.backend / "startup.json"
        data = read_json(path)
        data["actions"].remove("check")
        write_json(path, data)
        venv = self.root.parent / "custom venv"
        write_text(venv / ("Scripts/python.exe" if WINDOWS else "bin/python"), "")
        write_text(venv / ".service-mode", "cli")
        self.invoke("check", SERVICE_VENV=str(venv), code=1)
        write_text(venv / ".service-mode", "http\n")
        self.invoke("check", SERVICE_VENV=str(venv))

    def service(self, role, target="native", env="local"):
        import runpy
        import sys
        from types import SimpleNamespace

        with patch.object(sys, "path", [str(self.root / "scripts"), *sys.path]):
            runner = runpy.run_path(str(self.root / "scripts/startup.py"))
        args = SimpleNamespace(target=target, environment=env, action="setup")
        return runner["Service"](role, args, read_json(self.root / "scripts/startup.schema.json"))

    def test_target_only_for_selected_postgresql(self):
        inputs = [setting(key, agent=True, when={"storage": ["postgresql"]},
                          sources={"native": ["process", "environment_private"],
                                   "compose": ["container_process", "container_private"]})
                  for key in ("DATABASE_TARGET_FILE", "POSTGRESQL_DATABASE_URL")]
        self.generate("none", ["agent"], {"agent": inputs})
        service = self.service("agent")
        service.resolve()
        self.assertNotIn("DATABASE_TARGET_FILE", service.values)
        with patch.dict(os.environ, POSTGRESQL_DATABASE_URL="", DATABASE_TARGET_FILE=""):
            service.resolve()
            self.assertEqual(service.conditions()["storage"], "sqlite")
            self.assertNotIn("DATABASE_TARGET_FILE", service.active)
        with patch.dict(os.environ, POSTGRESQL_DATABASE_URL="fixture"):
            service.resolve()
            self.assertEqual(service.values["DATABASE_TARGET_FILE"], ".startup/local.json")
        with patch.dict(os.environ, POSTGRESQL_DATABASE_URL="fixture", DATABASE_TARGET_FILE="explicit.json"):
            service.resolve()
            self.assertEqual(service.values["DATABASE_TARGET_FILE"], "explicit.json")
        self.generate("react-frontend", ["agent"], {"agent": inputs})
        for target in ("native", "compose"):
            service = self.service("agent", target)
            write_text(service.private, "POSTGRESQL_DATABASE_URL=postgresql+asyncpg://u@db/demo")
            service.resolve()
            self.assertTrue(service.collect())
            self.assertEqual(service.additions["DATABASE_TARGET_FILE"], ".startup/local.json")

    def test_compose_persists_pending_and_filters_loopback(self):
        keys = ["XJ_FIRST_VISIT", "OPENAI_BASE_URL"]
        inputs = [setting(key, agent=True, kind="string", sensitive=False,
                          required="blocking" if key == keys[0] else "deferred",
                          sources={"compose": ["container_process", "container_private", "environment_private"]})
                  for key in keys]
        self.generate("react-frontend", ["agent"], {"agent": inputs}, login_mode="xinjing")
        service = self.service("agent", "compose")
        write_text(service.native_private, "OPENAI_BASE_URL=http://localhost:8080")
        service.resolve()
        self.assertTrue(service.collect())
        self.assertEqual(service.additions, {"XJ_FIRST_VISIT": "pending"})
        write_text(service.private, "OPENAI_BASE_URL=http://127.0.0.1:8080")
        service.resolve()
        self.assertFalse(service.collect())

    def test_external_compose_endpoint_is_saved_only_if_reachable(self):
        self.generate("react-frontend", inputs={"frontend": [setting(
            "API_PROXY_TARGET", kind="url", sensitive=False,
            sources={"compose": ["container_process", "container_private"]})]})
        service = self.service("frontend", "compose")
        with patch.dict(os.environ, FRONTEND_CONTAINER_API_PROXY_TARGET="https://external.test"):
            service.resolve()
            self.assertTrue(service.collect())
            self.assertEqual(service.additions["API_PROXY_TARGET"], "https://external.test")
        service.resolve()
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True), \
                patch("builtins.input", return_value="http://localhost"):
            with self.assertRaisesRegex(ValueError, "API_PROXY_TARGET"):
                service.collect()

    def test_login_first_visit_precedence_before_conditional_inputs(self):
        role = setting("XJ_BASE_ROLE_KEY", when={"first_visit": ["base_role"]},
                       sources={"native": ["process", "environment_private", "private"],
                                "compose": ["container_process", "container_private", "environment_private", "private"]})
        for base in ("java-react", "python-react"):
            self.generate(base, inputs={"backend": [role]}, login_mode="xinjing")
            write_text(self.backend / ".env.private", "XJ_FIRST_VISIT=base_role")
            for target in ("native", "compose"):
                service = self.service("backend", target)
                service.resolve()
                self.assertIn("XJ_BASE_ROLE_KEY", service.active)
                write_text(service.private, "XJ_FIRST_VISIT=invalid")
                with self.assertRaisesRegex(ValueError, "XJ_FIRST_VISIT"):
                    service.resolve()
                with patch.dict(os.environ, XJ_FIRST_VISIT="prelinked", BACKEND_CONTAINER_XJ_FIRST_VISIT="pending"):
                    service.resolve()
                    self.assertNotIn("XJ_BASE_ROLE_KEY", service.active)
                service.private.unlink()

    def test_independent_test_database_selection(self):
        self.generate("python-backend", inputs={"backend": [setting("DATABASE_MIGRATION_MODE", required="optional")]})
        service = self.service("backend", env="test")
        for interactive, answer, expected in [(True, "y", "auto"), (True, "n", None), (False, "y", None)]:
            service.resolve()
            with patch("sys.stdin.isatty", return_value=interactive), patch("sys.stderr.isatty", return_value=True), \
                    patch("builtins.input", return_value=answer) as ask:
                self.assertTrue(service.collect())
                self.assertEqual(ask.call_count, int(interactive))
                self.assertEqual(service.additions.get("DATABASE_MIGRATION_MODE"), expected)
        write_text(service.private, "DATABASE_MIGRATION_MODE=validate")
        service.resolve()
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True), \
                patch("builtins.input") as ask:
            self.assertTrue(service.collect())
            ask.assert_not_called()
            self.assertFalse(service.additions)

    def test_dev_compose_only_prepare_can_update_service_target(self):
        cases = [("react-frontend", ["agent"], "agent", "/service/backend/.startup", ".startup", "app.startup"),
                 ("java-react", [], "backend", "/app/.runtime/targets", ".runtime/targets", "prepare"),
                 ("python-react", [], "backend", "/app/.runtime/targets", ".runtime/targets", "scripts/container.sh")]
        for base, caps, role, target, directory, command in cases:
            self.generate(base, caps, login_mode="xinjing")
            deploy = self.root / "deploy"
            binding = f"../services/{role}/{directory}:{target}"
            web = (deploy / "compose.dev.yaml").read_text("utf8")
            prepare = (deploy / "compose.prepare.yaml").read_text("utf8")
            self.assertEqual(web.count(binding + ":ro"), 1)
            self.assertNotIn(binding + ":rw", web)
            self.assertEqual(prepare.count(binding + ":rw"), 1)
            self.assertIn(command, prepare)
            self.assertNotIn(".env.", prepare)
            self.assertNotIn("FIRST_ADMIN_FILE", web)
            keys = (deploy / "compose.xinjing.yaml").read_text("utf8")
            self.assertIn("XJ_PUBLIC_KEY_HOST_FILE", keys)
            self.assertIn("read_only: true", keys)
            self.assertEqual(keys.count("target:"), 1)
            self.assertNotIn("xinjing.pem", prepare)
        self.generate("none", ["agent"])
        self.assertNotIn(".startup", (deploy / "compose.dev.yaml").read_text("utf8"))
        self.assertIn(".startup:/service/backend/.startup:ro", (deploy / "compose.agent-postgres.yaml").read_text("utf8"))

    def test_java_confirm_public_suggestions_before_password_and_rerun(self):
        import runpy
        import sys
        sources = {"native": ["process", "environment_private", "private", "public"]}
        self.generate("java-react", inputs={"backend": [
            setting("DATABASE_URL", kind="url", sensitive=False, sources=sources),
            setting("DATABASE_USERNAME", kind="string", sensitive=False, sources=sources),
            setting("DATABASE_PASSWORD"),
        ]})
        public = self.backend / ".env.local"
        private = self.backend / ".env.local.local"
        write_text(public, "DATABASE_URL=jdbc:postgresql://127.0.0.1:15432/widget_local\nDATABASE_USERNAME=widget_user")
        original = public.read_bytes()
        script = self.root / "scripts/startup.py"
        prompts = []
        answers = iter(["db.example", "5555", "assigned", "orders_user"])

        def enter(message):
            prompts.append(message)
            return next(answers)

        def password(message):
            self.assertEqual(len(prompts), 4)
            self.assertNotIn("jdbc:", "".join(prompts))
            for value in ("127.0.0.1", "15432", "widget_local", "widget_user"):
                self.assertIn(value, "".join(prompts))
            return "fixture"

        with patch.object(sys, "path", [str(script.parent), *sys.path]), \
                patch.object(sys, "argv", [str(script), "setup", "local"]), \
                patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True), \
                patch("builtins.input", side_effect=enter), patch("getpass.getpass", side_effect=password) as secret:
            for attempt in range(2):
                with self.assertRaises(SystemExit) as exit_code:
                    runpy.run_path(str(script), run_name="__main__")
                self.assertEqual(exit_code.exception.code, 0)
                if not attempt:
                    saved = private.read_bytes()
                    self.assertIn(b"DATABASE_URL=jdbc:postgresql://db.example:5555/assigned", saved)
                    self.assertIn(b"DATABASE_USERNAME=orders_user", saved)
            self.assertEqual(private.read_bytes(), saved)
            self.assertEqual(original, public.read_bytes())
            secret.assert_called_once()
        private.unlink()
        write_text(public, "DATABASE_URL=jdbc:postgresql://u:DO_NOT_PRINT@db:15432/name?password=DO_NOT_PRINT\n"
                           "DATABASE_USERNAME=widget_user")
        service = self.service("backend")
        service.resolve()
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True), \
                patch("builtins.input", side_effect=["db.example", "5555", "assigned", ""]) as ask, \
                patch("getpass.getpass", return_value="fixture"):
            self.assertTrue(service.collect())
            self.assertNotIn("DO_NOT_PRINT", str(ask.call_args_list))
            self.assertNotIn("DATABASE_USERNAME", service.additions)
            self.assertEqual(service.additions["DATABASE_URL"], "jdbc:postgresql://db.example:5555/assigned")

        write_text(private, "DATABASE_USERNAME=private_user")
        service = self.service("backend")
        with patch.dict(os.environ, DATABASE_URL="jdbc:postgresql://provided:5556/explicit"), \
                patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True), \
                patch("builtins.input") as ask, patch("getpass.getpass", return_value="fixture"):
            service.resolve()
            self.assertTrue(service.collect())
            ask.assert_not_called()
            self.assertEqual(set(service.additions), {"DATABASE_PASSWORD"})
