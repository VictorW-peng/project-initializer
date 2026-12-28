"""Offline login selection, source readiness and owner isolation."""
import json
import os
import re
import shutil
import subprocess
import unittest
from unittest.mock import patch

from project_init import assembly
from project_init.common import read_json, read_text, resource, write_json, write_text
from project_init.plan import MANIFEST, project_plan, replan
from test_cli import CommandCase

CASES = (("java-react", False), ("python-react", False), ("java-react", True),
         ("python-react", True), ("react-frontend", True))


class LoginPlanTests(CommandCase):
    def test_selection(self):
        for base, helper in CASES:
            caps = ["agent"] if helper else []
            normal = project_plan(self.root, "Demo", base, caps)
            self.assertEqual(normal, project_plan(self.root, "Demo", base, caps, login_mode="local"))
            selected = project_plan(self.root, "Demo", base, caps, login_mode="xinjing")
            self.assertEqual(selected["wiring"]["application"].pop("login_mode"), "xinjing")
            self.assertEqual(selected, normal)
        for base, mode in (("react-frontend", "xinjing"), ("java-service", "xinjing"),
                           ("python-service", "xinjing"), ("none", "xinjing"), ("java-react", "auto")):
            with self.assertRaisesRegex(ValueError, "login"):
                project_plan(self.root, "Demo", base, ["agent"] if base == "none" else [], login_mode=mode)

    @unittest.skipUnless(shutil.which("node"), "Node required for the generated request matcher")
    def test_request_filter(self):
        scenario = read_text(resource("templates/frontend/selected-login.e2e.ts"))
        self.assertNotIn("**/api/**", scenario)
        self.assertEqual(scenario.count("expect(calls).toEqual([])"), 2)
        selector = re.search(r"page\.route\((\(url\) => [^,]+),", scenario)[1]
        js = """
const assert = require('node:assert/strict');
for (const base of ['/', '/tools/']) {
  const matches = SELECTOR;
  const page = 'http://localhost' + base;
  for (const name of ['api/auth/me?check=1', 'api/agent/app', 'api/admin/members'])
    assert.equal(matches(new URL(page + name)), true);
  for (const name of ['src/shared/api/http-client.ts', 'src/shared/api/api-error.ts',
                      'runtime-config.json', 'index.html?next=/api/auth/me', 'api-extra/', 'other/api/chat'])
    assert.equal(matches(new URL(page + name)), false);
}
"""
        subprocess.run(["node", "-e", js.replace("SELECTOR", selector)], check=True, timeout=10)

    def test_inputs(self):
        args = ("new", self.root, "--name", "Demo", "--base", "java-react", "--source-mode", "git", "--dry-run")
        plan = json.loads(self.cli(*args, "--login-mode", "xinjing"))
        cfg = self.work / "login.json"
        write_json(cfg, {"login_mode": "xinjing"})
        self.assertEqual(json.loads(self.cli(*args, "--config", cfg)), plan)
        with patch("builtins.input", side_effect=["", "", "xinjing"]):
            self.assertEqual(json.loads(self.cli(*args, "--interactive")), plan)
        self.assertEqual(plan["wiring"]["application"]["login_mode"], "xinjing")
        self.assertEqual(replan(plan, "agent")["wiring"]["application"], plan["wiring"]["application"])
        self.assertNotIn("XJ_", str(plan))
        self.assertFalse(self.root.exists())


@unittest.skipUnless(os.getenv("PROJECT_INIT_XINJING_SOURCES"), "需要受审芯境应用与助手公开来源")
class LoginDeliveryTests(CommandCase):
    def new(self, base, helper, enabled, path="/", ok=True):
        return self.cli("new", self.root, "--name", "Demo", "--base", base, "--public-path", path,
                        "--sources", os.environ["PROJECT_INIT_XINJING_SOURCES"], "--source-mode", "local",
                        "--no-commit", *(["--capabilities", "agent"] if helper else []),
                        *(["--login-mode", "xinjing"] if enabled else []), ok=ok)

    def test_light_mount_and_admin(self):
        export = assembly.export_agent
        mutations = (
            ("light/api.py", "router.include_router(build_xinjing_router(settings))", "pass"),
            ("agent.py", "await light.verify_xinjing_admin(transaction, settings)", "pass"),
            ("agent.py", "light.build_router(settings), verify_admin", "light.build_router(settings), light.verify_admin"),
        )

        def break_hook(root, name, old, new):
            file = root / "services/agent/app/business" / name
            body = read_text(file)
            self.assertIn(old, body)
            write_text(file, body.replace(old, new))
            return file, body

        def incomplete(root, source, plan):
            export(root, source, plan)
            break_hook(root, *change)

        for index, change in enumerate(mutations[:2]):
            self.root = self.work / f"incomplete-{index}"
            with self.subTest(name=change[0]), patch.object(assembly, "export_agent", side_effect=incomplete):
                self.assertIn(change[0].split("/")[-1], self.new("react-frontend", True, True, ok=False))
                self.assertFalse(self.root.exists())
        self.root = self.work / "mounted"
        self.new("react-frontend", True, True, "/tools/")
        for change in mutations:
            with self.subTest(anchor=change[1]):
                file, body = break_hook(self.root, *change)
                self.assertIn(file.name, self.cli("doctor", self.root, ok=False))
                write_text(file, body)

    def assert_dev_config(self, enabled):
        front = self.root / "services/frontend"
        override = self.root / "deploy/runtime-config.dev.json"
        self.assertEqual(override.exists(), enabled)
        for name in ("compose.yaml", "compose.dev.yaml"):
            body = read_text(self.root / "deploy" / name)
            block = re.search(r"(?m)^  frontend:\n((?:    .*\n?)*)", body)[1]
            self.assertIn("APP_ENV: production", block)
            self.assertEqual("./runtime-config.dev.json:/app/dist/runtime-config.json:ro" in block,
                             enabled and name == "compose.dev.yaml")
        if enabled:
            prod = read_json(front / "runtime-config/runtime-config.production.json")
            self.assertEqual(prod["app"]["env"], "production")
            self.assertEqual(prod["permissions"]["localDefaults"], [])
            self.assertIs(prod["auth"]["localLoginEnabled"], False)
            prod["auth"]["localLoginEnabled"] = True
            self.assertEqual(read_json(override), prod)

    def test_dev_override(self):
        self.new("java-react", False, True)
        self.assert_dev_config(True)
        compose = self.root / "deploy/compose.dev.yaml"
        original = read_text(compose)
        write_text(compose, original.replace("/app/dist/runtime-config.json:ro", "/app/dist/runtime-config.json:rw"))
        self.assertIn(compose.name, self.cli("doctor", self.root, ok=False))
        write_text(compose, original.replace("APP_ENV: local", "APP_ENV: production"))
        self.assertIn(compose.name, self.cli("doctor", self.root, ok=False))
        write_text(compose, original)
        file = self.root / "deploy/runtime-config.dev.json"
        body = read_json(file)
        body["permissions"]["localDefaults"] = ["*:*:*"]
        write_json(file, body)
        self.assertIn(file.name, self.cli("doctor", self.root, ok=False))

    def test_matrix(self):
        for base, helper in CASES:
            locks = []
            for enabled in (False, True):
                with self.subTest(base=base, agent=helper, enabled=enabled):
                    self.root = self.work / f"{base}-{int(helper)}-{int(enabled)}"
                    self.new(base, helper, enabled, "/tools/" if helper else "/")
                    self.assert_dev_config(enabled)
                    report = self.cli("doctor", self.root)
                    plan = read_json(self.root / MANIFEST)
                    role = "agent" if base == "react-frontend" else "backend"
                    app = plan["wiring"]["application"]
                    self.assertEqual(role, app["session_owner"])
                    self.assertEqual(role, app["api_target"])
                    mode = "xinjing" if enabled else "local"
                    self.assertEqual(mode, app.get("login_mode", "local"))
                    front = self.root / "services/frontend"
                    if helper:
                        slot = read_text(front / "tests/integration/business-slot.test.tsx")
                        self.assertNotIn("source.activeModules", slot)
                        self.assertIn("import('@/modules/home/manifest')", slot)
                        self.assertEqual(slot.count("id: 'test-slot'"), 1)
                    lock = read_json(front / "package-lock.json")["packages"]
                    lock.pop("")
                    locks.append(lock)
                    for env in ("local", "test", "production", "public"):
                        file = "public/runtime-config.json" if env == "public" else f"runtime-config/runtime-config.{env}.json"
                        runtime = read_json(front / file)
                        self.assertEqual(runtime["auth"]["loginMode"], mode)
                        self.assertIs(runtime["auth"]["localLoginEnabled"], not enabled or env in ("local", "public"))
                        self.assertNotIn("XJ_", str(runtime))
                    for name in ("compose.yaml", "compose.dev.yaml"):
                        text = read_text(self.root / "deploy" / name)
                        blocks = dict(re.findall(r"(?m)^  (\w+):\n((?:    .*\n?)*)", text))
                        self.assertEqual([key for key, body in blocks.items() if "XJ_" in body], [role] if enabled else [])
                        if enabled:
                            self.assertIn('AUTH_LOGIN_MODE: "xinjing"', blocks[role])
                            self.assertIn('XJ_ENTRY_ENABLED: "true"', blocks[role])
                            self.assertNotIn("XJ_PUBLIC_KEY_FILE:", blocks[role])
                    for ext in ("sh", "ps1"):
                        text = read_text(self.root / f"scripts/dev.{ext}")
                        self.assertEqual("XJ_PUBLIC_KEY_FILE" in text, enabled)
                    self.assertEqual("XJ_PUBLIC_KEY_FILE" in report, enabled)
                    if enabled:
                        self.assertIn("首管", report)
                        self.assertIn("loginMode: 'local'", read_text(front / "tests/e2e/mock-auth-backend.ts"))
                        self.assertIn("login#xj-pending", read_text(front / "tests/e2e/xinjing.spec.ts"))
                        directory = self.root / plan["components"][role]["dir"]
                        if role == "agent":
                            # The native example validator requires an opt-in-free example.
                            self.assertIn("AUTH_LOGIN_MODE=local", read_text(directory / ".env.example"))
                            continue
                        for env in ("local", "test", "production"):
                            body = read_text(directory / (".env." + env))
                            for key in ("AUTH_LOGIN_MODE=xinjing", "XJ_ENTRY_ENABLED=true", "XJ_FIRST_VISIT=pending"):
                                self.assertIn(key, body.splitlines())
            self.assertEqual(locks[0], locks[1])

    def test_damage(self):
        self.new("java-react", True, True)
        front = self.root / "services/frontend"
        for name, old, new in (
            ("vite.config.ts", "paths.base, apiProxyTarget)", "paths.base, agentProxyTarget)"),
            ("deploy/nginx/site.conf.template", "${API_PROXY_TARGET}/api/xinjing", "${AGENT_PROXY_TARGET}/api/xinjing"),
            ("runtime-config/runtime-config.test.json", '"loginMode": "xinjing"', '"loginMode": "local"'),
            ("public/runtime-config.json", '"loginMode":', '"XJ_KID": "SENTINEL", "loginMode":'),
            ("runtime-config/runtime-config.production.json", '"localLoginEnabled": false', '"localLoginEnabled": true'),
            (".env.test", "API_PROXY_TARGET=", "XJ_LOCAL_MEMBER_IDS=SENTINEL\nAPI_PROXY_TARGET="),
            ("../agent/.env.example", "AUTH_LOGIN_MODE=local", "AUTH_LOGIN_MODE=xinjing"),
            ("../backend/.env.production", "XJ_FIRST_VISIT=pending", "XJ_FIRST_VISIT=invalid"),
            ("../../deploy/compose.yaml", 'AUTH_LOGIN_MODE: "xinjing"', 'AUTH_LOGIN_MODE: "local"'),
        ):
            path = front / name
            text = read_text(path)
            self.assertIn(old, text)
            write_text(path, text.replace(old, new))
            report = self.cli("doctor", self.root, ok=False)
            self.assertNotIn("SENTINEL", report)
            self.assertIn(path.name, report)
            write_text(path, text)
        (front / "openapi/xinjing.json").unlink()
        self.assertIn("xinjing.json", self.cli("doctor", self.root, ok=False))

    def test_missing_implementation(self):
        export = assembly.export_component

        def incomplete(root, source, manifest, role, **kwargs):
            export(root, source, manifest, role, **kwargs)
            if role == "backend":
                (root / "services/backend/src/app/api/xinjing.py").unlink()

        with patch.object(assembly, "export_component", side_effect=incomplete):
            self.assertIn("xinjing.py", self.new("python-react", False, True, ok=False))
        self.assertFalse(self.root.exists())
