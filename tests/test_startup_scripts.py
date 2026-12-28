"""Exercise generated scripts in an isolated project without real services."""
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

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
