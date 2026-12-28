"""Shared-port delivery with public, paired template sources. No service process."""
import json
import os
import shutil
import subprocess
from pathlib import Path
import unittest
from unittest.mock import patch

from project_init import assembly, light
from project_init.common import contract, read_json, read_text, resource, write_json, write_text
from project_init.plan import project_plan, replan, runtime_records
from project_init.root_assets import render
from project_init.source import configuration
from test_cli import CommandCase


class LightPlanTests(CommandCase):
    def test_selection(self):
        plain = project_plan(self.root, "Demo", "react-frontend")
        self.assertNotIn("application", plain["wiring"])
        self.assertEqual(list(plain["components"]), ["frontend"])
        for entries, first in ((None, "chat"), (["page"], "chat"), (["drawer"], "business"),
                               (["panel", "page"], "business"), (["widget"], "business"), (["api"], "business")):
            with self.subTest(entries=entries):
                plan = project_plan(self.root, "Demo", "react-frontend", ["agent"], agent_entries=entries)
                self.assertEqual(plan["wiring"]["application"],
                                 {"session_owner": "agent", "api_target": "agent", "entry": first})
                self.assertEqual(plan, replan(plan))
                self.assertEqual(plan, replan(plain, "agent", agent_entries=entries))
                self.assertNotIn("agent_bridge", plan["wiring"])
                self.assertEqual(next(r[-1] for r in runtime_records(plan) if r[0] == "agent"), "/api/agent/health")
        for base in ("java-react", "python-react"):
            plan = project_plan(self.root, "Demo", base, ["agent"], agent_entries=["page"])
            self.assertEqual(plan["wiring"]["application"]["session_owner"], "backend")
            self.assertEqual(next(r[-1] for r in runtime_records(plan) if r[0] == "agent"), "/api/health")

    def test_entry_points(self):
        cfg = self.work / "config.json"
        write_json(cfg, dict(target_dir=str(self.root), name="Demo", frontend="react-frontend", backend="none",
                             capabilities=["agent"], source_mode="git"))
        expected = json.loads(self.cli("new", "--config", cfg, "--dry-run"))
        with patch("builtins.input", side_effect=["", "", ""]):
            actual = json.loads(self.cli("new", self.root, "--name", "Demo", "--base", "react-frontend",
                                         "--capabilities", "agent", "--source-mode", "git", "--interactive", "--dry-run"))
        self.assertEqual(actual["wiring"], expected["wiring"])
        self.assertEqual(actual["wiring"]["application"]["entry"], "chat")
        self.assertFalse(self.root.exists())

    def test_generated_home_tests_need_review_on_upgrade(self):
        merge = contract("react-frontend")["upgrade"]["merge"]
        for name in light.HOME_TESTS:
            self.assertIn("tests/e2e/**" if name.startswith("tests/e2e/") else name, merge)

    def test_runtime(self):
        plan = project_plan(self.root, "Demo", "react-frontend", ["agent"], public_path="/tools/",
                            ports={"frontend": 15210, "agent": 15211})
        render(self.root, plan)
        for script in ("dev.ps1", "dev.sh"):
            body = read_text(self.root / "scripts" / script)
            for value in ("AGENT_LIGHT_ENABLED", "AGENT_API_PREFIX", "/api/agent/health", "AGENT_ID",
                          "AGENT_AUTH_MODE", "required", "AGENT_BRIDGE_ENABLED", "/tools/api",
                          "http://127.0.0.1:15210,http://localhost:15210"):
                self.assertIn(value, body)
            self.assertNotIn("AGENT_BRIDGE_BASE_URL", body)
        for filename in ("compose.yaml", "compose.dev.yaml"):
            body = read_text(self.root / "deploy" / filename)
            self.assertEqual(body.count('"http://agent:8000"'), 2)
            self.assertIn("127.0.0.1:15211:8000", body)
            for key, value in (("AGENT_LIGHT_ENABLED", "true"), ("AGENT_AUTH_MODE", "required"),
                               ("AGENT_API_PREFIX", "/api/agent"), ("AGENT_BRIDGE_ENABLED", "false"),
                               ("AUTH__COOKIE_PATH", "/tools/api")):
                self.assertIn(f'{key}: "{value}"', body)
            self.assertIn("${AGENT_ID:?", body)
            self.assertIn("http://127.0.0.1:8000/api/agent/health", body)
            if filename == "compose.yaml":
                self.assertIn("${POSTGRESQL_DATABASE_URL:?", body)
            self.assertNotIn("host.docker.internal", body)
            self.assertNotIn("AGENT_BRIDGE_TOKEN", body)
            self.assertIn("http://localhost:15210" if ".dev." in filename else "${AUTH__WEB_ORIGINS:?", body)
        status = read_text(self.root / "docs/STATUS.md")
        for marker in ("scripts/export_application.py", "OPENAPI_SOURCE", "light_app", "AGENT_ID", "14"):
            self.assertIn(marker, status)
        self.assertNotIn("另接可信", status)


@unittest.skipUnless(os.environ.get("PROJECT_INIT_PAIRED_SOURCES"), "需要受审轻量应用和助手来源")
class LightDeliveryTests(CommandCase):
    def setUp(self):
        super().setUp()
        self.cfg = os.environ["PROJECT_INIT_PAIRED_SOURCES"]
        self.opts = ["--sources", self.cfg, "--source-mode", "local"]
        self.front = self.root / "services/frontend"
        self.agent = self.root / "services/agent"

    def new(self, *args, ok=True):
        return self.cli("new", self.root, "--name", "Demo", "--base", "react-frontend", "--no-commit",
                        *self.opts, *args, ok=ok)

    def check_targets(self, port):
        self.assertFalse((self.root / "services/backend").exists())
        for env in ("local", "test", "production"):
            body = read_text(self.front / f".env.{env}")
            for key in ("AGENT_PROXY_TARGET", "API_PROXY_TARGET"):
                self.assertIn(f"{key}=http://127.0.0.1:{port}", body.splitlines())
        for name, value in (("vite.config.ts", "rewriteAgentPath(url, paths.base, 'shared')"),
                            ("deploy/nginx/start.sh", "proxy_pass ${AGENT_PROXY_TARGET}/api/agent/;"),
                            ("tests/contract/proxy-declarations.test.mjs", "/api/agent/events?cursor=12")):
            body = read_text(self.front / name)
            self.assertIn(value, body)
            self.assertNotIn("127.0.0.1:15011", body)
        self.assertNotIn("${API_PROXY_TARGET}/health", read_text(self.front / "deploy/nginx/site.conf.template"))
        self.assertTrue((self.agent / "scripts/export_application.py").is_file())
        self.assertFalse((self.agent / ".env.local").exists())
        self.assertIn("AGENT_LIGHT_ENABLED=false", read_text(self.agent / ".env.example"))
        self.cli("doctor", self.root)

    @unittest.skipUnless(shutil.which("node"), "Node required to exercise generated TypeScript in memory")
    def test_both_proxy_modes_and_shell(self):
        node = ["node", "--input-type=module-typescript"]
        if subprocess.run(node, input="", text=True, capture_output=True).returncode:
            self.skipTest("Node with TypeScript support required")
        source = configuration(Path(self.cfg))["app"]["local_path"]
        if (source / ".git").exists():
            self.skipTest("Node probe uses only the reviewed directory fixture")
        front = source / "react-frontend-template"
        helpers = read_text(front / "src/shared/config/deployment-paths.ts")
        for shared, vite in ((True, light.proxy_edits(front, 15016)["vite.config.ts"]),
                             (False, read_text(front / "vite.config.ts"))):
            start = vite.index("  const apiProxyTarget")
            body = vite[start:vite.index("  return {", start)]
            self.assertNotIn("fetch(", body)
            script = helpers + "\nfunction configure(values) {\n" + body + "\nreturn proxy;\n}\n"
            script += read_text(resource("templates/frontend/identity.ts")).replace("@PAGE_HOME@", "'/tools/chat'")
            script += """
import assert from 'node:assert/strict';
const shared = SHARED;
for (const base of ['/', '/tools/']) {
  const api = 'http://127.0.0.1:15011';
  const agent = shared ? api : 'http://127.0.0.1:15016';
  const proxy = configure({API_PROXY_TARGET: api, AGENT_PROXY_TARGET: agent, PUBLIC_PATH: base});
  if (shared) assert.throws(() => configure({API_PROXY_TARGET: api, AGENT_PROXY_TARGET: api + '1'}));
  for (const path of ['api/agent/events?cursor=12', 'api/agent/health', 'api/auth/me', 'api/business/example']) {
    const url = base + path;
    const key = Object.keys(proxy).find(k => k.startsWith('^') ? new RegExp(k).test(url) : url.startsWith(k));
    const chat = path.startsWith('api/agent/');
    assert.equal(proxy[key].target, chat ? agent : api);
    assert.equal(proxy[key].rewrite(url), '/' + (chat && !shared ? path.replace('agent/', '') : path));
  }
  for (const path of ['api/internal/agent', 'api/agent/internal/agent', 'api/agent/mcp', 'mcp']) {
    assert.equal(allowProxyPath(base + path, base, true), false);
  }
  registerChatHome(base + 'app');
  const path = base + 'APP/';
  globalThis.location = {pathname: path};
  globalThis.history = { replaceState() { assert.fail('must keep the shell URL'); } };
  const auth = watchChat(() => {});
  assert.equal(auth.invalidate(), true);
  assert.equal(auth.invalidate(), false);
  assert.equal(isPagePaused(), true);
  resumePage();
  assert.equal(isPagePaused(), false);
  auth.dispose();
}
""".replace("SHARED", json.dumps(shared))
            with self.subTest(shared=shared):
                result = subprocess.run(node, input=script, text=True, encoding="utf8", capture_output=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_chat_and_doctor(self):
        self.new("--capabilities", "agent", "--public-path", "/tools/", "--port", "agent=15216")
        self.check_targets(15216)
        front = self.front
        module = front / "src/modules/agent"
        self.assertIn("business:agent:use", read_text(module / "manifest.ts"))
        self.assertIn("shell: false", read_text(module / "manifest.ts"))
        self.assertIn("business:agent:use", read_text(module / "AgentHome.tsx"))
        self.assertIn("resumePage", read_text(module / "AgentHome.tsx"))
        self.assertIn("resumePage", read_text(module / "AgentRoute.tsx"))
        self.assertIn("to=\"/app\"", read_text(module / "AgentRoute.tsx"))
        app = configuration(Path(self.cfg))["app"]["local_path"]
        if not (app / ".git").exists():
            expected = read_json(app / "combinations/react-agent/package-lock.json")
            for item in (expected, expected["packages"][""]):
                item.update(name="demo-frontend", version="0.1.0")
            self.assertEqual(read_json(front / "package-lock.json"), expected)
        for file, original, wrong in (
                (front / ".env.test", "API_PROXY_TARGET=http://127.0.0.1:15216", "API_PROXY_TARGET=http://127.0.0.1:15011"),
                (front / "vite.config.ts", "'shared'", "'service'"),
                (front / "deploy/nginx/start.sh", "${AGENT_PROXY_TARGET}/api/agent/", "${AGENT_PROXY_TARGET}/api/"),
                (front / "tests/contract/proxy-declarations.test.mjs", "/api/agent/events?", "/api/events?"),
                (self.root / "scripts/dev.ps1", "/api/agent/health", "/health"),
                (self.root / "deploy/compose.dev.yaml", 'AGENT_BRIDGE_ENABLED: "false"', 'AGENT_BRIDGE_ENABLED: "true"'),
                (self.root / "deploy/compose.dev.yaml", "/api/agent/health", "/api/health"),
                (self.root / "deploy/compose.yaml", 'API_PROXY_TARGET: "http://agent:8000"', 'API_PROXY_TARGET: "http://backend:15011"'),
                (self.root / "deploy/compose.yaml", 'AGENT_API_PREFIX: "/api/agent"', 'AGENT_API_PREFIX: "/api"'),
                (self.agent / "app/business/light/settings.py", "AGENT_AUTH_MODE", "missing"),
                (module / "AgentHome.tsx", "business:agent:use", "wrong")):
            with self.subTest(file=file.name):
                body = read_text(file)
                self.assertIn(original, body)
                write_text(file, body.replace(original, wrong))
                try:
                    self.assertIn(file.name, self.cli("doctor", self.root, ok=False))
                finally:
                    write_text(file, body)
        data = read_json(self.root / "project-manifest.json")
        data["wiring"]["application"]["session_owner"] = "backend"
        write_json(self.root / "project-manifest.json", data)
        self.assertIn("wiring", self.cli("doctor", self.root, ok=False))

    def test_drawer_and_api(self):
        for entry in ("drawer", "api"):
            with self.subTest(entry=entry):
                self.root = self.work / entry
                self.front = self.root / "services/frontend"
                self.agent = self.root / "services/agent"
                self.new("--capabilities", "agent", "--agent-entry", entry)
                self.check_targets(15016)
                self.assertIn("modules/home/manifest", read_text(self.front / "src/app/modules/registry.ts"))
                self.assertEqual((self.front / "src/modules/agent/AgentSlot.tsx").exists(), entry == "drawer")
                self.assertFalse((self.front / "src/modules/agent/AgentHome.tsx").exists())
                if entry == "api":
                    self.assertFalse((self.front / "src/modules/agent").exists())
                    self.assertNotIn("lucide-react", read_json(self.front / "package.json")["dependencies"])

    def test_add_protects_customizations(self):
        self.new("--public-path", "/tools/")
        add = ("add", "agent", "--target", self.root, *self.opts)
        path = self.front / ".env.local"
        original = read_text(path)
        write_text(path, original.replace("127.0.0.1:15011", "127.0.0.1:15888"))
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file() and ".git" not in p.parts}
        self.assertIn(path.name, self.cli(*add, ok=False))
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file() and ".git" not in p.parts})
        write_text(path, original)
        home = self.front / "src/modules/home/HomePage.tsx"
        baseline = read_text(home)
        write_text(home, baseline + "// business customization")
        self.assertIn(home.name, self.cli(*add, ok=False))
        self.assertFalse(self.agent.exists())
        write_text(home, baseline)
        fixture = self.front / "tests/integration/business-slot.test.tsx"
        original = read_text(fixture)
        write_text(fixture, original + "// custom test")
        self.assertIn(fixture.name, self.cli(*add, ok=False))
        self.assertFalse(self.agent.exists())
        self.assertTrue(read_text(fixture).endswith("// custom test"))
        write_text(fixture, original)
        self.cli(*add)
        self.assert_slot_fixture()
        self.check_targets(15016)
        self.assertTrue((self.front / "src/modules/agent/AgentHome.tsx").is_file())

    def test_startup_identity_and_extension_contract(self):
        self.new("--capabilities", "agent", "--agent-entry", "api")
        api = self.agent / "app/business/light/api.py"
        original = read_text(api)
        for before, after in [('operation_id="login"', 'operation_id="logout"'),
                              ('operation_id="login"', 'operation_id="other"'),
                              ("operation_id=query.name", 'operation_id="example"'),
                              ("query.name in management.PERMISSION", "False")]:
            write_text(api, original.replace(before, after))
            self.assertIn("api.py", self.cli("doctor", self.root, ok=False))
        write_text(api, original)
        ext = self.agent / "app/business/light_extensions.py"
        write_text(ext, read_text(ext).replace('name="example"', 'name="orders"') + '\nraise RuntimeError()\n')
        self.cli("doctor", self.root)
        ext.unlink()
        (self.agent / "app/bootstrap_admin.py").unlink()
        out = self.cli("doctor", self.root, ok=False)
        for name in ("light_extensions.py", "bootstrap_admin.py"):
            self.assertIn(name, out)

    def test_missing_light_modules(self):
        export = assembly.export_agent
        files = ("__init__.py", "db/__init__.py", "security.py", "bootstrap_admin.py",
                 "db/versions/0003_reserve_member_id.py")

        def incomplete(root, source, plan):
            export(root, source, plan)
            for name in files:
                (root / "services/agent/app/business/light" / name).unlink()

        with patch.object(assembly, "export_agent", side_effect=incomplete):
            result = self.new("--capabilities", "agent", "--agent-entry", "api", ok=False)
        for name in files:
            self.assertIn("light/" + name, result.replace(chr(92), "/"))
        self.assertFalse(self.root.exists())

    def test_modified_proxy_import_is_not_a_slot(self):
        source = configuration(Path(self.cfg))["app"]["local_path"]
        if (source / ".git").exists():
            self.skipTest("需要受审目录夹具")
        source /= "react-frontend-template"
        for name in light.PROXY_FILES:
            content = read_text(source / name)
            if name == light.VITE:
                content = content.replace("rewriteApiPath", "otherApiPath", 1)
            write_text(self.front / name, content)
        with self.assertRaisesRegex(ValueError, "vite.config.ts"):
            light.proxy_edits(self.front, 15016)

    def assert_slot_fixture(self):
        name = "tests/integration/business-slot.test.tsx"
        body = read_text(self.front / name)
        self.assertNotIn("source.activeModules", body)
        self.assertNotIn("import('@/app/modules/registry')", body)
        for module in ("home", "roles", "members"):
            self.assertIn(f"import('@/modules/{module}/manifest')", body)
        self.assertIn("activeModules: [\n      home,", body)
        self.assertEqual(body.count("routes: [{ path: '/chat'"), 1)
        self.assertIn("onIdentityChange: fixture.change", body)
        source = configuration(Path(self.cfg))["app"]["local_path"]
        if not (source / ".git").exists():
            original = read_text(source / "react-frontend-template" / name)
            self.assertEqual(body[body.index("id: 'test-slot'"):], original[original.index("id: 'test-slot'"):])
        self.assertIn(name, contract("react-frontend")["upgrade"]["merge"])

    def test_home_coverage(self):
        self.new("--capabilities", "agent")
        self.assert_slot_fixture()
        tests = self.front / "tests"
        for source, markers in (
            ("integration/local-app.test.tsx", ("尚未获得助手权限", "校准治具", "signal.aborted")),
            ("integration/app-startup.test.tsx", ("尚未获得助手权限",)),
            ("e2e/app.spec.ts", ("尚未获得助手权限", "智能助手", "成员管理", "定位夹具")),
        ):
            for marker in markers:
                self.assertIn(marker, read_text(tests / source))
        for name in ("__init__.py", "db/__init__.py", "security.py"):
            (self.agent / "app/business/light" / name).unlink()
        result = self.cli("doctor", self.root, ok=False)
        for name in ("__init__.py", "db/__init__.py", "security.py"):
            self.assertIn("light/" + name, result.replace(chr(92), "/"))

    def test_missing_identity(self):
        export = assembly.export_agent

        def missing(root, source, plan):
            export(root, source, plan)
            write_text(root / "services/agent/app/business/light/settings.py", "")

        with patch.object(assembly, "export_agent", side_effect=missing):
            self.assertIn("settings.py", self.new("--capabilities", "agent", "--agent-entry", "api", ok=False))
            self.assertFalse(self.root.exists())
