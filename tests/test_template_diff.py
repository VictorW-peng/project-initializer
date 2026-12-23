"""Offline tests for generic three-way template diff and safe framework sync."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from project_init.cli import main
from project_init.common import read_json, read_text, write_json, write_text
from project_init.plan import MANIFEST, project_plan
from project_init.source import git


SKILL_ROOT = Path(__file__).resolve().parents[1] / "skills/biz-init"


def _commit(repo: Path, message: str) -> str:
    with patch.dict(
        os.environ,
        {
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@example.invalid",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@example.invalid",
        },
    ):
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "--verify", "HEAD")


def _write_files(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        write_text(root / rel, content)


class TemplateDiffTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name).resolve()
        self.upstream = self.work / "agent-template"
        self.upstream.mkdir()
        git(self.upstream, "init", "-q", "-b", "main")
        self.v1_files = {
            "backend/app/framework/core.py": "v1 core\n",
            "backend/app/framework/conflict.py": "v1 conflict\n",
            "backend/app/framework/obsolete.py": "v1 obsolete\n",
            "backend/app/framework/mod_del.py": "v1 mod_del\n",
            "backend/app/framework/proj_del.py": "v1 proj_del\n",
            "backend/app/framework/same.py": "same\n",
            "backend/app/business/agent.py": "v1 business\n",
            "backend/tests/business/test_biz.py": "v1 biz test\n",
            "backend/pyproject.toml": "[project]\nname = 'agent'\nversion = '0.1.0'\n",
            "backend/.env.example": "SERVER_PORT=15002\nOPENAI_MODEL=gpt-4o-mini\n",
            "backend/start.sh": "echo start v1\n",
            "backend/template.json": json.dumps({"version": "0.1.0"}, indent=2) + "\n",
            "frontend-module/core/api.ts": "export const v = 1;\n",
            "frontend-module/renderers/index.ts": "export const r = 1;\n",
            "frontend-module/style.css": ".chat { color: black; }\n",
        }
        _write_files(self.upstream, self.v1_files)
        self.base_sha = _commit(self.upstream, "v1")

        # v2 evolves framework, business example, config, entry scripts, migrations, and declares custom upgrade rules.
        (self.upstream / "backend/app/framework/obsolete.py").unlink()
        (self.upstream / "backend/app/framework/mod_del.py").unlink()
        (self.upstream / "backend/start.sh").unlink()
        self.v2_updates = {
            "backend/app/framework/core.py": "v2 core\n",
            "backend/app/framework/conflict.py": "v2 conflict\n",
            "backend/app/framework/new_feature.py": "v2 new\n",
            "backend/app/framework/proj_del.py": "v2 proj_del\n",
            "backend/app/framework/existing_new.py": "v2 existing_new\n",
            "backend/app/framework/db/versions/0004_new_col.py": "revision = '0004'\n",
            "backend/app/business/agent.py": "v2 business\n",
            "backend/custom_protected/keep.py": "v2 custom protected\n",
            "backend/pyproject.toml": "[project]\nname = 'agent'\nversion = '0.2.0'\n",
            "backend/.env.example": "SERVER_PORT=15002\nOPENAI_MODEL=gpt-4o\nNEW_FLAG=true\n",
            "backend/service.sh": "echo service v2\n",
            "backend/template.json": json.dumps({
                "version": "0.2.0",
                "upgrade": {
                    "protected": ["custom_protected/**"],
                },
            }, indent=2) + "\n",
            "frontend-module/core/api.ts": "export const v = 2;\n",
            "frontend-module/renderers/index.ts": "export const r = 2;\n",
            "frontend-module/style.css": ".chat { color: blue; }\n",
        }
        _write_files(self.upstream, self.v2_updates)
        self.target_sha = _commit(self.upstream, "v2")

        self.sources_file = self.work / "sources.json"
        write_json(self.sources_file, {
            "agent": {
                "url": "https://example.invalid/agent-service-template.git",
                "ref": "main",
                "local_path": str(self.upstream),
            },
        })

    def _cli(self, *args, ok=True):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main(list(map(str, args)))
        self.assertEqual(code, 0 if ok else 1, out.getvalue())
        return out.getvalue()

    def _make_project(self, layout="monorepo", base="python-react", port=15099, commit=True, *, services_dir="services"):
        target = self.work / f"proj-{layout}-{base}-{services_dir or 'legacy'}"
        caps = ["agent"]
        plan = project_plan(target, "测试项目", base, caps, project_id="demo", layout=layout,
                            ports={"agent": port}, source_mode="local", services_dir=services_dir)
        repo_commit = self.base_sha if commit else None
        plan["sources"]["repos"] = {
            "agent": {"mode": "local", "ref": "main", "url": "https://example.invalid/agent.git", "commit": repo_commit},
        }
        if base != "none":
            plan["sources"]["repos"]["app"] = {
                "mode": "local", "ref": "main", "url": "https://example.invalid/app.git", "commit": None,
            }
            for role in ("frontend", "backend"):
                if role in plan["components"]:
                    plan["components"][role]["source_commit"] = None
        plan["components"]["agent"]["source_commit"] = repo_commit

        agent_dir = target / plan["components"]["agent"]["dir"]
        front_dir = plan["components"]["agent"].get("frontend_dir")
        for rel, content in self.v1_files.items():
            if rel.startswith("backend/"):
                inner = rel[len("backend/"):]
                write_text(agent_dir / inner, content)
            elif rel.startswith("frontend-module/") and plan["wiring"]["agent"] and front_dir:
                inner = rel[len("frontend-module/"):]
                write_text(target / front_dir / inner, content)
        # Apply the same port rewrite as export_agent to verify denoising.
        write_text(agent_dir / ".env.example", f"SERVER_PORT={port}\nOPENAI_MODEL=gpt-4o-mini\n")
        write_json(agent_dir / "application.json", {"name": "demo-agent", "version": "0.1.0"})
        write_text(agent_dir / "docs/business-agent.md", "# my business agent\n")
        write_text(agent_dir / ".env.local", "OPENAI_API_KEY=secret-value\n")
        write_text(agent_dir / "my_extra_file.py", "# project owned\n")
        write_json(target / MANIFEST, plan)
        return target, agent_dir

    def test_diff_classification_protections_warnings_and_custom_rules(self):
        target, agent_dir = self._make_project(layout="monorepo", base="python-react", port=15099)
        # Simulate local edits on framework and business files.
        write_text(agent_dir / "app/framework/conflict.py", "local conflict\n")
        write_text(agent_dir / "app/framework/mod_del.py", "local mod_del\n")
        (agent_dir / "app/framework/proj_del.py").unlink()
        write_text(agent_dir / "app/framework/existing_new.py", "local existing\n")
        write_text(agent_dir / "app/business/agent.py", "local business\n")
        write_text(agent_dir / "custom_protected/keep.py", "local custom protected\n")

        raw = self._cli("template-diff", "agent", "--target", target, "--ref", "main", "--sources", self.sources_file)
        data = json.loads(raw)
        self.assertNotIn(str(self.work), raw)
        self.assertNotIn("secret-value", raw)
        self.assertEqual(data["source"]["base_commit"], self.base_sha)
        self.assertEqual(data["source"]["target_commit"], self.target_sha)

        # Safe sync list checks.
        self.assertIn("services/agent/app/framework/core.py", data["safe_sync"]["replace"])
        self.assertIn("services/agent/app/framework/new_feature.py", data["safe_sync"]["add"])
        self.assertIn("services/agent/app/framework/obsolete.py", data["safe_sync"]["delete"])
        self.assertIn("services/frontend/src/modules/agent/core/api.ts", data["safe_sync"]["replace"])
        self.assertIn("services/agent/service.sh", data["safe_sync"]["add"])
        self.assertIn("services/agent/start.sh", data["safe_sync"]["delete"])
        # Unrelated project file must never appear.
        all_paths = json.dumps(data)
        self.assertNotIn("my_extra_file.py", all_paths)
        self.assertNotIn(".env.local", all_paths)

        # Conflict reasons.
        conflict_map = {item["path"]: item["reason"] for item in data["conflicts"]}
        self.assertEqual(conflict_map["services/agent/app/framework/conflict.py"], "modified_in_both")
        self.assertEqual(conflict_map["services/agent/app/framework/mod_del.py"], "deleted_in_template_but_modified_in_project")
        self.assertEqual(conflict_map["services/agent/app/framework/proj_del.py"], "deleted_in_project_but_modified_in_template")
        self.assertEqual(conflict_map["services/agent/app/framework/existing_new.py"], "added_in_template_and_exists_in_project")

        # Protected business paths (including upstream template.json rule).
        protected = {item["path"]: item for item in data["protected_business"]}
        self.assertIn("services/agent/app/business/agent.py", protected)
        self.assertIn("services/frontend/src/modules/agent/renderers/index.ts", protected)
        self.assertIn("services/agent/custom_protected/keep.py", protected)

        # Merge files and port denoising on .env.example.
        merge_map = {item["path"]: item for item in data["merge_files"]}
        self.assertIn("services/agent/pyproject.toml", merge_map)
        self.assertIn("services/agent/.env.example", merge_map)
        self.assertFalse(merge_map["services/agent/.env.example"]["project_modified"])
        self.assertIn("services/frontend/src/modules/agent/style.css", merge_map)

        # Non-blocking warnings for entry scripts, migrations, and frontend wiring.
        joined_warnings = "\n".join(data["warnings"])
        self.assertIn("service.sh", joined_warnings)
        self.assertIn("start.sh", joined_warnings)
        self.assertIn("0004_new_col.py", joined_warnings)
        self.assertIn("services/frontend/package.json", joined_warnings)
        self.assertIn("AgentRoute.tsx", joined_warnings)

    def test_sync_dry_run_apply_and_drift_protection(self):
        target, agent_dir = self._make_project(layout="flat", base="none", port=15002)
        manifest_before = (target / MANIFEST).read_bytes()
        biz_before = (agent_dir / "app/business/agent.py").read_bytes()
        env_before = (agent_dir / ".env.example").read_bytes()
        private_before = (agent_dir / ".env.local").read_bytes()

        dry = json.loads(self._cli(
            "template-sync", "agent", "--target", target, "--to", self.target_sha,
            "--sources", self.sources_file, "--dry-run",
        ))
        self.assertTrue(dry["dry_run"])
        self.assertIn("app/framework/core.py", dry["planned"]["replace"])
        self.assertEqual(read_text(agent_dir / "app/framework/core.py"), "v1 core\n")

        # Simulate drift right before apply: core.py edited locally turns into conflict automatically.
        write_text(agent_dir / "app/framework/core.py", "drifted local core\n")
        applied = json.loads(self._cli(
            "template-sync", "agent", "--target", target, "--to", self.target_sha,
            "--sources", self.sources_file,
        ))
        self.assertFalse(applied["dry_run"])
        self.assertEqual(read_text(agent_dir / "app/framework/core.py"), "drifted local core\n")
        self.assertIn("app/framework/core.py", [c["path"] for c in applied["remaining"]["conflicts"]])
        self.assertIn("app/framework/new_feature.py", applied["applied"]["added"])
        self.assertIn("app/framework/obsolete.py", applied["applied"]["deleted"])
        self.assertTrue((agent_dir / "app/framework/new_feature.py").is_file())
        self.assertFalse((agent_dir / "app/framework/obsolete.py").exists())
        self.assertTrue((agent_dir / "my_extra_file.py").is_file())
        self.assertEqual((target / MANIFEST).read_bytes(), manifest_before)
        self.assertEqual((agent_dir / "app/business/agent.py").read_bytes(), biz_before)
        self.assertEqual((agent_dir / ".env.example").read_bytes(), env_before)
        self.assertEqual((agent_dir / ".env.local").read_bytes(), private_before)

    def test_missing_commit_and_from_commit_fallback(self):
        target, _ = self._make_project(layout="flat", base="none", commit=False)
        self._cli("template-diff", "agent", "--target", target, "--sources", self.sources_file, ok=False)
        data = json.loads(self._cli(
            "template-diff", "agent", "--target", target, "--from-commit", self.base_sha,
            "--sources", self.sources_file,
        ))
        self.assertEqual(data["source"]["base_commit"], self.base_sha)

    def test_git_source_mode_with_local_file_mirror_and_no_leak(self):
        target, _ = self._make_project(layout="flat", base="none", port=15002)
        git_sources = self.work / "git-sources.json"
        write_json(git_sources, {
            "agent": {"url": self.upstream.as_uri(), "ref": "main"},
        })
        raw = self._cli(
            "template-diff", "agent", "--target", target, "--ref", "main",
            "--source-mode", "git", "--sources", git_sources,
        )
        data = json.loads(raw)
        self.assertNotIn("file://", raw)
        self.assertNotIn(str(self.work), raw)
        self.assertEqual(data["source"]["mode"], "git")
        self.assertEqual(data["source"]["url"], "")
        self.assertEqual(data["source"]["base_commit"], self.base_sha)
        self.assertEqual(data["source"]["target_commit"], self.target_sha)

    def test_mcp_cross_layout_diff(self):
        mcp_repo = self.work / "mcp-template"
        mcp_repo.mkdir()
        git(mcp_repo, "init", "-q", "-b", "main")
        v1 = {
            "src/app/main.py": "print('v1')\n",
            "src/app/core/server.py": "server = 'v1'\n",
            "src/app/modules/demo/mcp.py": "demo = 'v1'\n",
            "docs/guide.md": "# guide v1\n",
            "docs/adr/0001.md": "# adr\n",
            "start.sh": "echo start\n",
            "template.json": '{"version": "0.1.0"}\n',
            "pyproject.toml": "[project]\nname = 'mcp'\n",
        }
        _write_files(mcp_repo, v1)
        old_sha = _commit(mcp_repo, "mcp v1 root")

        # Move service root into backend/ while keeping docs/ and examples/ at repo root.
        for rel in ("src/app/main.py", "src/app/core/server.py", "src/app/modules/demo/mcp.py",
                    "start.sh", "template.json", "pyproject.toml"):
            (mcp_repo / rel).unlink()
        v2 = {
            "backend/src/app/main.py": "print('v1')\n",
            "backend/src/app/core/server.py": "server = 'v2'\n",
            "backend/src/app/modules/demo/mcp.py": "demo = 'v2'\n",
            "backend/dev.sh": "echo dev\n",
            "backend/Dockerfile": "FROM python:3.13\n",
            "backend/template.json": '{"version": "0.2.0"}\n',
            "backend/pyproject.toml": "[project]\nname = 'mcp'\nversion = '0.2.0'\n",
            "docs/guide.md": "# guide v2\n",
            "docs/docker.md": "# docker\n",
            "docs/adr/0002.md": "# adr 2\n",
        }
        _write_files(mcp_repo, v2)
        new_sha = _commit(mcp_repo, "mcp v2 backend")

        target = self.work / "proj-mcp-cross"
        plan = project_plan(target, "MCP 测试", "none", ["mcp"], project_id="demo", source_mode="local")
        plan["sources"]["repos"] = {
            "mcp": {"mode": "local", "ref": "main", "url": "https://example.invalid/mcp.git", "commit": old_sha},
            "app": {"mode": "local", "ref": "main", "url": "https://example.invalid/app.git", "commit": None},
        }
        plan["components"]["mcp"]["source_commit"] = old_sha
        for rel, content in v1.items():
            if not rel.startswith("docs/adr/"):
                write_text(target / "services/mcp" / rel, content)
        write_text(target / "services/mcp/src/app/modules/demo/mcp.py", "custom biz tool\n")
        write_json(target / MANIFEST, plan)

        sources = self.work / "mcp-sources.json"
        write_json(sources, {"mcp": {"url": "https://example.invalid/mcp.git", "ref": "main", "local_path": str(mcp_repo)}})
        raw = self._cli("template-diff", "mcp", "--target", target, "--ref", "main", "--sources", sources)
        data = json.loads(raw)
        self.assertEqual(data["source"]["base_commit"], old_sha)
        self.assertEqual(data["source"]["target_commit"], new_sha)
        # main.py unchanged across layout move; server.py replaced; docs/adr excluded; modules protected.
        all_text = json.dumps(data)
        self.assertNotIn("main.py", all_text)
        self.assertNotIn("docs/adr", all_text)
        self.assertIn("services/mcp/src/app/core/server.py", data["safe_sync"]["replace"])
        self.assertIn("services/mcp/dev.sh", data["safe_sync"]["add"])
        self.assertIn("services/mcp/start.sh", data["safe_sync"]["delete"])
        self.assertIn("services/mcp/docs/docker.md", data["safe_sync"]["add"])
        self.assertIn("services/mcp/src/app/modules/demo/mcp.py", [p["path"] for p in data["protected_business"]])
        self.assertIn("services/mcp/Dockerfile", [m["path"] for m in data["merge_files"]])
        warnings = "\n".join(data["warnings"])
        self.assertIn("dev.sh", warnings)
        self.assertIn("Dockerfile", warnings)

    def test_framework_overrides_and_impact_signals(self):
        target, agent_dir = self._make_project(layout="monorepo", base="python-react", port=15099)
        write_text(agent_dir / "app/framework/same.py", "local same\n")
        write_text(agent_dir / "app/framework/conflict.py", "local conflict\n")
        write_text(agent_dir / "app/framework/mod_del.py", "local mod_del\n")
        (agent_dir / "app/framework/proj_del.py").unlink()
        write_text(agent_dir / "app/framework/existing_new.py", "local existing\n")
        write_text(agent_dir / "app/business/agent.py", "local business\n")
        write_text(agent_dir / "pyproject.toml", "[project]\nname = 'local-agent'\n")

        raw = self._cli("template-diff", "agent", "--target", target, "--ref", "main", "--sources", self.sources_file)
        data = json.loads(raw)
        self.assertNotIn(str(self.work), raw)
        self.assertNotIn("secret-value", raw)

        override_map = {item["path"]: item for item in data["framework_overrides"]}
        self.assertEqual(data["summary"]["framework_overrides"], 5)
        self.assertEqual(
            set(override_map),
            {
                "services/agent/app/framework/same.py",
                "services/agent/app/framework/conflict.py",
                "services/agent/app/framework/mod_del.py",
                "services/agent/app/framework/proj_del.py",
                "services/agent/app/framework/existing_new.py",
            },
        )
        self.assertEqual(override_map["services/agent/app/framework/same.py"]["reason"], "modified_in_project_only")
        self.assertEqual(override_map["services/agent/app/framework/same.py"]["template_change"], "unchanged")
        self.assertFalse(override_map["services/agent/app/framework/same.py"]["overlaps_template_change"])
        self.assertEqual(override_map["services/agent/app/framework/same.py"]["adopt_action"], "replace")
        self.assertEqual(override_map["services/agent/app/framework/conflict.py"]["adopt_action"], "replace")
        self.assertEqual(override_map["services/agent/app/framework/mod_del.py"]["adopt_action"], "delete")
        self.assertEqual(override_map["services/agent/app/framework/proj_del.py"]["adopt_action"], "add")
        self.assertEqual(override_map["services/agent/app/framework/existing_new.py"]["adopt_action"], "replace")
        self.assertTrue(override_map["services/agent/app/framework/conflict.py"]["overlaps_template_change"])

        signals = data["impact_signals"]
        expected_changed = (
            data["summary"]["safe_add"]
            + data["summary"]["safe_replace"]
            + data["summary"]["safe_delete"]
            + data["summary"]["conflicts"]
        )
        self.assertEqual(signals["framework_changed_files"], expected_changed)
        self.assertIn("app/framework", signals["framework_areas"])
        self.assertIn("frontend:core", signals["framework_areas"])
        self.assertEqual(signals["framework_overrides_count"], 5)
        self.assertIn("services/agent/pyproject.toml", signals["dependencies_changed"])
        self.assertIn("services/agent/.env.example", signals["config_changed"])
        self.assertIn("services/agent/app/framework/db/versions/0004_new_col.py", signals["migrations_added"])
        self.assertIn("services/agent/service.sh", signals["entry_or_deploy_changed"])
        self.assertIn("services/agent/start.sh", signals["entry_or_deploy_changed"])
        self.assertTrue(signals["frontend_changed"])
        self.assertIn("services/agent/app/business/agent.py", signals["business_reference_changed"])
        self.assertIn("services/frontend/src/modules/agent/renderers/index.ts", signals["business_reference_changed"])

        joined_warnings = "\n".join(data["warnings"])
        self.assertIn("1 处上游未改、4 处与上游重叠", joined_warnings)

    def test_diff_same_commit_harvest_check(self):
        target, agent_dir = self._make_project(layout="flat", base="none", port=15002)
        write_text(agent_dir / "app/framework/same.py", "local same\n")
        (agent_dir / "app/framework/obsolete.py").unlink()
        write_text(agent_dir / "app/business/agent.py", "local business\n")
        write_text(agent_dir / "pyproject.toml", "[project]\nname = 'local-agent'\n")

        raw = self._cli(
            "template-diff", "agent", "--target", target, "--ref", self.base_sha, "--sources", self.sources_file,
        )
        data = json.loads(raw)
        self.assertEqual(data["safe_sync"], {"add": [], "replace": [], "delete": []})
        self.assertEqual(data["conflicts"], [])
        override_map = {item["path"]: item for item in data["framework_overrides"]}
        self.assertEqual(set(override_map), {"app/framework/same.py", "app/framework/obsolete.py"})
        self.assertEqual(override_map["app/framework/same.py"]["reason"], "modified_in_project_only")
        self.assertEqual(override_map["app/framework/same.py"]["adopt_action"], "replace")
        self.assertEqual(override_map["app/framework/obsolete.py"]["reason"], "deleted_in_project_only")
        self.assertEqual(override_map["app/framework/obsolete.py"]["adopt_action"], "add")

    def test_sync_adopt_template_resets_framework_and_protects_boundaries(self):
        target, agent_dir = self._make_project(layout="monorepo", base="python-react", port=15099)
        write_text(agent_dir / "app/framework/same.py", "local same\n")
        write_text(agent_dir / "app/framework/conflict.py", "local conflict\n")
        write_text(agent_dir / "app/framework/mod_del.py", "local mod_del\n")
        (agent_dir / "app/framework/proj_del.py").unlink()
        write_text(agent_dir / "app/framework/existing_new.py", "local existing\n")
        write_text(agent_dir / "app/business/agent.py", "local business\n")
        write_text(agent_dir / "pyproject.toml", "[project]\nname = 'local-agent'\n")

        protected_bytes = {
            "manifest": (target / MANIFEST).read_bytes(),
            "business": (agent_dir / "app/business/agent.py").read_bytes(),
            "pyproject": (agent_dir / "pyproject.toml").read_bytes(),
            "env_example": (agent_dir / ".env.example").read_bytes(),
            "env_local": (agent_dir / ".env.local").read_bytes(),
            "extra": (agent_dir / "my_extra_file.py").read_bytes(),
        }
        expected_overrides = [
            "services/agent/app/framework/conflict.py",
            "services/agent/app/framework/existing_new.py",
            "services/agent/app/framework/mod_del.py",
            "services/agent/app/framework/proj_del.py",
            "services/agent/app/framework/same.py",
        ]

        dry = json.loads(self._cli(
            "template-sync", "agent", "--target", target, "--to", self.target_sha,
            "--sources", self.sources_file, "--adopt-template", "--dry-run",
        ))
        self.assertTrue(dry["dry_run"])
        self.assertTrue(dry["adopt_template"])
        self.assertEqual(dry["adopted_overrides"], expected_overrides)
        self.assertEqual(dry["remaining"]["conflicts"], [])
        self.assertEqual(dry["remaining"]["framework_overrides"], [])
        self.assertEqual(read_text(agent_dir / "app/framework/same.py"), "local same\n")

        applied = json.loads(self._cli(
            "template-sync", "agent", "--target", target, "--to", self.target_sha,
            "--sources", self.sources_file, "--adopt-template",
        ))
        self.assertFalse(applied["dry_run"])
        self.assertTrue(applied["adopt_template"])
        self.assertEqual(applied["adopted_overrides"], expected_overrides)
        self.assertEqual(applied["remaining"]["conflicts"], [])
        self.assertEqual(applied["remaining"]["framework_overrides"], [])

        # All 5 framework overrides aligned to target v2.
        self.assertEqual(read_text(agent_dir / "app/framework/same.py"), "same\n")
        self.assertEqual(read_text(agent_dir / "app/framework/conflict.py"), "v2 conflict\n")
        self.assertFalse((agent_dir / "app/framework/mod_del.py").exists())
        self.assertEqual(read_text(agent_dir / "app/framework/proj_del.py"), "v2 proj_del\n")
        self.assertEqual(read_text(agent_dir / "app/framework/existing_new.py"), "v2 existing_new\n")
        self.assertEqual(read_text(agent_dir / "app/framework/core.py"), "v2 core\n")
        self.assertEqual(read_text(agent_dir / "app/framework/new_feature.py"), "v2 new\n")
        self.assertFalse((agent_dir / "app/framework/obsolete.py").exists())
        self.assertTrue((agent_dir / "service.sh").is_file())
        self.assertFalse((agent_dir / "start.sh").exists())

        # Boundaries remain untouched byte-for-byte.
        self.assertEqual((target / MANIFEST).read_bytes(), protected_bytes["manifest"])
        self.assertEqual((agent_dir / "app/business/agent.py").read_bytes(), protected_bytes["business"])
        self.assertEqual((agent_dir / "pyproject.toml").read_bytes(), protected_bytes["pyproject"])
        self.assertEqual((agent_dir / ".env.example").read_bytes(), protected_bytes["env_example"])
        self.assertEqual((agent_dir / ".env.local").read_bytes(), protected_bytes["env_local"])
        self.assertEqual((agent_dir / "my_extra_file.py").read_bytes(), protected_bytes["extra"])

        # Subsequent diff with aligned base sees zero remaining framework diffs.
        after = json.loads(self._cli(
            "template-diff", "agent", "--target", target,
            "--from-commit", self.target_sha, "--ref", self.target_sha, "--sources", self.sources_file,
        ))
        self.assertEqual(after["safe_sync"], {"add": [], "replace": [], "delete": []})
        self.assertEqual(after["conflicts"], [])
        self.assertEqual(after["framework_overrides"], [])

    def test_legacy_top_level_monorepo_diff_and_adopt_sync(self):
        target, agent_dir = self._make_project(
            layout="monorepo", base="python-react", port=15099, services_dir="",
        )
        write_text(agent_dir / "app/framework/same.py", "local same\n")
        diff_data = json.loads(self._cli(
            "template-diff", "agent", "--target", target, "--ref", "main", "--sources", self.sources_file,
        ))
        self.assertIn("agent/app/framework/core.py", diff_data["safe_sync"]["replace"])
        self.assertIn("frontend/src/modules/agent/core/api.ts", diff_data["safe_sync"]["replace"])
        self.assertIn("agent/app/framework/same.py", [item["path"] for item in diff_data["framework_overrides"]])
        applied = json.loads(self._cli(
            "template-sync", "agent", "--target", target, "--to", self.target_sha,
            "--sources", self.sources_file, "--adopt-template",
        ))
        self.assertIn("agent/app/framework/same.py", applied["adopted_overrides"])
        self.assertEqual(read_text(agent_dir / "app/framework/same.py"), "same\n")
        self.assertEqual(read_text(target / "frontend/src/modules/agent/core/api.ts"), "export const v = 2;\n")

    def test_sync_adopt_template_rollback_on_failure(self):
        target, agent_dir = self._make_project(layout="flat", base="none", port=15002)
        write_text(agent_dir / "app/framework/same.py", "local same\n")
        write_text(agent_dir / "app/framework/conflict.py", "local conflict\n")
        same_before = (agent_dir / "app/framework/same.py").read_bytes()
        conflict_before = (agent_dir / "app/framework/conflict.py").read_bytes()
        obsolete_before = (agent_dir / "app/framework/obsolete.py").read_bytes()

        real_unlink = Path.unlink

        def flaky_unlink(path_self, missing_ok=False):
            if path_self == agent_dir / "app/framework/obsolete.py":
                raise OSError("simulated failure")
            return real_unlink(path_self, missing_ok=missing_ok)

        with patch.object(Path, "unlink", autospec=True, side_effect=flaky_unlink):
            self._cli(
                "template-sync", "agent", "--target", target, "--to", self.target_sha,
                "--sources", self.sources_file, "--adopt-template", ok=False,
            )

        self.assertEqual((agent_dir / "app/framework/same.py").read_bytes(), same_before)
        self.assertEqual((agent_dir / "app/framework/conflict.py").read_bytes(), conflict_before)
        self.assertEqual((agent_dir / "app/framework/obsolete.py").read_bytes(), obsolete_before)
        self.assertFalse((agent_dir / "app/framework/new_feature.py").exists())
        self.assertFalse((agent_dir / "app/framework/db").exists())

    def test_standalone_cli_entrypoint_from_other_cwd(self):
        cli_path = SKILL_ROOT / "scripts/cli.py"
        env = dict(os.environ, PYTHONPATH="")
        for sub in ([], ["doctor"], ["template-diff"], ["template-sync"]):
            proc = subprocess.run(
                [sys.executable, "-B", str(cli_path), *sub, "--help"],
                cwd=self.work, env=env, capture_output=True, encoding="utf-8", timeout=20,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
