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
            "source_mode": "local",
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
        write_json(sources, {"source_mode": "local", "mcp": {"url": "https://example.invalid/mcp.git", "ref": "main", "local_path": str(mcp_repo)}})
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
        self.assertIn("services/mcp/src/app/modules/demo/mcp.py", [p["path"] for p in data["protected_business"]])
        merge_paths = [m["path"] for m in data["merge_files"]]
        self.assertIn("services/mcp/Dockerfile", merge_paths)
        self.assertIn("services/mcp/docs/docker.md", merge_paths)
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

    def test_mcp_protects_deleted_demo_rewritten_docs_and_uv_toml(self):
        mcp_repo = self.work / "mcp-modern"
        mcp_repo.mkdir()
        git(mcp_repo, "init", "-q", "-b", "main")
        v1 = {
            "backend/src/app/core/server.py": "server = 'v1'\n",
            "backend/src/app/modules/demo/mcp.py": "demo = 'v1'\n",
            "backend/tests/test_demo.py": "def test_demo(): pass\n",
            "backend/tests/test_contract_snapshot.py": "def test_snap(): pass\n",
            "backend/tests/contracts/demo-tools.json": '{"definition_version": "0.2.0"}\n',
            "backend/scripts/linux/service.sh": "echo v1\n",
            "backend/uv.toml": 'index-url = "https://pypi.org/simple"\n',
            "backend/.gitignore": ".venv/\n",
            "backend/template.json": '{"name": "mcp-service-template", "version": "0.2.0"}\n',
            "docs/guide.md": "# Python MCP Template\n127.0.0.1:18082\n",
            "README.md": "# MCP Service Template\n",
        }
        _write_files(mcp_repo, v1)
        old_sha = _commit(mcp_repo, "mcp v1")

        v2 = {
            "backend/src/app/core/server.py": "server = 'v2'\n",
            "backend/tests/test_demo.py": "def test_demo(): assert True\n",
            "backend/tests/test_contract_snapshot.py": "def test_snap(): assert True\n",
            "backend/tests/contracts/demo-tools.json": '{"definition_version": "0.2.1"}\n',
            "backend/scripts/linux/service.sh": "echo v2\n",
            "backend/uv.toml": 'index-url = "https://pypi.org/simple"\n# comment\n',
            "backend/.gitignore": ".venv/\n.idea/\n",
            "backend/template.json": '{"name": "mcp-service-template", "version": "0.3.0"}\n',
            "docs/guide.md": "# Python MCP Template\n127.0.0.1:18082\nupdated\n",
            "README.md": "# MCP Service Template\nupdated\n",
        }
        _write_files(mcp_repo, v2)
        new_sha = _commit(mcp_repo, "mcp v2")

        target = self.work / "proj-mcp-modern"
        plan = project_plan(target, "MCP 业务", "none", ["mcp"], project_id="orders", source_mode="local")
        plan["sources"]["repos"] = {
            "mcp": {"mode": "local", "ref": "main", "url": "https://example.invalid/mcp.git", "commit": old_sha},
            "app": {"mode": "local", "ref": "main", "url": "https://example.invalid/app.git", "commit": None},
        }
        plan["components"]["mcp"]["source_commit"] = old_sha
        mcp_dir = target / "services/mcp"
        # Business team deleted demo module & demo tests, customized uv.toml, .gitignore, docs/guide.md, README.md.
        write_text(mcp_dir / "src/app/core/server.py", "server = 'v1'\n")
        write_text(mcp_dir / "src/app/modules/orders/mcp.py", "orders_tool = True\n")
        write_text(mcp_dir / "scripts/linux/service.sh", "echo v1\n")
        write_text(mcp_dir / "uv.toml", 'index-url = "https://pypi.internal.example/simple"\n')
        write_text(mcp_dir / ".gitignore", ".venv/\n.custom/\n")
        write_text(mcp_dir / "template.json", '{"name": "mcp-service-template", "version": "0.2.0"}\n')
        write_text(mcp_dir / "docs/guide.md", "# MCP 运行与配置\n127.0.0.1:18088\n")
        write_text(mcp_dir / "README.md", "# MCP 工具服务\n")
        write_json(target / MANIFEST, plan)

        sources = self.work / "mcp-modern-sources.json"
        write_json(sources, {"source_mode": "local", "mcp": {"url": "https://example.invalid/mcp.git", "ref": "main", "local_path": str(mcp_repo)}})
        diff_data = json.loads(self._cli("template-diff", "mcp", "--target", target, "--ref", "main", "--sources", sources))
        self.assertEqual(diff_data["framework_overrides"], [])
        merge_paths = {item["path"] for item in diff_data["merge_files"]}
        for rel in ("services/mcp/uv.toml", "services/mcp/.gitignore", "services/mcp/template.json",
                    "services/mcp/docs/guide.md", "services/mcp/README.md"):
            self.assertIn(rel, merge_paths)
        protected_paths = {item["path"] for item in diff_data["protected_business"]}
        for rel in ("services/mcp/tests/test_demo.py", "services/mcp/tests/test_contract_snapshot.py",
                    "services/mcp/tests/contracts/demo-tools.json"):
            self.assertIn(rel, protected_paths)
        self.assertTrue(any("template-finalize" in w for w in diff_data["warnings"]))

        applied = json.loads(self._cli(
            "template-sync", "mcp", "--target", target, "--to", new_sha,
            "--sources", sources, "--adopt-template",
        ))
        self.assertIn("services/mcp/src/app/core/server.py", applied["applied"]["replaced"])
        self.assertIn("services/mcp/scripts/linux/service.sh", applied["applied"]["replaced"])
        # Deleted demo tests must NOT be resurrected; business merge files stay intact.
        for rel in ("tests/test_demo.py", "tests/test_contract_snapshot.py", "tests/contracts/demo-tools.json"):
            self.assertFalse((mcp_dir / rel).exists(), rel)
        self.assertIn("pypi.internal.example", read_text(mcp_dir / "uv.toml"))
        self.assertIn(".custom/", read_text(mcp_dir / ".gitignore"))
        self.assertIn("127.0.0.1:18088", read_text(mcp_dir / "docs/guide.md"))
        self.assertEqual(read_json(mcp_dir / "template.json")["version"], "0.2.0")

    def test_flat_layout_protects_merged_root_files_on_adopt(self):
        repo = self.work / "agent-flat-root"
        repo.mkdir()
        git(repo, "init", "-q", "-b", "main")
        _write_files(repo, {
            "backend/app/framework/core.py": "v1\n",
            "backend/.gitignore": ".venv/\n",
            "backend/.gitattributes": "* text=auto\n",
            "backend/README.md": "# Upstream Agent\n",
            "backend/docs/README.md": "# Upstream Docs\n",
            "backend/docs/STATUS.md": "# Upstream Status\n",
            "backend/template.json": '{"version": "0.1.0"}\n',
        })
        old_sha = _commit(repo, "v1")
        _write_files(repo, {
            "backend/app/framework/core.py": "v2\n",
            "backend/.gitignore": ".venv/\n.ruff_cache/\n",
            "backend/README.md": "# Upstream Agent v2\n",
        })
        new_sha = _commit(repo, "v2")

        target = self.work / "proj-flat-protect"
        plan = project_plan(target, "Flat Agent", "none", ["agent"], project_id="flat-agent",
                            layout="flat", source_mode="local")
        plan["sources"]["repos"] = {
            "agent": {"mode": "local", "ref": "main", "url": "https://example.invalid/agent.git", "commit": old_sha},
        }
        plan["components"]["agent"]["source_commit"] = old_sha
        write_text(target / "app/framework/core.py", "v1\n")
        write_text(target / ".gitignore", "# Merged project root gitignore\n.venv/\n")
        write_text(target / ".gitattributes", "# Merged gitattributes\n")
        write_text(target / "README.md", "# Merged Project README\n")
        write_text(target / "docs/README.md", "# Merged Docs Index\n")
        write_text(target / "docs/STATUS.md", "# Merged Status\n")
        write_text(target / "template.json", '{"version": "0.1.0"}\n')
        write_json(target / MANIFEST, plan)

        sources = self.work / "flat-sources.json"
        write_json(sources, {"source_mode": "local", "agent": {"url": "https://example.invalid/agent.git", "ref": "main", "local_path": str(repo)}})
        applied = json.loads(self._cli(
            "template-sync", "agent", "--target", target, "--to", new_sha,
            "--sources", sources, "--adopt-template",
        ))
        self.assertEqual(read_text(target / "app/framework/core.py"), "v2\n")
        self.assertEqual(read_text(target / ".gitignore"), "# Merged project root gitignore\n.venv/\n")
        self.assertEqual(read_text(target / ".gitattributes"), "# Merged gitattributes\n")
        self.assertEqual(read_text(target / "README.md"), "# Merged Project README\n")
        self.assertEqual(read_text(target / "docs/README.md"), "# Merged Docs Index\n")
        self.assertEqual(read_text(target / "docs/STATUS.md"), "# Merged Status\n")
        merge_paths = {item["path"] for item in applied["remaining"]["merge_files"]}
        self.assertIn(".gitignore", merge_paths)
        self.assertIn("README.md", merge_paths)

    def test_legacy_coupled_templates_rejected_and_modern_app_templates_supported(self):
        app_repo = self.work / "app-modern"
        app_repo.mkdir()
        git(app_repo, "init", "-q", "-b", "master")
        _write_files(app_repo, {
            "react-frontend-template/src/base/auth/auth-api.ts": "export const v = 1;\n",
            "react-frontend-template/src/modules/home/HomePage.tsx": "export const home = 1;\n",
            "react-frontend-template/.env.local": "FRONTEND_PORT=15010\nPUBLIC_PATH=/\n",
            "react-frontend-template/template.json": '{"repository":"app-project-templates","directory":"react-frontend-template","version":"0.1.0"}\n',
            "java-backend-template/app-core/Core.java": "class Core { int v = 1; }\n",
            "java-backend-template/app-business/Biz.java": "class Biz { int v = 1; }\n",
            "java-backend-template/.env.local": "SERVER_PORT=15011\n",
            "java-backend-template/template.json": '{"repository":"app-project-templates","directory":"java-backend-template","version":"0.1.0"}\n',
        })
        v1_sha = _commit(app_repo, "v1")
        _write_files(app_repo, {
            "react-frontend-template/src/base/auth/auth-api.ts": "export const v = 2;\n",
            "react-frontend-template/src/modules/home/HomePage.tsx": "export const home = 2;\n",
            "react-frontend-template/template.json": '{"repository":"app-project-templates","directory":"react-frontend-template","version":"0.2.0"}\n',
            "java-backend-template/app-core/Core.java": "class Core { int v = 2; }\n",
            "java-backend-template/app-business/Biz.java": "class Biz { int v = 2; }\n",
        })
        v2_sha = _commit(app_repo, "v2")
        sources = self.work / "app-sources.json"
        write_json(sources, {"source_mode": "local", "app": {"url": "https://example.invalid/app.git", "ref": "master", "local_path": str(app_repo)}})

        # Legacy coupled java-react manifest is still rejected safely.
        legacy_target = self.work / "proj-legacy-coupled"
        legacy_plan = project_plan(legacy_target, "App", None, project_id="demo", legacy_base="java-react", source_mode="local")
        legacy_plan["sources"]["repos"] = {
            "app": {"mode": "local", "ref": "main", "url": "https://example.invalid/app.git", "commit": v1_sha},
        }
        for role in legacy_plan["components"]:
            legacy_plan["components"][role]["source_commit"] = v1_sha
        write_json(legacy_target / MANIFEST, legacy_plan)
        out = self._cli("template-diff", "backend", "--target", legacy_target, "--ref", "master",
                        "--sources", sources, ok=False)
        self.assertIn("暂不支持", out)

        # Modern react-frontend + java-backend can diff, sync, and independently finalize frontend.
        target = self.work / "proj-modern-app"
        plan = project_plan(
            target, "Orders", frontend="react-frontend", backend="java-backend",
            project_id="orders", ports={"frontend": 15210, "backend": 15211}, source_mode="local",
        )
        plan["sources"]["repos"] = {
            "app": {"mode": "local", "ref": "master", "url": "https://example.invalid/app.git", "commit": v1_sha},
        }
        for role in ("frontend", "backend"):
            plan["components"][role]["source_commit"] = v1_sha
        fe_dir = target / "services/frontend"
        be_dir = target / "services/backend"
        write_text(fe_dir / "src/base/auth/auth-api.ts", "export const v = 1;\n")
        write_text(fe_dir / "src/modules/home/HomePage.tsx", "export const home = 'custom';\n")
        write_text(fe_dir / ".env.local", "FRONTEND_PORT=15210\nPUBLIC_PATH=/\n")
        write_text(fe_dir / "template.json", '{"repository":"app-project-templates","directory":"react-frontend-template","version":"0.1.0"}\n')
        write_text(be_dir / "app-core/Core.java", "class Core { int v = 1; }\n")
        write_text(be_dir / "app-business/Biz.java", "class Biz { int v = 999; }\n")
        write_text(be_dir / ".env.local", "SERVER_PORT=15211\n")
        write_text(be_dir / "template.json", '{"repository":"app-project-templates","directory":"java-backend-template","version":"0.1.0"}\n')
        write_json(target / MANIFEST, plan)

        fe_diff = json.loads(self._cli("template-diff", "frontend", "--target", target, "--ref", "master", "--sources", sources))
        self.assertIn("services/frontend/src/base/auth/auth-api.ts", fe_diff["safe_sync"]["replace"])
        self.assertIn("services/frontend/src/modules/home/HomePage.tsx", [p["path"] for p in fe_diff["protected_business"]])
        self.assertEqual(fe_diff["framework_overrides"], [])
        fe_sync = json.loads(self._cli(
            "template-sync", "frontend", "--target", target, "--to", v2_sha,
            "--sources", sources, "--adopt-template",
        ))
        self.assertIn("services/frontend/src/base/auth/auth-api.ts", fe_sync["applied"]["replaced"])
        self.assertEqual(read_text(fe_dir / "src/modules/home/HomePage.tsx"), "export const home = 'custom';\n")

        be_sync = json.loads(self._cli(
            "template-sync", "backend", "--target", target, "--to", v2_sha,
            "--sources", sources, "--adopt-template",
        ))
        self.assertIn("services/backend/app-core/Core.java", be_sync["applied"]["replaced"])
        self.assertEqual(read_text(be_dir / "app-business/Biz.java"), "class Biz { int v = 999; }\n")

    def test_template_finalize_mcp_and_rollback(self):
        from project_init import root_assets

        old_sha = "1" * 40
        new_sha = "2" * 40
        target = self.work / "proj-finalize-mcp"
        plan = project_plan(target, "MCP Finalize", "none", ["mcp"], project_id="orders",
                            layout="monorepo", source_mode="local")
        plan["sources"]["repos"] = {
            "mcp": {"mode": "local", "ref": "main", "url": "https://example.invalid/mcp.git", "commit": old_sha},
            "app": {"mode": "local", "ref": "main", "url": "https://example.invalid/app.git", "commit": None},
        }
        plan["components"]["mcp"]["source_commit"] = old_sha
        plan["components"]["mcp"]["definition_version"] = "0.2.0"
        root_assets.render(target, plan)
        write_text(target / "standards/README.md", "# Standards\n")
        (target / "standards/python").mkdir(parents=True)
        (target / "standards/templates").mkdir(parents=True)
        write_text(target / "standards/templates/service-feature-design.md", "# Design\n")
        mcp_dir = target / "services/mcp"
        for rel, body in {
            "AGENTS.md": "# MCP\n",
            "service.sh": "#!/bin/sh\n",
            "service.ps1": "# ps\n",
            "scripts/template.py": "# tpl\n",
            "pyproject.toml": "[project]\nname='mcp'\n",
            "uv.lock": "version = 1\n",
            "src/app/main.py": "app = None\n",
            "docs/README.md": "# MCP Docs\n",
            "Dockerfile": "FROM python:3.13\n",
            "tests/test_orders.py": "def test_ok(): pass\n",
            ".env.local": "APP_SERVICE_VERSION=1.1.0\nSERVER_PORT=15017\n",
            ".env.test": "APP_SERVICE_VERSION=1.1.0\nSERVER_PORT=15017\n",
            ".env.production": "APP_SERVICE_VERSION=1.1.0\nSERVER_PORT=15017\n",
        }.items():
            write_text(mcp_dir / rel, body)
        write_json(mcp_dir / "template.json", {"name": "mcp-service-template", "version": "0.3.0"})
        write_json(mcp_dir / "application.json", {
            "name": "orders-mcp", "version": "0.1.0",
            "template": {
                "name": "mcp-service-template", "version": "0.2.0",
                "repository": "https://example.invalid/mcp", "commit": old_sha,
            },
        })
        write_json(target / MANIFEST, plan)

        dry = json.loads(self._cli(
            "template-finalize", "mcp", "--target", target, "--commit", new_sha, "--dry-run",
        ))
        self.assertTrue(dry["dry_run"])
        self.assertEqual(read_json(target / MANIFEST)["components"]["mcp"]["source_commit"], old_sha)

        applied = json.loads(self._cli(
            "template-finalize", "mcp", "--target", target, "--commit", new_sha, "--ref", "release",
        ))
        self.assertFalse(applied["dry_run"])
        self.assertTrue(applied["doctor"]["ok"])
        updated_manifest = read_json(target / MANIFEST)
        self.assertEqual(updated_manifest["sources"]["repos"]["mcp"]["commit"], new_sha)
        self.assertEqual(updated_manifest["sources"]["repos"]["mcp"]["ref"], "release")
        self.assertEqual(updated_manifest["components"]["mcp"]["source_commit"], new_sha)
        self.assertNotIn("definition_version", updated_manifest["components"]["mcp"])
        updated_app = read_json(mcp_dir / "application.json")
        self.assertEqual(updated_app["template"]["version"], "0.3.0")
        self.assertEqual(updated_app["template"]["commit"], new_sha)
        self.assertEqual(updated_app["template"]["repository"], "https://example.invalid/mcp")

        # Simulate doctor failure after finalize -> changes roll back atomically.
        (mcp_dir / "src/app/main.py").unlink()
        out = self._cli("template-finalize", "mcp", "--target", target, "--commit", "3" * 40, ok=False)
        self.assertIn("已回滚", out)
        self.assertEqual(read_json(target / MANIFEST)["components"]["mcp"]["source_commit"], new_sha)
        self.assertEqual(read_json(mcp_dir / "application.json")["template"]["commit"], new_sha)

    def test_standalone_cli_entrypoint_from_other_cwd(self):
        cli_path = SKILL_ROOT / "scripts/cli.py"
        env = dict(os.environ, PYTHONPATH="")
        for sub in ([], ["doctor"], ["template-diff"], ["template-sync"], ["template-finalize"]):
            proc = subprocess.run(
                [sys.executable, "-B", str(cli_path), *sub, "--help"],
                cwd=self.work, env=env, capture_output=True, encoding="utf-8", timeout=20,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
