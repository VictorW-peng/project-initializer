"""Offline acceptance for opt-in Agent composition. No runtime or user settings."""
import json
import os
import shutil
import subprocess
from pathlib import Path
import unittest
from unittest.mock import patch

from project_init import assembly, wiring
from project_init.common import read_json, read_text, resource, write_json, write_text
from project_init.plan import project_plan, replan
from project_init.root_assets import render
from project_init.source import configuration, git, required, resolve
from template_sources import require_repo
from test_cli import CommandCase


class AgentPlanTests(CommandCase):
    def test_python_id_limit(self):
        for base in ("python-react", "python-backend"):
            plan = project_plan(self.root, "Demo", base, project_id="x" * 120)
            self.assertEqual(plan, replan(plan))
            with self.subTest(base=base):
                error = self.cli("new", self.root, "--name", "Demo", "--base", base, "--project-id", "x" * 121,
                                 "--source-mode", "git", "--dry-run", ok=False)
                self.assertIn("120", error)
                self.assertFalse(self.root.exists())
        project_plan(self.root, "Demo", "java-react", project_id="x" * 121)

    def test_chat_routes(self):
        route = self.root / "src/modules/home/manifest.ts"
        for literal in ("`/chat`", "`/chat/*`", "'/chat/session'", '"/chat"'):
            with self.subTest(literal=literal):
                write_text(route, "export const routes = [{ path: " + literal + " }];")
                with self.assertRaisesRegex(ValueError, "manifest.ts"):
                    wiring.check_slots(self.root, ["page"])
                wiring.check_slots(self.root, ["drawer"])
        write_text(route, "const chatPath = `/chat`; export const routes = [{ path: chatPath }];")
        with self.assertRaisesRegex(ValueError, "manifest.ts"):
            wiring.check_slots(self.root, ["page"])
        write_text(route, "const other = {path: `/chatty`}; // path: '/chat'")
        wiring.check_slots(self.root, ["page"])

    def test_entries_and_replan(self):
        for base in ("java-react", "python-react"):
            plain = project_plan(self.root, "App", base)
            plan = project_plan(self.root, "App", base, ["agent"])
            self.assertEqual(plan["wiring"]["agent_entries"], ["drawer"])
            self.assertEqual(plan, replan(plain, "agent"))
            self.assertEqual(required(plan, ["agent"], old_standards=plain["standards"]), ["agent", "app"])
            api = replan(plain, "agent", agent_entries=["api"])
            self.assertNotIn("frontend_dir", api["components"]["agent"])
            self.assertEqual(required(api, ["agent"], old_standards=plain["standards"]), ["agent"])
            self.assertEqual(api, replan(api))
            self.assertEqual(api["wiring"]["agent_bridge"], "backend")
            self.assertEqual(api["wiring"]["agent_proxy"], "agent")
        pure = project_plan(self.root, "Chat", "react-frontend", ["agent"])
        self.assertEqual(pure["wiring"]["agent_entries"], ["page"])
        for entries in (["page", "api"], ["widget", "widget"], ["bogus"], "page", []):
            with self.assertRaises(ValueError):
                project_plan(self.root, "App", "java-react", ["agent"], agent_entries=entries)
        with self.assertRaises(ValueError):
            project_plan(self.root, "App", "java-react", agent_entries=["api"])
        with self.assertRaises(ValueError):
            project_plan(self.root, "App", "none", ["agent"], agent_entries=["page"])

    def test_local_preview_checks_committed_pair(self):
        app = require_repo("app")
        require_repo("agent")
        present = git(app, "ls-tree", "--name-only", "HEAD", "--", "combinations/react-agent/package-lock.json")
        output = self.cli("new", self.root, "--name", "Demo", "--base", "java-react",
                          "--capabilities", "agent", "--source-mode", "local", "--dry-run", ok=bool(present))
        if not present:
            self.assertIn("combinations/react-agent", output)
        self.assertFalse(self.root.exists())

    def test_api_uses_only_agent_backend_for_add(self):
        config = self.work / "api.json"
        (self.work / "minimal/backend").mkdir(parents=True)
        write_json(config, {"agent": {"local_path": "minimal"}, "app": {"local_path": "absent"}})
        plain = project_plan(self.root, "Demo", "java-react")
        plan = replan(plain, "agent", agent_entries=["api"])
        sources = resolve(plan, ["agent"], configuration(config), self.work, "local", old_standards=plain["standards"])
        self.assertEqual(set(sources), {"agent"})
        self.assertNotIn("frontend_dir", plan["components"]["agent"])

    def test_cli_and_interactive(self):
        cfg = self.work / "plan.json"
        write_json(cfg, dict(name="Demo", target_dir=str(self.root), base="java-react",
                            capabilities=["agent"], source_mode="git", agent_entries=["api"]))
        out = json.loads(self.cli("new", "--config", cfg, "--dry-run"))
        self.assertNotIn("frontend_dir", out["components"]["agent"])
        out = json.loads(self.cli("new", "--config", cfg, "--agent-entry", "drawer",
                                  "--agent-entry", "page", "--dry-run"))
        self.assertEqual(out["wiring"]["agent_entries"], ["drawer", "page"])
        with patch("builtins.input", side_effect=["panel widget", "", ""]):
            out = json.loads(self.cli("new", self.root, "--name", "Demo", "--base", "java-react",
                                      "--capabilities", "agent", "--source-mode", "git", "--interactive", "--dry-run"))
        self.assertEqual(out["wiring"]["agent_entries"], ["panel", "widget"])
        self.assertFalse(self.root.exists())

    def test_registry_and_entries(self):
        original = ("import type { AppModule } from './module-contract';\n"
                    "export const appModules: AppModule[] = import.meta.env.DEV\n"
                    "  ? [home, demo]\n  : [home];\n")
        text = wiring._register_agent_module(original, "front")
        self.assertIn("appModules: AppModule[]", text)
        self.assertIn("? [home, demo, agent]\n  : [home, agent];", text)
        with self.assertRaises(ValueError):
            wiring._register_agent_module(text, "front")
        with self.assertRaises(ValueError):
            wiring._register_agent_module(original.replace("[home]", "load()"), "front")
        for selected in (["drawer"], ["widget"], ["panel"], ["page"], ["page", "drawer", "widget", "panel"]):
            module = wiring.module_manifest(selected)
            self.assertEqual("businessSlot:" in module, selected != ["page"])
            self.assertEqual("'/chat/*'" in module, "page" in selected)
            self.assertEqual("nav:" in module, "page" in selected)
            self.assertIn("business:agent:use", module)
            self.assertNotIn("business:example:query", module)
            self.assertNotIn("from './index'", module)

    def test_suspense_keeps_identity_subscriptions(self):
        # A hidden Suspense tree loses layout effects while its chat requests remain active.
        for file, subscription in (("AgentProvider.tsx", "watchChat("), ("AgentSlot.tsx", "onChatReset(")):
            with self.subTest(file=file):
                source = read_text(resource("templates/frontend/" + file))
                before = source[:source.index(subscription)]
                self.assertGreater(before.rfind("useEffect("), before.rfind("useLayoutEffect("))

    @unittest.skipUnless(shutil.which("node"), "Node required for the in-memory TypeScript check")
    def test_identity_reset_and_manual_resume(self):
        node = ["node", "--input-type=module-typescript"]
        if subprocess.run(node, input="", text=True, capture_output=True).returncode:
            self.skipTest("Node with built-in TypeScript support required")
        identity = read_text(resource("templates/frontend/identity.ts"))
        for base in ("/", "/tools/"):
            with self.subTest(base=base):
                script = identity.replace("@PAGE_HOME@", "import.meta.env.BASE_URL + 'chat'")
                script = script.replace("import.meta.env.BASE_URL", json.dumps(base))
                script += r"""
import assert from 'node:assert/strict';
const home = BASE + 'chat';
globalThis.location = { pathname: home + '/old' };
globalThis.history = { replaceState(_state, _title, url) { location.pathname = url; } };
invalidateChat({ type: 'login' });
assert.equal(location.pathname, home + '/old');
assert.equal(isPagePaused(), false);
let resets = 0, checks = 0;
const unmounted = watchChat(() => resets++);
unmounted.dispose();
const first = watchChat(() => resets++);
assert.equal(unmounted.invalidate(), false);
assert.equal(isPagePaused(), false);
assert.equal(location.pathname, home + '/old');
const denied = () => { if (first.invalidate()) checks++; };
denied();
invalidateChat({ type: 'invalidated' });
denied();
first.dispose();
assert.equal(resets, 1);
assert.equal(checks, 1);
assert.equal(location.pathname, home);
assert.equal(isPagePaused(), true);
location.pathname = home + '/old';
resumePage();
assert.equal(location.pathname, home);
assert.equal(isPagePaused(), false);
const second = watchChat(() => resets++);
denied();
assert.equal(checks, 1);
location.pathname = home + '/next';
invalidateChat({ type: 'switch' });
assert.equal(location.pathname, home);
assert.equal(isPagePaused(), true);
assert.equal(second.invalidate(), false);
assert.equal(resets, 2);
location.pathname = home + 'ty';
invalidateChat({ type: 'logout' });
assert.equal(location.pathname, home + 'ty');
location.pathname = home;
resumePage();
for (const suffix of ['Chat', 'CHAT/S', '%63hat/S', 'ch%41t/', '%43%68%61%74/S']) {
  location.pathname = BASE + suffix;
  let retries = 0;
  while (!isPagePaused() && retries < 6) {
    const mounted = watchChat(() => {});
    if (mounted.invalidate()) retries++;
    invalidateChat({ type: 'invalidated' });
    mounted.dispose();
  }
  assert.equal(retries, 1, suffix);
  assert.equal(location.pathname, home);
  resumePage();
}
for (const suffix of ['Chatty', 'x/chat', 'chat%2FS', 'chat%25', '%ZZ', 'app']) {
  const path = location.pathname = BASE + suffix;
  invalidateChat({ type: 'switch' });
  assert.equal(location.pathname, path);
  assert.equal(isPagePaused(), false);
}
""".replace("BASE", json.dumps(base))
                result = subprocess.run(node, input=script, text=True, encoding="utf8", capture_output=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)
        route = read_text(resource("templates/frontend/AgentModuleRoute.tsx"))
        self.assertLess(route.index("onClick={resumePage}"), route.index("<AgentProvider>"))
        self.assertIn("useSyncExternalStore(onPageChange, isPagePaused)", route)
        self.assertIn("<ChatPage home={pageHome}", route)
        provider = read_text(resource("templates/frontend/AgentProvider.tsx"))
        self.assertLess(provider.index("?.invalidate()"), provider.index("session?.recheck()"))
        for forbidden in ("localStorage", "sessionStorage"):
            self.assertNotIn(forbidden, route + identity + provider)

    def test_escape_is_owned_by_the_active_layer(self):
        slot = read_text(resource("templates/frontend/AgentSlot.tsx"))
        surface = read_text(resource("templates/frontend/AgentSurface.tsx"))
        listener = slot.index("window.addEventListener('keydown'")
        self.assertIn("if (active !== 'panel') return;", slot[:listener])
        handler = slot[slot.index("function escape("):listener]
        close = handler.index("setActive('')")
        for guard in ("defaultPrevented", "isComposing", "event.repeat", "closest('.ledger-panel')",
                      "event.preventDefault()"):
            self.assertIn(guard, handler[:close])
        self.assertIn("trigger.current?.focus", handler[close:])
        self.assertNotIn("keydown", surface)
        self.assertIn("<ChatDrawer binding={binding} open={active === 'drawer'} onClose={close}", surface)
        self.assertIn("<ChatWidget binding={binding} defaultOpen", surface)

    def test_process_binding_without_lock_refresh(self):
        for base, port in (("java-react", 15211), ("python-react", 15212)):
            for mode in ("drawer", "api"):
                plan = project_plan(self.root, "Demo", base, ["agent"], ports={"backend": port},
                                    public_path="/tools/", agent_entries=[mode])
                folder = self.work / (base + mode)
                render(folder, plan)
                for name in ("dev.sh", "dev.ps1"):
                    script = read_text(folder / "scripts" / name)
                    self.assertNotIn("sync-agent-lock", script)
                    for token in ("AGENT_BRIDGE_ENABLED", "AGENT_BRIDGE_BASE_URL", "AGENT_AUTH_MODE",
                                  "required", "AGENT_ID", "AGENT_BRIDGE_COOKIE_NAME", "app_session_demo-backend_",
                                  f"http://127.0.0.1:{port}"):
                        self.assertIn(token, script)
                    self.assertNotIn("AGENT_BRIDGE_TOKEN=", script)
                self.assertFalse((folder / "scripts/sync-agent-lock.cjs").exists())
                self.assertNotIn("/chat/", read_text(folder / "README.md"))
                self.assertNotIn("react-markdown", read_text(folder / "docs/STATUS.md"))
                for name in ("compose.yaml", "compose.dev.yaml"):
                    compose = read_text(folder / "deploy" / name)
                    self.assertIn('AGENT_AUTH_MODE: "required"', compose)
                    self.assertIn("AGENT_BRIDGE_APP_ID:", compose)
                    self.assertIn("AGENT_BRIDGE_TOKEN:", compose)
                    self.assertIn("AGENT_PROXY_TARGET:", compose)



class AgentDeliveryTests(CommandCase):
    def setUp(self):
        super().setUp()
        self.cfg = os.environ.get("PROJECT_INIT_PAIRED_SOURCES")
        if not self.cfg:
            self.skipTest("需要受审的应用与助手配对来源 PROJECT_INIT_PAIRED_SOURCES")
        self.opts = ["--sources", self.cfg, "--source-mode", "local"]
        self.front = self.root / "services/frontend"

    def new(self, *args, base="java-react"):
        return self.cli("new", self.root, "--name", "Demo", "--base", base, "--public-path", "/tools/",
                        "--no-commit", *self.opts, *args)

    def test_drawer_and_append(self):
        self.new("--capabilities", "agent")
        self.cli("doctor", self.root)
        expected = {}
        for path in ("src/app/modules/registry.ts", "src/modules/agent/manifest.ts", "package.json",
                     "package-lock.json", ".env.local", "src/modules/agent/AgentProvider.tsx"):
            expected[path] = read_text(self.front / path)
        self.assertIn("AppModule[]", expected["src/app/modules/registry.ts"])
        self.assertIn("businessSlot:", expected["src/modules/agent/manifest.ts"])
        self.assertNotIn("/chat", expected["src/modules/agent/manifest.ts"])
        self.assertIn("const pageHome = '';", read_text(self.front / "src/modules/agent/identity.ts"))
        self.assertNotIn("react-markdown", json.loads(expected["package.json"])["dependencies"])
        self.assertFalse((self.root / "services/agent/test-host").exists())
        combo = configuration(Path(self.cfg))["app"]["local_path"] / "combinations/react-agent"
        if not (configuration(Path(self.cfg))["app"]["local_path"] / ".git").exists():
            reference = read_json(combo / "package-lock.json")
            for item in (reference, reference["packages"][""]):
                item.update(name="demo-frontend", version="0.1.0")
            self.assertEqual(json.loads(expected["package-lock.json"]), reference)
        self.root = self.work / "added"
        self.front = self.root / "services/frontend"
        self.new("--project-id", "demo")
        before = read_text(self.front / "src/modules/home/manifest.ts")
        self.cli("add", "agent", "--target", self.root, *self.opts)
        for path, content in expected.items():
            self.assertEqual(read_text(self.front / path), content, path)
        self.assertEqual(read_text(self.front / "src/modules/home/manifest.ts"), before)
        self.cli("add", "agent", "--target", self.root, *self.opts, ok=False)
        for name, broken in (("src/app/modules/registry.ts", "AppModule[]"), ("src/modules/agent/manifest.ts", "businessSlot:"),
                             ("vite.config.ts", "target: agentProxyTarget"), ("deploy/nginx/start.sh", "proxy_buffering off"),
                             ("deploy/nginx/site.conf.template", "X-Agent-Service-Token"),
                             ("../backend/.env.local", "AGENT_BRIDGE_ENABLED=true"),
                             ("../../scripts/dev.sh", "AGENT_AUTH_MODE=required"),
                             ("../../deploy/compose.yaml", "AGENT_BRIDGE_COOKIE_NAME")):
            with self.subTest(name=name):
                file = self.front / name
                original = read_text(file)
                self.assertIn(broken, original)
                write_text(file, original.replace(broken, "incorrect"))
                try:
                    self.assertIn(file.name, self.cli("doctor", self.root, ok=False))
                finally:
                    write_text(file, original)

    def test_python_append_preserves_startup_identity_and_private_files(self):
        self.new("--project-id", "orders", base="python-react")
        backend = self.root / "services/backend"
        private = backend / ".env.local.local"
        write_text(private, "DATABASE__URL=DO_NOT_PRINT")
        old = read_json(self.root / "project-manifest.json")
        original = private.read_bytes()
        out = self.cli("add", "agent", "--target", self.root, *self.opts)
        self.assertNotIn("DO_NOT_PRINT", out)
        self.assertIn("business:agent:use", out)
        self.assertEqual(original, private.read_bytes())
        new = read_json(self.root / "project-manifest.json")
        self.assertEqual(old["project"], new["project"])
        self.assertEqual(old["wiring"]["application"], new["wiring"]["application"])
        self.assertIn("setup", read_text(self.root / "docs/STATUS.md"))
        self.cli("doctor", self.root)

    def test_api_without_chat(self):
        self.new()
        unchanged = {name: (self.front / name).read_bytes() for name in
                     ("package.json", "package-lock.json", "src/app/modules/registry.ts")}
        self.cli("add", "agent", "--agent-entry", "api", "--target", self.root, *self.opts)
        for name, data in unchanged.items():
            self.assertEqual(data, (self.front / name).read_bytes())
        self.assertFalse((self.front / "src/modules/agent").exists())
        self.assertIn("AGENT_PROXY_TARGET=http://127.0.0.1:15016", read_text(self.front / ".env.local"))
        self.cli("doctor", self.root)

        vite = self.front / "vite.config.ts"
        original = read_text(vite)
        binding = "const agentProxyTarget = values.AGENT_PROXY_TARGET;"
        self.assertIn(binding, original)
        for invalid in ("values.API_PROXY_TARGET", "values.AGENT_PROXY_TARGET ?? values.API_PROXY_TARGET"):
            with self.subTest(invalid=invalid):
                write_text(vite, original.replace(binding, f"/* {binding} */\n  const agentProxyTarget = {invalid};"))
                self.assertIn(vite.name, self.cli("doctor", self.root, ok=False))

    def test_python_without_bridge_switch(self):
        export = assembly.export_component

        def missing_switch(root, source, manifest, role, **options):
            export(root, source, manifest, role, **options)
            if role == "backend":
                path = root / "services/backend/.env.test"
                write_text(path, read_text(path).replace("AGENT_BRIDGE_ENABLED=", "UNRELATED="))

        with patch.object(assembly, "export_component", side_effect=missing_switch):
            result = self.cli("new", self.root, "--name", "Demo", "--base", "python-backend", "--no-commit",
                              "--capabilities", "agent", *self.opts, ok=False)
            self.assertIn("AGENT_BRIDGE_ENABLED", result)
            self.assertFalse(self.root.exists())

    def test_missing_python_bridge(self):
        export = assembly.export_component

        def incomplete(root, source, manifest, role, **options):
            export(root, source, manifest, role, **options)
            if role == "backend":
                write_text(root / "services/backend/src/app/api/agent_access.py", "")

        with patch.object(assembly, "export_component", side_effect=incomplete):
            result = self.cli("new", self.root, "--name", "Demo", "--base", "python-react", "--no-commit",
                              "--capabilities", "agent", "--agent-entry", "api", *self.opts, ok=False)
            self.assertIn("agent_access.py", result)
            self.assertFalse(self.root.exists())
        self.new(base="python-react")
        backend = self.root / "services/backend"
        for name, marker in (("src/app/bootstrap/init_app.py", "agent_router"),
                             ("src/app/system/agent_access.py", "class AgentAccess"),
                             ("src/app/core/config.py", "agent_bridge_token"),
                             (".env.production", "AGENT_BRIDGE_APP_ID=")):
            with self.subTest(name=name):
                path = backend / name
                original = read_text(path)
                self.assertIn(marker, original)
                write_text(path, original.replace(marker, "removed"))
                try:
                    before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file() and ".git" not in p.parts}
                    result = self.cli("add", "agent", "--target", self.root, "--agent-entry", "api", *self.opts, ok=False)
                    self.assertIn(path.name, result)
                    self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*")
                                              if p.is_file() and ".git" not in p.parts})
                finally:
                    write_text(path, original)

    def test_python_multiple(self):
        self.new("--capabilities", "agent", "--agent-entry", "page", "--agent-entry", "widget",
                 "--agent-entry", "panel", "--port", "agent=15216", "--project-id", "x" * 120, base="python-react")
        result = self.cli("doctor", self.root)
        self.assertNotIn("PY2", result)
        backend = self.root / "services/backend"
        self.assertIn("APP__SERVICE_NAME=" + "x" * 120 + "-backend", read_text(backend / ".env.local"))
        manifest = self.root / "project-manifest.json"
        data = read_json(manifest)
        data["project"]["id"] += "x"
        write_json(manifest, data)
        self.assertIn("APP__SERVICE_NAME", self.cli("doctor", self.root, ok=False))
        module = read_text(self.front / "src/modules/agent/manifest.ts")
        self.assertIn("/chat/*", module)
        self.assertIn("const pageHome = import.meta.env.BASE_URL + 'chat';",
                      read_text(self.front / "src/modules/agent/identity.ts"))
        self.assertIn("businessSlot:", module)
        self.assertIn("127.0.0.1:15012", read_text(self.root / "scripts/dev.sh"))
        data["project"]["id"] = "x" * 120
        write_json(manifest, data)
        write_text(backend / "src/app/bootstrap/init_app.py", "")
        self.assertIn("init_app.py", self.cli("doctor", self.root, ok=False))

    def test_root_page_and_postcheck_rollback(self):
        self.cli("new", self.root, "--name", "Demo", "--base", "java-react", "--no-commit", *self.opts)
        manifest = self.root / "project-manifest.json"
        lock = self.front / "package-lock.json"
        original = {p: p.read_bytes() for p in (manifest, lock, self.front / ".env.local",
                                                self.root / "services/backend/.env.production")}
        add = ("add", "agent", "--agent-entry", "page", "--target", self.root, *self.opts)
        valid = assembly.require_valid
        def reject_after_delivery(path):
            if (path / "services/agent").exists():
                raise ValueError("postcheck")
            return valid(path)
        with patch.object(assembly, "require_valid", side_effect=reject_after_delivery):
            self.assertIn("postcheck", self.cli(*add, ok=False))
        for file, data in original.items():
            self.assertEqual(file.read_bytes(), data)
        self.assertFalse((self.front / "src/modules/agent").exists())
        self.cli(*add)
        self.assertIn("http://localhost:15010/chat/", read_text(self.root / "README.md"))
        self.assertFalse((self.front / "src/modules/agent/AgentSlot.tsx").exists())
        self.cli("doctor", self.root)

        route = self.front / "src/modules/home/manifest.ts"
        write_text(route, read_text(route) + "\nexport const other = { path: `/chat/*` };\n")
        self.assertIn("home/manifest.ts", self.cli("doctor", self.root, ok=False).replace("\\", "/"))

    def test_conflicts_no_write(self):
        self.new()
        def fail(*args):
            original = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file() and ".git" not in p.parts}
            message = self.cli("add", "agent", "--target", self.root, *self.opts, *args, ok=False)
            self.assertEqual(original, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file() and ".git" not in p.parts})
            return message
        route = self.front / "src/modules/home/manifest.ts"
        body = read_text(route)
        for conflict in ("const conflict = '/chat';", "export const conflict = { path: `/chat` };"):
            write_text(route, body + "\n" + conflict + "\n")
            self.assertIn("/chat", fail("--agent-entry", "page"))
        write_text(route, body)
        vite = self.front / "vite.config.ts"
        original = read_text(vite)
        write_text(vite, original.replace("values.AGENT_PROXY_TARGET", "values.API_PROXY_TARGET"))
        self.assertIn(vite.name, fail("--agent-entry", "api"))
        write_text(vite, original)
        lock = self.front / "package-lock.json"
        data = read_json(lock)
        data["packages"]["node_modules/custom"] = {"version": "1.0.0"}
        write_json(lock, data)
        self.assertIn("package-lock.json", fail())
