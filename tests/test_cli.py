import contextlib
import io
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from project_init import assembly
from project_init.cli import main
from project_init.common import read_json, read_text, set_env, write_json, write_text
from project_init.plan import MANIFEST, project_plan
from project_init.source import configuration, git, snapshot
from template_sources import require_repo


class CommandCase(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.root = self.work / "业务 demo"

    def cli(self, *args, ok=True):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main(list(map(str, args)))
        self.assertEqual(code, 0 if ok else 1, output.getvalue())
        return output.getvalue()


def agent_source(directory):
    from test_startup_scripts import declaration
    write_json(directory / "backend/startup.json", declaration("agent", []))


class CommandTests(CommandCase):
    def test_windows_rename_retries_transient_errors_without_overwriting(self):
        denied = PermissionError()
        denied.winerror = 5
        staged = self.work / "staged"
        with patch("project_init.assembly.time.sleep"), patch.object(Path, "rename", side_effect=[denied, denied, None]) as move:
            assembly._move_new_project(staged, self.root)
            self.assertEqual(move.call_count, 3)
        with patch("project_init.assembly.time.sleep", side_effect=lambda _: self.root.mkdir()), \
                patch.object(Path, "rename", side_effect=denied) as move:
            with self.assertRaises(PermissionError):
                assembly._move_new_project(staged, self.root)
            move.assert_called_once()

    def test_reject_before_write(self):
        for args in (["--base", "none"], ["--base", "java-react", "--layout", "flat"],
                     ["--base", "react-frontend", "--layout", "flat"],
                     ["--base", "java-react", "--frontend", "react-frontend"],
                     ["--base", "python-service", "--public-path", "/"],
                     ["--base", "java-react", "--port", "backend=15010"],
                     ["--base", "java-service", "--port", "backend=0"],
                     ["--base", "java-react", "--public-path", "/a/../b"],
                     ["--base", "java-service", "--project-id", "3d-app"],
                     ["--base", "java-service", "--project-id", "../escape"]):
            with self.subTest(args=args):
                self.cli("new", self.root, "--name", "demo", *args, ok=False)
                self.assertFalse(self.root.exists())

    def test_invalid_manifest(self):
        self.root.mkdir()
        for data in ({}, {"schema_version": 1, "components": []}):
            write_json(self.root / MANIFEST, data)
            self.cli("doctor", self.root, ok=False)
            self.cli("add", "agent", "--target", self.root, ok=False)
        self.cli("new", self.root, "--base", "java-service", "--name", "demo", ok=False)

    def test_dry_run_config_and_modular_flags(self):
        config = self.work / "settings.json"
        write_json(config, dict(name="中文名", frontend="react-frontend", backend="python-backend",
                                target_dir=str(self.work / "my-test"),
                                source_mode="git", capabilities=["agent"], ports={"agent": 15026}))
        output = self.cli("new", "--config", config, "--port", "agent=12345", "--dry-run")
        plan = json.loads(output)
        self.assertEqual(plan["project"]["id"], "my-test")
        self.assertEqual(plan["components"]["frontend"]["template"], "react-frontend")
        self.assertEqual(plan["components"]["frontend"]["ports"]["http"], 15010)
        self.assertEqual(plan["components"]["backend"]["template"], "python-backend")
        self.assertEqual(plan["components"]["backend"]["ports"]["http"], 15012)
        self.assertEqual(plan["components"]["agent"]["ports"]["http"], 12345)
        self.assertEqual(plan["components"]["frontend"]["dir"], "services/frontend")
        self.assertEqual(plan["components"]["backend"]["dir"], "services/backend")
        self.assertEqual(plan["components"]["agent"]["dir"], "services/agent")
        self.assertEqual(plan["components"]["agent"]["frontend_dir"], "services/frontend/src/modules/agent")
        self.assertEqual(list(self.work.iterdir()), [config])

        # Direct modular CLI flags: frontend + agent without local backend.
        fe_out = json.loads(self.cli(
            "new", self.work / "fe-agent", "--name", "ChatApp",
            "--frontend", "react-frontend", "--backend", "none", "--capabilities", "agent",
            "--source-mode", "git", "--dry-run",
        ))
        self.assertEqual(set(fe_out["components"]), {"frontend", "agent"})
        self.assertTrue(fe_out["wiring"]["agent"])
        self.assertEqual(fe_out["components"]["agent"]["ports"]["http"], 15016)

    def test_mixed_legacy_and_services_dirs_rejected(self):
        legacy = project_plan(self.root, "legacy", "java-react", services_dir="")
        legacy["sources"]["repos"] = {
            "app": {"mode": "local", "ref": "main", "url": "https://example.invalid/app.git", "commit": None},
        }
        expanded = assembly.additional_plan(legacy, "agent", None)
        self.assertEqual(expanded["components"]["agent"]["dir"], "agent")
        self.assertEqual(expanded["components"]["agent"]["frontend_dir"], "frontend/src/modules/agent")
        mixed = project_plan(self.root, "mixed", "java-react", ["agent"])
        mixed["components"]["agent"]["dir"] = "agent"
        mixed["sources"]["repos"] = {
            "app": {"mode": "local", "ref": "main", "url": "https://example.invalid/app.git", "commit": None},
            "agent": {"mode": "local", "ref": "main", "url": "https://example.invalid/agent.git", "commit": None},
        }
        write_json(self.root / MANIFEST, mixed)
        self.cli("doctor", self.root, ok=False)

    def test_interactive_cancel(self):
        with patch("builtins.input", side_effect=[str(self.root), "example", "none", "none", "agent", "", "n"]):
            self.cli("new", "--interactive", "--source-mode", "git")
        self.assertFalse(self.root.exists())

    def test_interactive_defaults_to_business_application(self):
        with patch("builtins.input", side_effect=[str(self.root), "example", "", "", "", "", "", "n"]):
            out = self.cli("new", "--interactive", "--source-mode", "git")
        plan = json.loads(out)
        self.assertEqual(set(plan["components"]), {"frontend", "backend"})
        self.assertEqual(plan["components"]["frontend"]["template"], "react-frontend")
        self.assertEqual(plan["components"]["backend"]["template"], "java-backend")
        self.assertFalse(plan["wiring"]["agent"])
        self.assertEqual(list(plan["sources"]["repos"]), ["app"])
        cfg = self.work / "default.json"
        write_json(cfg, {"name": "example", "frontend": "react-frontend", "backend": "java-backend"})
        for args in (("--config", cfg), ("--name", "example", "--base", "java-react"),
                     ("--name", "example", "--frontend", "react-frontend", "--backend", "java-backend")):
            result = json.loads(self.cli("new", self.root, *args, "--source-mode", "git", "--dry-run"))
            self.assertEqual(result, plan)
        self.assertFalse(self.root.exists())

    def test_capabilities_whitespace_and_null_sources(self):
        config = self.work / "config.json"
        write_json(config, dict(name="sample", base="none", sources=None, source_mode="git"))
        out = self.cli("new", self.root, "--config", config, "--capabilities", " agent, algorithm, ", "--dry-run")
        self.assertEqual(set(json.loads(out)["components"]), {"agent", "algorithm"})
        with patch("builtins.input", side_effect=["agent, algorithm", ""]):
            out = self.cli("new", self.root, "--config", config, "--interactive", "--dry-run")
        self.assertEqual(set(json.loads(out)["components"]), {"agent", "algorithm"})

    def test_sources_override_priority_and_relative_paths(self):
        defaults = self.work / "default-sources.json"
        user = self.work / "user-sources.json"
        env_file = self.work / "env-dir" / "sources.json"
        cli_file = self.work / "cli-dir" / "sources.json"
        write_json(defaults, {
            "source_mode": "git",
            "app": {"url": "https://example.invalid/app.git", "ref": "main", "local_path": "d-app"},
            "agent": {"url": "https://example.invalid/agent.git", "ref": "main", "local_path": "d-agent"},
        })
        write_json(user, {"source_mode": "local", "app": {"local_path": "u-app"}, "agent": {"ref": "user-ref"}})
        write_json(env_file, {"agent": {"local_path": "e-agent", "ref": "env-ref"}})
        write_json(cli_file, {"repos": {"agent": {"local_path": "c-agent"}}})
        with patch("project_init.source.DEFAULT_SOURCES", defaults), \
                patch("project_init.source.USER_SOURCES", user), \
                patch.dict(os.environ, {"PROJECT_INIT_SOURCES": str(env_file)}):
            from project_init.source import source_settings
            mode, merged = source_settings()
            self.assertEqual(mode, "local")
            self.assertEqual(merged["app"]["local_path"], user.parent / "u-app")
            self.assertEqual(merged["agent"]["local_path"], env_file.parent / "e-agent")
            self.assertEqual(merged["agent"]["ref"], "env-ref")
            repos = configuration(cli_file)
            self.assertEqual(repos["agent"]["local_path"], cli_file.parent / "c-agent")
            self.assertEqual(repos["app"]["local_path"], user.parent / "u-app")
            agent_source(env_file.parent / "e-agent")
            out = self.cli("new", self.root, "--name", "demo", "--base", "none",
                           "--capabilities", "agent", "--dry-run")
            self.assertEqual(json.loads(out)["source_mode"], "local")

    def test_doctor_json_output(self):
        self.root.mkdir()
        write_json(self.root / MANIFEST, {})
        out = self.cli("doctor", self.root, "--json", ok=False)
        data = json.loads(out)
        self.assertFalse(data["ok"])
        self.assertTrue(data["errors"])
        self.assertIsInstance(data["warnings"], list)

    def test_sources_subcommand_and_cli_override_mode(self):
        override = self.work / "override-sources.json"
        local_agent = self.work / "local-agent"
        agent_source(local_agent)
        write_json(override, {
            "source_mode": "local",
            "agent": {"url": "https://git.internal.example/agent.git", "ref": "release", "local_path": "local-agent"},
        })
        info = json.loads(self.cli("sources", "--sources", override))
        self.assertEqual(info["source_mode"], "local")
        self.assertEqual(info["repos"]["agent"]["url"], "https://git.internal.example/agent.git")
        self.assertEqual(info["repos"]["agent"]["ref"], "release")
        self.assertTrue(info["repos"]["agent"]["local_exists"])
        preview = json.loads(self.cli(
            "new", self.root, "--name", "demo", "--base", "none",
            "--capabilities", "agent", "--sources", override, "--dry-run",
        ))
        self.assertEqual(preview["source_mode"], "local")
        self.assertEqual(preview["sources"]["repos"]["agent"]["url"], "https://git.internal.example/agent.git")

    def test_sources_local_path_expands_tilde(self):
        override = self.work / "tilde-sources.json"
        write_json(override, {"agent": {"local_path": "~/custom-agent-template"}})
        info = json.loads(self.cli("sources", "--sources", override))
        self.assertEqual(Path(info["repos"]["agent"]["local_path"]), (Path.home() / "custom-agent-template").resolve())

    def test_agent_lock_never_ignores_dependency_drift(self):
        from project_init.frontend import read_package
        identity = {"name": "fixture", "version": "1.0.0"}
        package = dict(identity, dependencies={"react-markdown": "10.1.0"}, devDependencies={"ts": "6"})
        write_json(self.root / "package.json", package)
        root = dict(identity, devDependencies={"ts": "6"})
        lock = dict(identity, packages={"": root})
        write_json(self.root / "package-lock.json", lock)
        with self.assertRaisesRegex(ValueError, "dependencies"):
            read_package(self.root)
        root["dependencies"] = package["dependencies"]
        for key, bad in (("devDependencies", {}), ("dependencies", {"react-markdown": "10.0.0"}),
                         ("peerDependencies", {"x": "1"}), ("optionalDependencies", {"y": "1"})):
            with self.subTest(group=key):
                lock["packages"][""] = {**root, key: bad}
                write_json(self.root / "package-lock.json", lock)
                with self.assertRaisesRegex(ValueError, key):
                    read_package(self.root)

    def test_retired_role_rejected_before_source_resolution(self):
        m = project_plan(self.root, "demo", "java-react")
        m["sources"]["repos"]["app"] = {"mode": "local", "ref": "main", "url": "", "commit": None}
        path = self.root / MANIFEST
        write_json(path, m)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["add", "mcp", "--target", str(self.root)])
        for operation, flags in (("template-diff", []), ("template-sync", ["--to", "main", "--dry-run"]),
                                 ("template-finalize", ["--commit", "1" * 40, "--dry-run"])):
            self.assertIn("未安装组件", self.cli(operation, "mcp", "--target", self.root, *flags, ok=False))
        self.assertEqual(read_json(path), m)
        m["components"]["mcp"] = dict(m["components"]["backend"])
        write_json(path, m)
        self.assertIn("项目清单非法", self.cli("doctor", self.root, ok=False))

    def test_removed_service_and_missing_app(self):
        new = ("new", self.root, "--name", "demo", "--base", "java-react", "--dry-run")
        for args in (("--capabilities", "mcp"), ("--port", "mcp=15017")):
            self.cli(*new, "--source-mode", "git", *args, ok=False)
        cfg = self.work / "sources.json"
        write_json(cfg, {"mcp": {"local_path": "missing"}})
        self.cli("sources", "--sources", cfg, ok=False)
        write_json(cfg, {"app": {"local_path": "missing"}})
        self.assertIn("app", self.cli(*new, "--source-mode", "local", "--sources", cfg, ok=False))
        info = json.loads(self.cli("sources"))
        self.assertEqual(set(info["repos"]), {"app", "agent"})
        self.assertFalse(self.root.exists())


class IntegrationTests(CommandCase):
    def create(self, base, *caps, flat=False, path=None, commit=False, overrides=()):
        if base != "none" or "algorithm" in caps:
            require_repo("app")
        if "agent" in caps:
            require_repo("agent")
        args = ["new", self.root, "--base", base, "--name", "示例", "--project-id", "demo"]
        if not commit:
            args.append("--no-commit")
        if caps:
            args.extend(["--capabilities", *caps])
        if flat:
            args.extend(["--layout", "flat"])
        if path:
            args.extend(["--public-path", path])
        if "--source-mode" not in overrides:
            args.extend(["--source-mode", "local"])
        output = self.cli(*args, *overrides)
        self.cli("doctor", self.root)
        manifest = read_json(self.root / MANIFEST)
        self.assertEqual(manifest["initializer"], {"created_version": "0.2.0", "current_version": "0.2.0"})
        self.assertIn("dev.ps1", output)
        self.assertIn("$setup-matt-pocock-skills", output)
        for path in (".scratch", "docs/agents", "GLOSSARY.md", "GLOSSARY-MAP.md", "docs/adr", "CONTEXT.md"):
            self.assertFalse((self.root / path).exists(), path)
        for doc in self.root.rglob("AGENTS.md"):
            self.assertNotRegex(read_text(doc), r"## Agent skills|docs/agents/|\.scratch/<", str(doc))
        self.assertNotIn("agents/issue-tracker.md", read_text(self.root / "docs/README.md"))
        self.assertNotIn("\\", read_text(self.root / MANIFEST))
        return output

    def test_java_react_app_only(self):
        repo = require_repo("app")
        config = self.work / "app-only.json"
        write_json(config, {"app": {"local_path": str(repo)}, "agent": {"local_path": "absent"}})
        self.create("java-react", overrides=("--sources", config))
        m = read_json(self.root / MANIFEST)
        self.assertEqual(set(m["components"]), {"frontend", "backend"})
        self.assertEqual(list(m["sources"]["repos"]), ["app"])
        for rel in ("deploy/compose.yaml", "deploy/compose.dev.yaml", "scripts/dev.sh",
                    "scripts/dev.ps1", "README.md", "docs/STATUS.md"):
            self.assertNotRegex(read_text(self.root / rel), r"(?i)\bmcp\b|15017|AGENT_PROXY_TARGET|/chat/")
        self.assertEqual(m["sources"]["repos"]["app"]["commit"], git(repo, "rev-parse", "HEAD"))
        self.assertEqual(m["wiring"], {"agent": False, "application": {
            "session_owner": "backend", "entry": "business", "api_target": "backend"}})
        self.assertNotIn(str(repo), read_text(self.root / MANIFEST))
        self.assertFalse((self.root / "scripts/sync-agent-lock.cjs").exists())
        self.assertTrue((self.root / "services/backend/docs/database/README.md").is_file())
        self.assertIn('AUTH_COOKIE_PATH: "/api"', read_text(self.root / "deploy/compose.yaml"))
        self.assertTrue((self.root / "standards/auth-contract.md").is_file())
        front = self.root / "services/frontend"
        for name in ("src/app/modules/registry.ts", "deploy/nginx/site.conf.template", "vite.config.ts"):
            self.assertEqual((front / name).read_bytes(),
                             git(repo, "show", "HEAD:react-frontend-template/" + name, binary=True))
        for name in ("package.json", "package-lock.json"):
            expected = json.loads(git(repo, "show", "HEAD:react-frontend-template/" + name))
            identity = dict(name="demo-frontend", version="0.1.0")
            expected.update(identity)
            if name == "package.json":
                expected["description"] = "示例"
            else:
                expected["packages"][""].update(identity)
            self.assertEqual(read_json(front / name), expected)

        # Simulate a team-owned directory that must never be overwritten by add.
        conflict = self.root / "services/algorithm/owned.txt"
        conflict.parent.mkdir()
        conflict.write_text("keep")
        out = self.cli("add", "algorithm", "--target", self.root, "--sources", config, "--source-mode", "local", ok=False)
        self.assertIn("组件目录已存在", out)
        self.assertEqual(conflict.read_text(), "keep")
        self.assertEqual(read_json(self.root / MANIFEST), m)

    def test_check_local_routing_and_lock(self):
        self.create("java-react", path="/tools/", overrides=("--port", "frontend=15210", "--port", "backend=15211"))
        front = self.root / "services/frontend"
        for name in ("deploy/compose.dev.yaml", "deploy/compose.yaml"):
            compose = read_text(self.root / name)
            self.assertIn('AUTH_COOKIE_PATH: "/tools/api"', compose)
            self.assertIn('127.0.0.1:15210:15010', compose)
            self.assertIn('127.0.0.1:15211:15011', compose)
            self.assertIn('API_PROXY_TARGET: "http://backend:15011"', compose)
        self.assertIn('AUTH_WEB_ORIGINS:', read_text(self.root / "deploy/compose.yaml"))
        lock = front / "package-lock.json"
        data = read_json(lock)
        for key in ("name", "version", "dependencies", "devDependencies"):
            with self.subTest(key=key):
                broken = read_json(lock)
                broken["packages"][""][key] = {} if key.endswith("ependencies") else "bad"
                write_json(lock, broken)
                self.assertIn("package-lock.json", self.cli("doctor", self.root, ok=False))
                self.assertEqual(read_json(lock), broken)
                write_json(lock, data)
        for name, old, bad in (
            ("vite.config.ts", "target: apiProxyTarget,", "target: agentProxyTarget,"),
            ("vite.config.ts", "values.API_PROXY_TARGET", "values.AGENT_PROXY_TARGET"),
            ("vite.config.ts", "rewrite: (url) => rewriteApiPath(url, paths.base),", ""),
            ("vite.config.ts", "", "\nproxy[`${paths.base}mcp/`] = { target: 'http://bad' };\n"),
            ("vite.config.ts", "", "\nproxy[paths.base + 'mcp'] = { target: 'http://bad' };\n"),
            ("deploy/nginx/site.conf.template", "${API_PROXY_TARGET}/api;", "http://bad/api;"),
            ("deploy/nginx/site.conf.template", "${API_PROXY_TARGET}/api/;", "${API_PROXY_TARGET}/;"),
            ("deploy/nginx/site.conf.template", "location ^~ ${BASE}api/", "location ^~ /api/"),
            ("deploy/nginx/site.conf.template", "location = ${BASE}api ", "location = $BASEapi "),
            ("../backend/.env.example", "localhost:15210", "localhost:15010"),
            ("../backend/startup.json", "127.0.0.1:15210", "127.0.0.1:15211"),
            ("vite.config.ts", "", "\nconst extra = { proxy: { '/mcp': 'http://bad' } };\n"),
            ("vite.config.ts", "", "\nproxy['/mcp'] = { target: 'http://bad' };\n"),
            ("deploy/nginx/site.conf.template", "", "\nlocation ^~ ${BASE}mcp/ { proxy_pass http://bad; }\n"),
            ("src/app/modules/registry.ts", "", "\nimport agent from '../../modules/agent/manifest';\n"),
            (".env.example", "", "\nAGENT_PROXY_TARGET=http://bad\n"),
            ("startup.json", "127.0.0.1:15211", "127.0.0.1:15210"),
            ("../../deploy/compose.dev.yaml", "backend:15011", "backend:15211"),
            ("../../deploy/compose.yaml", "backend:15011", "backend:15010"),
        ):
            with self.subTest(name=name, anchor=old or bad):
                path = front / name
                original = read_text(path)
                self.assertIn(old, original)
                path.write_text(original.replace(old, bad) if old else original + bad, encoding="utf-8")
                try:
                    self.assertIn(path.name, self.cli("doctor", self.root, ok=False))
                finally:
                    path.write_text(original, encoding="utf-8")
        with (front / "vite.config.ts").open("a", encoding="utf8") as stream:
            stream.write("\n// proxy['/mcp'] = { target: 'http://disabled' };\n")
        self.cli("doctor", self.root)

    def test_missing_runtime_config_prevents_delivery_and_fails_doctor(self):
        src = self.work / "app"
        snapshot(require_repo("app"), "HEAD", src, ["react-frontend-template", "standards"])
        cfg = self.work / "sources.json"
        write_json(cfg, {"app": {"local_path": "app"}})
        new = ("--name", "Example", "--base", "react-frontend", "--sources", cfg, "--source-mode", "local", "--no-commit")
        self.cli("new", self.root, *new)
        for env in ("local", "test", "production"):
            rel = f"runtime-config/runtime-config.{env}.json"
            for stage, base in (("new", src / "react-frontend-template"), ("doctor", self.root / "services/frontend")):
                with self.subTest(env=env, stage=stage):
                    path = base / rel
                    original = path.read_bytes()
                    path.unlink()
                    try:
                        if stage == "new":
                            target = self.work / env
                            out = self.cli("new", target, *new, ok=False)
                            self.assertFalse(target.exists())
                        else:
                            out = self.cli("doctor", self.root, ok=False)
                        self.assertIn(path.name, out)
                    finally:
                        path.write_bytes(original)

    def test_default_http_origin_and_invalid_template_routes(self):
        self.create("java-react", path="/tools/", overrides=("--port", "frontend=80"))
        for env in ("local",):
            lines = read_text(self.root / "services/backend" / f".env.{env}").splitlines()
            self.assertIn("AUTH_WEB_ORIGINS=http://127.0.0.1,http://localhost", lines)
        runtime = read_json(self.root / "services/frontend/runtime-config/runtime-config.local.json")
        origins = runtime["platform"]["postMessageOriginAllowlist"]
        self.assertIn("http://localhost", origins)
        self.assertIn("http://127.0.0.1", origins)
        self.assertIn("http://127.0.0.1:18081", origins)
        self.cli("doctor", self.root)
        src = self.work / "app"
        snapshot(require_repo("app"), "HEAD", src, ["react-frontend-template", "java-backend-template", "standards"])
        cfg = self.work / "sources.json"
        write_json(cfg, {"app": {"local_path": "app"}})
        front = src / "react-frontend-template"
        for path, old, bad in (
            (front / "vite.config.ts", "rewriteApiPath(url, paths.base)", "url"),
            (front / "deploy/nginx/site.conf.template", "${API_PROXY_TARGET}/api/;", "http://bad/api/;"),
        ):
            path.write_text(read_text(path).replace(old, bad), encoding="utf-8")
        target = self.work / "rejected"
        out = self.cli("new", target, "--name", "Demo", "--base", "java-react", "--source-mode", "local",
                       "--sources", cfg, "--no-commit", ok=False)
        self.assertFalse(target.exists())
        self.assertIn("vite.config.ts", out)
        self.assertIn("site.conf.template", out)

    def test_isolated_public_files_and_auth_settings(self):
        src = self.work / "app"
        snapshot(require_repo("app"), "HEAD", src, ["react-frontend-template", "java-backend-template", "standards"])
        cfg = self.work / "sources.json"
        write_json(cfg, {"app": {"local_path": "app"}})
        back = src / "java-backend-template"
        for env in ("local", "test", "production"):
            write_text(back / (".env." + env), "DO_NOT_EXPORT=private-fixture")
        forbidden = (".env", ".env.local.local", "docs/.scratch/note.md", "app-core/secret.key", "target/file")
        for name in forbidden:
            (back / name).parent.mkdir(parents=True, exist_ok=True)
            (back / name).write_text("private-fixture")
        self.create("java-react", path="/tools/", overrides=("--sources", cfg, "--port", "frontend=15210"))
        dest = self.root / "services/backend"
        for name in forbidden:
            self.assertFalse((dest / name).exists())
        for env in ("local", "test", "production"):
            lines = read_text(dest / (".env." + env)).splitlines()
            self.assertIn("AUTH_COOKIE_PATH=/tools/api", lines)
            self.assertNotIn("DO_NOT_EXPORT=private-fixture", lines)
            expected = "AUTH_WEB_ORIGINS=http://127.0.0.1:15210,http://localhost:15210"
            self.assertEqual(expected in lines, env == "local")

    def test_reject_bad_source_lock_before_identity_rewrite(self):
        src = self.work / "app"
        # A minimal malformed source must fail before any later template rewrites.
        from test_startup_scripts import declaration
        write_json(src / "react-frontend-template/startup.json", declaration("react-frontend", []))
        package = {"name": "sample", "version": "1.0.0", "dependencies": {"react": "19.0.0"}}
        write_json(src / "react-frontend-template/package.json", package)
        write_json(src / "react-frontend-template/package-lock.json",
                   {"name": "sample", "version": "1.0.0", "packages": {"": package}})
        (src / "standards").mkdir()
        cfg = self.work / "sources.json"
        write_json(cfg, {"app": {"local_path": "app"}})
        lock = src / "react-frontend-template/package-lock.json"
        original = lock.read_bytes()
        for level, key in (("root", "name"), ("top", "version"), ("root", "dependencies"), ("missing", "")):
            with self.subTest(level=level, key=key):
                data = json.loads(original)
                if level == "missing":
                    lock.unlink()
                else:
                    node = data if level == "top" else data["packages"][""]
                    node[key] = {} if key == "dependencies" else "wrong"
                    write_json(lock, data)
                self.root = self.work / (level + key)
                out = self.cli("new", self.root, "--name", "demo", "--base", "react-frontend",
                               "--source-mode", "local", "--sources", cfg, "--no-commit", ok=False)
                self.assertIn("package-lock.json", out)
                self.assertFalse(self.root.exists())
                if level != "missing":
                    self.assertEqual(read_json(lock), data)
                lock.write_bytes(original)

    def test_agent_services(self):
        require_repo("agent")
        self.check_service("none", ["agent"])

    def test_services(self):
        for base in ("python-service", "java-service", "java-backend", "python-backend"):
            self.check_service(base, [])

    def check_service(self, base, caps):
        for flat in (False, True):
            with self.subTest(base=base, caps=caps, flat=flat):
                self.root = self.work / f"{base}-{''.join(caps)}-{flat}"
                self.create(base, *caps, flat=flat)
                self.assertTrue((self.root / ('.' if flat else 'services/' + (caps or ['backend'])[0]) / 'tests').is_dir())
                if caps == ["agent"]:
                    service = self.root if flat else self.root / "services/agent"
                    manifest = read_json(self.root / MANIFEST)
                    self.assertEqual(manifest["startup"]["storage"], {"agent": "postgresql"})
                    storage = next(i for i in read_json(service / "startup.json")["inputs"] if i["key"] == "DATABASE_TYPE")
                    self.assertEqual(storage["defaults"], {"local": "postgresql", "test": "postgresql", "production": "postgresql"})
                    for name in (".env.example", ".env.local", ".env.test", ".env.production"):
                        self.assertIn("DATABASE_TYPE=postgresql", read_text(service / name).splitlines(), name)
                    self.assertTrue((self.root / "deploy/compose.prepare.yaml").is_file())
                    self.assertIn('DATABASE_TYPE: "postgresql"', read_text(self.root / "deploy/compose.dev.yaml"))
                    self.assertIn('DATABASE_TYPE: "postgresql"', read_text(self.root / "deploy/compose.yaml"))
                    for forbidden in ("dev.sh", "dev.ps1", "test-host"):
                        self.assertFalse((self.root / forbidden).exists(), forbidden)
                        self.assertFalse((service / forbidden).exists(), forbidden)
                    for base_dir in dict.fromkeys((self.root, service)):
                        leaked = base_dir / "dev.ps1"
                        leaked.write_text("# leaked\n", encoding="utf-8")
                        self.assertIn("禁止交付", self.cli("doctor", self.root, ok=False))
                        leaked.unlink()
                    guide = read_text(service / "docs/business-agent.md")
                    self.assertIn("app/business/agent.py", guide)
                    self.assertIn("PostgreSQL", guide)
                    self.assertNotIn("renderers/", guide)
                    app = read_json(service / "application.json")
                    self.assertNotIn("baseline", app)
                    private = service / ".env.local"
                    private.write_text("MODEL_NAME=local\n")
                    self.cli("doctor", self.root)
                    binding = service / ".startup/local.json"
                    write_json(binding, {})
                    ignored = git(self.root, "check-ignore", "--", binding.relative_to(self.root).as_posix())
                    self.assertEqual(Path(ignored.strip()).name, "local.json")
                    git(self.root, "add", "-f", str(binding))
                    self.assertIn(".startup", self.cli("doctor", self.root, ok=False))
                    git(self.root, "rm", "--cached", "-q", "--", str(binding))
                    git(self.root, "add", "-f", str(private))
                    self.cli("doctor", self.root, ok=False)

    def test_standalone_agent_explicit_sqlite_and_root_exclusion(self):
        repo = require_repo("agent")
        source = self.work / "agent-with-root-dev"
        snapshot(repo, "HEAD", source, ["backend"], agent=True)
        write_text(source / "dev.ps1", "# template repo root only\n")
        write_text(source / "dev.sh", "#!/usr/bin/env bash\n")
        write_text(source / "test-host/index.html", "<html></html>\n")
        cfg = self.work / "agent-root.json"
        write_json(cfg, {"agent": {"local_path": "agent-with-root-dev"}, "app": {"local_path": "missing"}})
        for flat in (False, True):
            with self.subTest(flat=flat):
                self.root = self.work / f"agent-sqlite-{flat}"
                self.create("none", "agent", flat=flat,
                            overrides=("--sources", cfg, "--database-type", "sqlite"))
                service = self.root if flat else self.root / "services/agent"
                manifest = read_json(self.root / MANIFEST)
                self.assertEqual(manifest["startup"]["storage"], {"agent": "sqlite"})
                storage = next(i for i in read_json(service / "startup.json")["inputs"] if i["key"] == "DATABASE_TYPE")
                self.assertEqual(storage["defaults"], {"local": "sqlite", "test": "postgresql", "production": "postgresql"})
                self.assertIn("DATABASE_TYPE=sqlite", read_text(service / ".env.example").splitlines())
                self.assertIn("DATABASE_TYPE=sqlite", read_text(service / ".env.local").splitlines())
                self.assertIn("DATABASE_TYPE=postgresql", read_text(service / ".env.test").splitlines())
                self.assertIn("DATABASE_TYPE=postgresql", read_text(service / ".env.production").splitlines())
                self.assertFalse((self.root / "deploy/compose.prepare.yaml").exists())
                self.assertIn('DATABASE_TYPE: "sqlite"', read_text(self.root / "deploy/compose.dev.yaml"))
                self.assertIn('DATABASE_TYPE: "postgresql"', read_text(self.root / "deploy/compose.yaml"))
                self.assertIn("SQLite", read_text(service / "docs/business-agent.md"))
                self.assertIn("SQLite", read_text(self.root / "docs/STATUS.md"))
                for forbidden in ("dev.ps1", "dev.sh", "test-host"):
                    self.assertFalse((self.root / forbidden).exists(), forbidden)
                    self.assertFalse((service / forbidden).exists(), forbidden)

    def test_combined_services(self):
        self.create("python-service", "algorithm")
        (self.root / "services/backend/.env.local").unlink()
        (self.root / "services/algorithm/.env.test").unlink()
        self.cli("doctor", self.root)
        self.cli("env", self.root, "--apply", "--json")
        self.assertTrue((self.root / "services/backend/.env.local").exists())
        self.assertTrue((self.root / "services/algorithm/.env.test").exists())

    def test_add_preserves_custom_indexes_and_refreshes_unedited_rules(self):
        require_repo("app")
        # Explicit SQLite standalone Agent refuses adding a second service without leaving partial changes.
        self.create("none", "agent", overrides=("--database-type", "sqlite"))
        before = (self.root / MANIFEST).read_bytes()
        self.assertIn("SQLite", self.cli("add", "algorithm", "--target", self.root, "--source-mode", "local", ok=False))
        self.assertEqual((self.root / MANIFEST).read_bytes(), before)
        self.assertFalse((self.root / "services/algorithm").exists())

        self.root = self.work / "agent-pg-add"
        self.create("none", "agent")
        edited = ("README.md", "docs/README.md")
        for path in edited:
            (self.root / path).write_bytes(b"# Team documentation\r\n")
        output = self.cli("add", "algorithm", "--target", self.root, "--source-mode", "local")
        for path in edited:
            self.assertIn(f"保留已修改的 {path}", output)
            self.assertEqual((self.root / path).read_bytes(), b"# Team documentation\r\n")
        rules = read_text(self.root / "AGENTS.md")
        self.assertIn("(services/algorithm/AGENTS.md)", rules)
        self.assertIn("(standards/README.md)", rules)
        self.assertNotIn("## Agent skills", rules)
        self.cli("doctor", self.root)

    def test_python_host(self):
        self.create("python-react")
        manifest = read_json(self.root / MANIFEST)
        self.assertEqual(set(manifest["sources"]["repos"]), {"app"})
        self.assertEqual(manifest["wiring"]["application"]["session_owner"], "backend")
        self.assertIn("AUTH_COOKIE_PATH=/api", read_text(self.root / "services/backend/.env.local").splitlines())
        self.assertIn("API_PROXY_TARGET=http://127.0.0.1:15012",
                      read_text(self.root / "services/frontend/.env.local").splitlines())
        exporter = self.root / "services/backend/scripts/export_openapi.py"
        write_text(exporter, "# Full export only\n")
        self.assertIn("--scope application", self.cli("doctor", self.root))
        self.assertFalse((self.root / "services/frontend/src/modules/agent").exists())
        self.assertIn("services/backend/src/app/bootstrap/", read_text(self.root / "AGENTS.md"))
        (self.root / "services/backend/application.json").unlink()
        self.assertIn("application.json", self.cli("doctor", self.root, ok=False))
        rules = self.root / "services/frontend/AGENTS.md"
        rules.write_text(read_text(rules) + "\n[broken](../../standards/missing.md)\n", encoding="utf-8")
        self.cli("doctor", self.root, ok=False)

    def test_python_application_settings_and_doctor(self):
        src = self.work / "app"
        snapshot(require_repo("app"), "HEAD", src, ["react-frontend-template", "python-backend-template", "standards"])
        cfg = self.work / "sources.json"
        write_json(cfg, {"app": {"local_path": "app"}, "agent": {"local_path": "missing"}})
        self.create("python-react", path="/tools/", overrides=(
            "--sources", cfg, "--port", "frontend=15210", "--port", "backend=15212"))
        back = self.root / "services/backend"
        front = self.root / "services/frontend"
        lock = read_json(src / "react-frontend-template/package-lock.json")
        package = read_json(front / "package.json")
        for item in (lock, lock["packages"][""]):
            item.update(name=package["name"], version=package["version"])
        self.assertEqual(read_json(front / "package-lock.json"), lock)
        for folder in ("src/app/sql", "docs/database"):
            source = src / "python-backend-template" / folder
            sql = list(source.rglob("*.sql"))
            self.assertTrue(sql)
            for path in sql:
                self.assertEqual(path.read_bytes(), (back / folder / path.relative_to(source)).read_bytes())
        for env in ("local", "test", "production"):
            lines = read_text(back / f".env.{env}").splitlines()
            for entry in ("SERVER_PORT=15212", "APP_API_PREFIX=/api", "APP_NAME=demo-backend",
                          "AUTH_COOKIE_PATH=/tools/api", "AUTH_EXPIRE_MINUTES=4320", "AUTH_COOKIE_PERSISTENT=true"):
                self.assertIn(entry, lines)
            self.assertFalse(any(i.startswith(("AUTH__", "APP_ENV=")) for i in lines))
            self.assertEqual("AUTH_WEB_ORIGINS=http://127.0.0.1:15210,http://localhost:15210" in lines,
                             env == "local")
        for path, old, new in (
            (back / ".env.example", "SERVER_PORT=15212", "SERVER_PORT=15211"),
            (back / "startup.json", "demo-backend", "other"),
            (back / ".env.example", "AUTH_COOKIE_PATH=/tools/api", "AUTH_COOKIE_PATH=/api"),
            (front / ".env.example", "127.0.0.1:15212", "127.0.0.1:15011"),
            (self.root / "deploy/compose.dev.yaml", "15212:15012", "15212:15212"),
            (self.root / "deploy/compose.yaml", "AUTH_WEB_ORIGINS", "AUTH__WEB_ORIGINS"),
        ):
            with self.subTest(file=path.name, key=old):
                original = read_text(path)
                self.assertIn(old, original)
                write_text(path, original.replace(old, new))
                try:
                    self.assertIn(path.name, self.cli("doctor", self.root, ok=False))
                finally:
                    write_text(path, original)
        set_env(back / ".env.local", {"AUTH_EXPIRE_MINUTES": "1", "AUTH_COOKIE_PERSISTENT": "false"})
        self.cli("doctor", self.root)
        module = front / "src/modules/agent"
        module.mkdir()
        self.assertIn("Agent", self.cli("doctor", self.root, ok=False))
        module.rmdir()
        lock = src / "python-backend-template/uv.lock"
        marker = 'source = { virtual = "." }'
        before, sep, after = read_text(lock).partition(marker)
        self.assertTrue(sep)
        write_text(lock, before.rsplit("version =", 1)[0] + 'version = "999.0.0"\n' + marker + after)
        rejected = self.work / "wrong-lock"
        out = self.cli("new", rejected, "--name", "Demo", "--base", "python-react", "--sources", cfg,
                       "--source-mode", "local", "--no-commit", ok=False)
        self.assertIn("uv.lock", out)
        self.assertFalse(rejected.exists())

    def test_auth_standard_relative_references(self):
        src = self.work / "app"
        snapshot(require_repo("app"), "HEAD", src, [
            "java-backend-template", "python-backend-template", "react-frontend-template", "standards"])
        cfg = self.work / "sources.json"
        write_json(cfg, {"app": {"local_path": "app"}})
        docs = src / "standards"
        auth = docs / "auth-contract.md"
        guide = src / "python-backend-template/docs/guide.md"
        write_text(auth, "[bridge](agent-access-v1.md)\n")
        write_text(guide, "[bridge](../../standards/agent-access-v1.md)\n")
        write_text(docs / "agent-access-v1.md", "[samples](./agent-access-v1.json)\n")
        write_json(docs / "agent-access-v1.json", {"test": "public"})
        write_text(docs / "extra.md", "unrelated")
        for base in ("python-react", "java-react"):
            self.root = self.work / base
            self.create(base, overrides=("--sources", cfg))
            with self.subTest(base=base):
                target = self.root / "standards"
                self.assertFalse((target / "extra.md").exists())
                for name in ("agent-access-v1.md", "agent-access-v1.json"):
                    path = target / name
                    self.assertTrue(path.is_file(), name)
                    path.unlink()
                    self.assertIn(name, self.cli("doctor", self.root, ok=False))
                    shutil.copyfile(docs / name, path)
        (docs / "agent-access-v1.json").unlink()
        dest = self.work / "incomplete"
        new = ("--name", "Demo", "--base", "python-react", "--sources", cfg, "--source-mode", "local", "--no-commit")
        self.assertIn("agent-access-v1.json", self.cli("new", dest, *new, ok=False))
        self.assertFalse(dest.exists())
        write_text(auth, "No linked contract\n")
        # The guide still links to the now unselected standard.
        broken = self.cli("new", dest, *new, ok=False)
        self.assertIn("services/backend/docs/guide.md", broken)
        self.assertIn("../../../standards/agent-access-v1.md", broken)
        self.assertFalse(dest.exists())
        write_text(guide, "No linked contract\n")
        self.cli("new", dest, *new)
        self.assertFalse((dest / "standards/agent-access-v1.md").exists())
        self.assertFalse((dest / "standards/agent-access-v1.json").exists())
        self.cli("doctor", dest)

    def require_ui_baseline(self):
        require_repo("agent")
        app = require_repo("app")
        if not git(app, "ls-tree", "--name-only", "HEAD", "--", "combinations/react-agent/package-lock.json"):
            self.skipTest("当前 app HEAD 未交付 React + Agent 组合锁，另用受审组合验证")

    def test_frontend_routes(self):
        self.require_ui_baseline()
        for base in ("java-react", "python-react"):
            for path in ("/", "/tools/"):
                with self.subTest(base=base, path=path):
                    self.root = self.work / (base + str(len(path)))
                    out = self.create(base, "agent", "algorithm", path=path,
                                      overrides=("--port", "agent=15073", "--port", "frontend=9050"))
                    self.assertFalse((self.root / "scripts/sync-agent-lock.cjs").exists())
                    self.assertEqual(read_json(self.root / MANIFEST)["wiring"]["agent_entries"], ["drawer"])
                    self.assertIn("services/frontend/src/modules/agent", read_text(self.root / "project-manifest.json"))
                    self.assertIn("AGENT_PROXY_TARGET=http://127.0.0.1:15073", read_text(self.root / "services/frontend/.env.local"))
                    self.assertTrue((self.root / "services/frontend/src/modules/agent/manifest.ts").is_file())
                    self.assertTrue((self.root / "services/frontend/src/modules/agent/AgentSlot.tsx").is_file())
                    self.assertIn("agent", read_text(self.root / "services/frontend/src/app/modules/registry.ts"))
                    (self.root / "services/frontend/src/modules/agent/AgentSlot.tsx").unlink()
                    self.cli("doctor", self.root, ok=False)

    def test_incremental(self):
        self.require_ui_baseline()
        with patch.dict(os.environ, {"GIT_AUTHOR_NAME": "Test", "GIT_COMMITTER_NAME": "Test",
                                     "GIT_AUTHOR_EMAIL": "test@example.invalid", "GIT_COMMITTER_EMAIL": "test@example.invalid"}):
            self.create("java-react", commit=True)
        self.assertEqual(git(self.root, "status", "--porcelain"), "")
        business = self.root / "services/backend/extra.md"
        business.write_text("keep me")
        cfg = self.root / "deploy/compose.yaml"
        original = cfg.read_bytes()
        cfg.write_bytes(original + b"# custom")
        self.cli("add", "agent", "--target", self.root, "--source-mode", "local", ok=False)
        self.assertFalse((self.root / "services/agent").exists())
        cfg.write_bytes(original)
        # Simulate the post-initialization skill and the team's edits, without a triage installation.
        rules = self.root / "AGENTS.md"
        rules.write_text(read_text(rules) + "\n## Agent skills\n\n### Issue tracker\n"
                         "见[工单](docs/agents/issue-tracker.md)。\n\n### Domain docs\n"
                         "见[术语](docs/agents/domain.md)。\n", encoding="utf-8")
        (self.root / "docs/agents").mkdir()
        (self.root / ".scratch/order").mkdir(parents=True)
        owned = ["docs/agents/domain.md", "docs/agents/issue-tracker.md", "CLAUDE.md", "GLOSSARY.md",
                 ".scratch/order/spec.md", "docs/STATUS.md", "standards/README.md"]
        for name in owned:
            (self.root / name).write_text(f"# 团队维护 {name}\n", encoding="utf-8")
        saved = {p: p.read_bytes() for p in [rules, *(self.root / name for name in owned)]}
        for cap in ("agent", "algorithm"):
            result = self.cli("add", cap, "--target", self.root, "--source-mode", "local")
            self.assertIn("保留已修改的 AGENTS.md", result)
            self.cli("doctor", self.root)
            for path, data in saved.items():
                self.assertEqual(path.read_bytes(), data, path)
            self.assertFalse((self.root / "docs/agents/triage-labels.md").exists())
            self.assertFalse((self.root / ".scratch/.gitkeep").exists())
            self.assertIn(f"| {cap} |", read_text(self.root / "README.md"))
            self.assertIn(f"../services/{cap}/docs/", read_text(self.root / "docs/README.md"))
            self.assertEqual(business.read_text(), "keep me")
            self.cli("add", cap, "--target", self.root, "--source-mode", "local", ok=False)
        self.assertEqual(git(self.root, "rev-list", "--count", "HEAD"), "1")
        self.assertIn("renderers/index.ts", read_text(self.root / "services/agent/docs/business-agent.md"))
        lock = self.root / "services/frontend/package-lock.json"
        data = read_json(lock)
        data["packages"][""]["devDependencies"] = {}
        write_json(lock, data)
        self.assertIn("devDependencies", self.cli("doctor", self.root, ok=False))

    def test_legacy_project_stays_legacy(self):
        require_repo("app")
        plan = project_plan(self.root, "orders", "java-react", version="2.3.4", services_dir="")
        del plan["initializer"]
        plan["sources"]["repos"]["app"] = {"mode": "local", "ref": "main", "url": "", "commit": None}
        write_json(self.root / MANIFEST, plan)
        original = (self.root / MANIFEST).read_bytes()
        for cap in ("agent", "algorithm"):
            for extra in ([], ["--dry-run"]):
                message = self.cli("add", cap, "--target", self.root, "--source-mode", "local", *extra, ok=False)
                self.assertIn("独立评估接管", message)
                self.assertEqual(original, (self.root / MANIFEST).read_bytes())
        self.assertEqual(list(self.root.iterdir()), [self.root / MANIFEST])

    def test_runtime_doctor_and_conflict(self):
        require_repo("app")
        self.create("none", "agent", overrides=("--version", "2.1.3"))
        plan = read_json(self.root / MANIFEST)
        self.assertEqual(plan["project"]["version"], "2.1.3")
        dev = self.root / "scripts/dev.sh"
        content = read_text(dev)
        dev.write_text(content.replace("startup.py", "other.py"), encoding="utf-8")
        self.assertIn("scripts/dev.sh", self.cli("doctor", self.root, ok=False))
        dev.write_text(content + "# team edit\n", encoding="utf-8")
        # The role-independent wrapper can stay customized; only a changed plan must be replaced.
        script = self.root / "scripts/startup.py"
        write_text(script, read_text(script) + "# team edit\n")
        self.assertIn("startup.py", self.cli("add", "algorithm", "--target", self.root, "--source-mode", "local", ok=False))
        self.assertTrue(read_text(dev).endswith("# team edit\n"))
        self.assertFalse((self.root / "services/algorithm").exists())
        self.assertEqual(read_json(self.root / MANIFEST), plan)
        (self.root / "scripts/dev.ps1").unlink()
        self.assertIn("dev.ps1", self.cli("doctor", self.root, ok=False))
        plan["initializer"]["current_version"] = "9.0.0"
        write_json(self.root / MANIFEST, plan)
        self.assertIn("current_version", self.cli("doctor", self.root, ok=False))

    def test_git_sources(self):
        self.require_ui_baseline()
        sources = self.work / "sources.json"
        # Match the committed pair checked by require_ui_baseline, even before release to main.
        write_json(sources, {key: {"url": config["local_path"].as_uri(),
                                   "ref": git(config["local_path"], "rev-parse", "HEAD")}
                             for key, config in configuration(None).items()})
        self.create("python-react", "agent", overrides=("--sources", sources, "--source-mode", "git"))
        self.assertNotIn("file://", read_text(self.root / MANIFEST))

    def test_interactive_git_confirm(self):
        repo = require_repo("agent")
        config = self.work / "mirror.json"
        ref = git(repo, "branch", "--show-current") or "HEAD"
        expected = git(repo, "rev-parse", ref)
        write_json(config, {"agent": {"url": repo.as_uri(), "ref": ref}})
        with patch("builtins.input", side_effect=[str(self.root), "example", "none", "none", "agent", "", "y"]):
            self.cli("new", "--interactive", "--source-mode", "git", "--sources", config, "--no-commit")
        manifest = read_json(self.root / MANIFEST)
        self.assertEqual(manifest["sources"]["repos"]["agent"]["commit"], expected)
        self.assertEqual(manifest["components"]["agent"]["source_commit"], expected)
        self.cli("doctor", self.root)

    def test_interactive_local_resolves_once(self):
        require_repo("agent")
        def dirty_repo(cwd, *args, **kwargs):
            if args[0] == "status":
                return " M README.md"
            return git(cwd, *args, **kwargs)

        with patch("project_init.source.git", side_effect=dirty_repo) as commands, \
                patch("builtins.input", side_effect=["agent", "", "y"]):
            out = self.cli("new", self.root, "--name", "example", "--base", "none",
                           "--source-mode", "local", "--interactive", "--no-commit")
        self.assertEqual(out.count("存在未提交改动"), 1)
        self.assertEqual(sum(call.args[1] == "rev-parse" for call in commands.call_args_list), 1)
        self.cli("doctor", self.root)

    def test_unversioned_directory(self):
        source = self.work / "plain"
        repo = require_repo("agent")
        snapshot(repo, "HEAD", source, ["backend"], agent=True)
        shutil.copyfile(source / "backend/.env.example", source / "backend/.env.local")
        (source / "backend/app/.env.private").write_text("private")
        for name in ("embedded_mcp", "external_mcp"):
            (source / f"backend/app/{name}.py").write_text("fixture")
        config = self.work / "sources.json"
        write_json(config, {"agent": {"local_path": "plain"}, "app": {"local_path": "missing"}})
        self.create("none", "agent", overrides=("--sources", config))
        self.assertTrue((self.root / "services/agent/.env.local").exists())
        self.assertFalse((self.root / "services/agent/app/.env.private").exists())
        for name in ("embedded_mcp", "external_mcp"):
            self.assertEqual(read_text(self.root / f"services/agent/app/{name}.py"), "fixture")
        self.assertIsNone(read_json(self.root / MANIFEST)["sources"]["repos"]["agent"]["commit"])
