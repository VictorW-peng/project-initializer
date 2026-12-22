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

    def _make_project(self, layout="monorepo", base="python-react", port=15099, commit=True):
        target = self.work / f"proj-{layout}-{base}"
        caps = ["agent"]
        plan = project_plan(target, "测试项目", base, caps, project_id="demo", layout=layout,
                            ports={"agent": port}, source_mode="local")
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

        agent_dir = target if layout == "flat" else target / "agent"
        for rel, content in self.v1_files.items():
            if rel.startswith("backend/"):
                inner = rel[len("backend/"):]
                write_text(agent_dir / inner, content)
            elif rel.startswith("frontend-module/") and plan["wiring"]["agent"]:
                inner = rel[len("frontend-module/"):]
                write_text(target / "frontend/src/modules/agent" / inner, content)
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
        self.assertIn("agent/app/framework/core.py", data["safe_sync"]["replace"])
        self.assertIn("agent/app/framework/new_feature.py", data["safe_sync"]["add"])
        self.assertIn("agent/app/framework/obsolete.py", data["safe_sync"]["delete"])
        self.assertIn("frontend/src/modules/agent/core/api.ts", data["safe_sync"]["replace"])
        self.assertIn("agent/service.sh", data["safe_sync"]["add"])
        self.assertIn("agent/start.sh", data["safe_sync"]["delete"])
        # Unrelated project file must never appear.
        all_paths = json.dumps(data)
        self.assertNotIn("my_extra_file.py", all_paths)
        self.assertNotIn(".env.local", all_paths)

        # Conflict reasons.
        conflict_map = {item["path"]: item["reason"] for item in data["conflicts"]}
        self.assertEqual(conflict_map["agent/app/framework/conflict.py"], "modified_in_both")
        self.assertEqual(conflict_map["agent/app/framework/mod_del.py"], "deleted_in_template_but_modified_in_project")
        self.assertEqual(conflict_map["agent/app/framework/proj_del.py"], "deleted_in_project_but_modified_in_template")
        self.assertEqual(conflict_map["agent/app/framework/existing_new.py"], "added_in_template_and_exists_in_project")

        # Protected business paths (including upstream template.json rule).
        protected = {item["path"]: item for item in data["protected_business"]}
        self.assertIn("agent/app/business/agent.py", protected)
        self.assertIn("frontend/src/modules/agent/renderers/index.ts", protected)
        self.assertIn("agent/custom_protected/keep.py", protected)

        # Merge files and port denoising on .env.example.
        merge_map = {item["path"]: item for item in data["merge_files"]}
        self.assertIn("agent/pyproject.toml", merge_map)
        self.assertIn("agent/.env.example", merge_map)
        self.assertFalse(merge_map["agent/.env.example"]["project_modified"])
        self.assertIn("frontend/src/modules/agent/style.css", merge_map)

        # Non-blocking warnings for entry scripts, migrations, and frontend wiring.
        joined_warnings = "\n".join(data["warnings"])
        self.assertIn("service.sh", joined_warnings)
        self.assertIn("start.sh", joined_warnings)
        self.assertIn("0004_new_col.py", joined_warnings)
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
