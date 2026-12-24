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
from project_init.common import read_json, read_text, write_json
from project_init.plan import MANIFEST, project_plan
from project_init.source import configuration, git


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


class CommandTests(CommandCase):
    def test_windows_rename_retries_once_without_overwriting(self):
        denied = PermissionError()
        denied.winerror = 5
        staged = self.work / "staged"
        with patch("project_init.assembly.time.sleep"), patch.object(Path, "rename", side_effect=[denied, None]) as move:
            assembly._move_new_project(staged, self.root)
            self.assertEqual(move.call_count, 2)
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

    def test_interactive_defaults_include_frontend_backend_and_agent(self):
        with patch("builtins.input", side_effect=[str(self.root), "example", "", "", "", "", "n"]):
            out = self.cli("new", "--interactive", "--source-mode", "git")
        plan = json.loads(out)
        self.assertEqual(set(plan["components"]), {"frontend", "backend", "agent"})
        self.assertEqual(plan["components"]["frontend"]["template"], "react-frontend")
        self.assertEqual(plan["components"]["backend"]["template"], "java-backend")
        self.assertEqual(plan["components"]["agent"]["ports"]["http"], 15016)
        self.assertFalse(self.root.exists())

    def test_capabilities_whitespace_and_null_sources(self):
        config = self.work / "config.json"
        write_json(config, dict(name="sample", base="none", sources=None, source_mode="git"))
        out = self.cli("new", self.root, "--config", config, "--capabilities", " agent, mcp, ", "--dry-run")
        self.assertEqual(set(json.loads(out)["components"]), {"agent", "mcp"})
        with patch("builtins.input", side_effect=["agent, mcp", ""]):
            out = self.cli("new", self.root, "--config", config, "--interactive", "--dry-run")
        self.assertEqual(set(json.loads(out)["components"]), {"agent", "mcp"})

    def test_sources_override_priority_and_relative_paths(self):
        defaults = self.work / "default-sources.json"
        user = self.work / "user-sources.json"
        env_file = self.work / "env-dir" / "sources.json"
        cli_file = self.work / "cli-dir" / "sources.json"
        write_json(defaults, {
            "source_mode": "git",
            "app": {"url": "https://example.invalid/app.git", "ref": "main", "local_path": "d-app"},
            "agent": {"url": "https://example.invalid/agent.git", "ref": "main", "local_path": "d-agent"},
            "mcp": {"url": "https://example.invalid/mcp.git", "ref": "main", "local_path": "d-mcp"},
        })
        write_json(user, {"source_mode": "local", "app": {"local_path": "u-app"}, "agent": {"ref": "user-ref"}})
        write_json(env_file, {"agent": {"local_path": "e-agent", "ref": "env-ref"}})
        write_json(cli_file, {"repos": {"mcp": {"local_path": "c-mcp"}}})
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
            self.assertEqual(repos["mcp"]["local_path"], cli_file.parent / "c-mcp")
            self.assertEqual(repos["app"]["local_path"], user.parent / "u-app")
            (env_file.parent / "e-agent" / "backend").mkdir(parents=True)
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
        (local_agent / "backend").mkdir(parents=True)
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
        write_json(override, {"mcp": {"local_path": "~/custom-mcp-template"}})
        info = json.loads(self.cli("sources", "--sources", override))
        self.assertEqual(Path(info["repos"]["mcp"]["local_path"]), (Path.home() / "custom-mcp-template").resolve())

    def test_add_mcp_standards_only_allows_advanced_app_commit(self):
        app_repo = self.work / "app-repo"
        mcp_repo = self.work / "mcp-repo"
        for repo in (app_repo, mcp_repo):
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
        env = {
            "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
            "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid",
        }
        (app_repo / "standards/java").mkdir(parents=True)
        (app_repo / "standards/python").mkdir(parents=True)
        (app_repo / "standards/templates").mkdir(parents=True)
        (app_repo / "standards/java/a.md").write_text("# java\n", encoding="utf-8")
        (app_repo / "standards/python/p.md").write_text("# python\n", encoding="utf-8")
        (app_repo / "standards/templates/service-feature-design.md").write_text("# design\n", encoding="utf-8")
        with patch.dict(os.environ, env):
            git(app_repo, "add", "-A")
            git(app_repo, "commit", "-q", "-m", "v1")
            app_v1 = git(app_repo, "rev-parse", "HEAD")
            (app_repo / "standards/python/p.md").write_text("# python v2\n", encoding="utf-8")
            git(app_repo, "add", "-A")
            git(app_repo, "commit", "-q", "-m", "v2")
            (mcp_repo / "backend").mkdir()
            (mcp_repo / "backend/template.json").write_text('{"name":"mcp-service-template","version":"0.2.0"}\n', encoding="utf-8")
            git(mcp_repo, "add", "-A")
            git(mcp_repo, "commit", "-q", "-m", "mcp v1")
            mcp_v1 = git(mcp_repo, "rev-parse", "HEAD")

        old = project_plan(self.root, "demo", "java-react", source_mode="local")
        old["sources"]["repos"] = {
            "app": {"mode": "local", "ref": "main", "url": "https://example.invalid/app.git", "commit": app_v1},
        }
        for role in ("frontend", "backend"):
            old["components"][role]["source_commit"] = app_v1
        manifest = assembly.additional_plan(old, "mcp", None)
        configs = {
            "app": {"url": "https://example.invalid/app.git", "ref": "main", "local_path": app_repo},
            "mcp": {"url": "https://example.invalid/mcp.git", "ref": "main", "local_path": mcp_repo},
        }
        from project_init.source import resolve
        resolved = resolve(manifest, ["mcp"], configs, self.work / "stage", "local", old_standards=old["standards"])
        self.assertEqual(manifest["sources"]["repos"]["app"]["commit"], app_v1)
        self.assertEqual(manifest["components"]["mcp"]["source_commit"], mcp_v1)
        self.assertTrue((resolved["app"] / "standards/python/p.md").is_file())


@unittest.skipUnless(all(c["local_path"].is_dir() for c in configuration(None).values()), "需要三个本地模板源")
class IntegrationTests(CommandCase):
    def create(self, base, *caps, flat=False, path=None, commit=False, overrides=()):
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
        self.assertIn("check.ps1", output)
        self.assertIn("$setup-matt-pocock-skills", output)
        for path in (".scratch", "docs/agents", "GLOSSARY.md", "GLOSSARY-MAP.md", "docs/adr", "CONTEXT.md",
                     "services/mcp/docs/agents", "services/mcp/docs/adr", "services/mcp/docs/initialization.md"):
            self.assertFalse((self.root / path).exists(), path)
        for doc in self.root.rglob("AGENTS.md"):
            self.assertNotRegex(read_text(doc), r"## Agent skills|docs/agents/|\.scratch/<", str(doc))
        self.assertNotIn("agents/issue-tracker.md", read_text(self.root / "docs/README.md"))
        self.assertNotIn("\\", read_text(self.root / MANIFEST))
        return output

    def test_services(self):
        for base, caps in [("python-service", []), ("java-service", []),
                           ("java-backend", []), ("python-backend", []),
                           ("none", ["agent"]), ("none", ["mcp"])]:
            for flat in (False, True):
                with self.subTest(base=base, caps=caps, flat=flat):
                    self.root = self.work / f"{base}-{''.join(caps)}-{flat}"
                    self.create(base, *caps, flat=flat)
                    self.assertTrue((self.root / ('.' if flat else 'services/' + (caps or ['backend'])[0]) / 'tests').is_dir())
                    if caps == ["agent"]:
                        service = self.root if flat else self.root / "services/agent"
                        guide = read_text(service / "docs/business-agent.md")
                        self.assertIn("app/business/agent.py", guide)
                        self.assertNotIn("renderers/", guide)
                        app = read_json(service / "application.json")
                        self.assertNotIn("baseline", app)
                        private = service / ".env.local"
                        private.write_text("MODEL_NAME=local\n")
                        self.cli("doctor", self.root)
                        git(self.root, "add", "-f", str(private))
                        self.cli("doctor", self.root, ok=False)
                    if caps == ["mcp"]:
                        service = self.root if flat else self.root / "services/mcp"
                        env = service / ".env.local"
                        self.assertIn("APP_SERVICE_VERSION=0.2.0", read_text(env))
                        env.write_text("APP_SERVICE_VERSION=wrong\n")
                        self.cli("doctor", self.root, ok=False)

    def test_combined_services(self):
        self.create("python-service", "algorithm")
        (self.root / "services/backend/.env.local").unlink()
        (self.root / "services/algorithm/.env.test").unlink()
        report = self.cli("doctor", self.root, ok=False).replace("\\", "/")
        self.assertIn("services/backend/.env.local", report)
        self.assertIn("services/algorithm/.env.test", report)
        self.assertNotIn("项目检查失败", report)
        self.root = self.work / "pair"
        self.create("none", "agent", "mcp")

    def test_add_preserves_custom_indexes_and_refreshes_unedited_rules(self):
        self.create("none", "agent")
        edited = ("README.md", "docs/README.md")
        for path in edited:
            (self.root / path).write_bytes(b"# Team documentation\r\n")
        output = self.cli("add", "mcp", "--target", self.root, "--source-mode", "local")
        for path in edited:
            self.assertIn(f"保留已修改的 {path}", output)
            self.assertEqual((self.root / path).read_bytes(), b"# Team documentation\r\n")
        rules = read_text(self.root / "AGENTS.md")
        self.assertIn("(services/mcp/AGENTS.md)", rules)
        self.assertIn("(standards/README.md)", rules)
        self.assertNotIn("## Agent skills", rules)
        self.cli("doctor", self.root)

    def test_python_host(self):
        self.create("python-react")
        self.assertFalse((self.root / "services/frontend/src/modules/agent").exists())
        self.assertIn("services/backend/src/app/bootstrap/", read_text(self.root / "AGENTS.md"))
        (self.root / "services/backend/application.json").unlink()
        self.assertIn("application.json", self.cli("doctor", self.root, ok=False))
        rules = self.root / "services/frontend/AGENTS.md"
        rules.write_text(read_text(rules) + "\n[broken](../../standards/missing.md)\n", encoding="utf-8")
        self.cli("doctor", self.root, ok=False)

    def test_frontend_routes(self):
        for base, cap in (("java-react", "algorithm"), ("python-react", "mcp")):
            for path in ("/", "/tools/"):
                with self.subTest(base=base, path=path):
                    self.root = self.work / (base + str(len(path)))
                    out = self.create(base, "agent", cap, path=path,
                                      overrides=("--port", "agent=15073", "--port", "frontend=9050"))
                    self.assertIn("install.ps1 -Services frontend", out)
                    self.assertIn("sync-agent-lock.cjs", [p.name for p in (self.root / "scripts").iterdir()])
                    self.assertEqual(read_json(self.root / MANIFEST)["wiring"]["agent_lock"],
                                     {"dependency": "react-markdown", "version": "10.1.0"})
                    self.assertIn("services/frontend/src/modules/agent", read_text(self.root / "project-manifest.json"))
                    self.assertIn("AGENT_PROXY_TARGET=http://127.0.0.1:15073", read_text(self.root / "services/frontend/.env.test"))
                    self.assertTrue((self.root / "services/frontend/src/modules/agent/manifest.ts").is_file())
                    self.assertTrue((self.root / "services/frontend/src/modules/agent/AgentRoute.tsx").is_file())
                    self.assertIn("agent", read_text(self.root / "services/frontend/src/app/modules/registry.ts"))
                    (self.root / "services/frontend/src/modules/agent/AgentRoute.tsx").unlink()
                    self.cli("doctor", self.root, ok=False)

    def test_incremental(self):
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
        for cap in ("agent", "algorithm", "mcp"):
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

    def test_legacy_project_stays_legacy(self):
        plan = project_plan(self.root, "orders", "java-react", version="2.3.4", services_dir="")
        del plan["initializer"]
        assembly.create(self.root, plan, configuration(None), no_commit=True)
        self.cli("doctor", self.root)
        self.cli("add", "agent", "--target", self.root, "--source-mode", "local")
        self.cli("doctor", self.root)
        old = read_json(self.root / MANIFEST)
        self.assertNotIn("initializer", old)
        self.assertEqual(old["project"]["version"], "2.3.4")
        self.assertEqual(old["wiring"], {"agent": True})
        self.assertIn("npm install", read_text(self.root / "docs/STATUS.md"))
        for name in ("check.ps1", "install.sh", "sync-agent-lock.cjs"):
            self.assertFalse((self.root / "scripts" / name).exists())
        self.assertIn("'agent'", read_text(self.root / "scripts/dev.ps1"))

    def test_runtime_doctor_and_conflict(self):
        self.create("none", "agent", overrides=("--version", "2.1.3"))
        plan = read_json(self.root / MANIFEST)
        self.assertEqual(plan["project"]["version"], "2.1.3")
        dev = self.root / "scripts/dev.sh"
        content = read_text(dev)
        dev.write_text(content.replace("15016", "15099"), encoding="utf-8")
        self.assertIn("scripts/dev.sh", self.cli("doctor", self.root, ok=False))
        dev.write_text(content + "# team edit\n", encoding="utf-8")
        self.assertIn("dev.sh", self.cli("add", "mcp", "--target", self.root, "--source-mode", "local", ok=False))
        self.assertFalse((self.root / "services/mcp").exists())
        self.assertEqual(read_json(self.root / MANIFEST), plan)
        (self.root / "scripts/check.ps1").unlink()
        self.assertIn("check.ps1", self.cli("doctor", self.root, ok=False))
        plan["initializer"]["current_version"] = "9.0.0"
        write_json(self.root / MANIFEST, plan)
        self.assertIn("current_version", self.cli("doctor", self.root, ok=False))

    def test_git_sources(self):
        sources = self.work / "sources.json"
        write_json(sources, {key: {"url": config["local_path"].as_uri(), "ref": config["ref"]}
                             for key, config in configuration(None).items()})
        self.create("python-react", "agent", "mcp", overrides=("--sources", sources, "--source-mode", "git"))
        self.assertNotIn("file://", read_text(self.root / MANIFEST))

    def test_interactive_git_confirm(self):
        repo = configuration(None)["agent"]["local_path"]
        config = self.work / "mirror.json"
        write_json(config, {"agent": {"url": repo.as_uri(), "ref": "main"}})
        with patch("builtins.input", side_effect=[str(self.root), "example", "none", "none", "agent", "", "y"]):
            self.cli("new", "--interactive", "--source-mode", "git", "--sources", config, "--no-commit")
        manifest = read_json(self.root / MANIFEST)
        expected = git(repo, "rev-parse", "refs/heads/main")
        self.assertEqual(manifest["sources"]["repos"]["agent"]["commit"], expected)
        self.assertEqual(manifest["components"]["agent"]["source_commit"], expected)
        self.cli("doctor", self.root)

    def test_interactive_local_resolves_once(self):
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
        (source / "backend").mkdir(parents=True)
        repo = configuration(None)["agent"]["local_path"]
        from project_init.common import contract, copy_tree
        spec = contract("agent")
        copy_tree(repo / "backend", source / "backend", spec.get("include"),
                  agent=True, exclude=tuple(spec.get("exclude", ())))
        shutil.copyfile(source / "backend/.env.example", source / "backend/.env.local")
        (source / "backend/app/.env.private").write_text("private")
        config = self.work / "sources.json"
        write_json(config, {"agent": {"local_path": "plain"}, "app": {"local_path": "missing"}})
        self.create("none", "agent", overrides=("--sources", config))
        self.assertFalse((self.root / "services/agent/.env.local").exists())
        self.assertFalse((self.root / "services/agent/app/.env.private").exists())
        self.assertIsNone(read_json(self.root / MANIFEST)["sources"]["repos"]["agent"]["commit"])
