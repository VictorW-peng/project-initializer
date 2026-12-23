"""Root assets can be verified without application runtimes or upstream checkouts."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from project_init.common import read_text, write_text
from project_init.plan import project_plan, replan, validate_manifest
from project_init.root_assets import render


class RootAssetsTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_merged_service(self):
        (self.root / "docs").mkdir()
        documents = ("AGENTS.md", "README.md", "docs/README.md", "docs/STATUS.md")
        for name in documents:
            (self.root / name).write_bytes(b"native content\r\n")
        write_text(self.root / "start.sh", "native script")
        write_text(self.root / ".gitignore", "native-cache/\n")
        render(self.root, project_plan(self.root, "sample", "python-service", layout="flat"))
        for name in documents:
            self.assertTrue((self.root / name).read_bytes().endswith(b"native content\r\n"))
        self.assertEqual(read_text(self.root / "start.sh"), "native script")
        self.assertIn("native-cache/", read_text(self.root / ".gitignore"))
        self.assertFalse((self.root / "deploy/nginx").exists())
        local = read_text(self.root / "deploy/compose.dev.yaml")
        self.assertIn("../.env.local", local)
        self.assertNotIn("build:", local)
        self.assertIn('${BACKEND_IMAGE}', local)
        self.assertNotIn("](./AGENTS.md)", read_text(self.root / "AGENTS.md"))
        self.assertIn("(development.md)", read_text(self.root / "docs/README.md"))

    def test_documentation_has_no_skills_side_effects(self):
        plan = project_plan(self.root, "Assistant", "none", ["agent"])
        render(self.root, plan)
        rules = read_text(self.root / "AGENTS.md")
        index = read_text(self.root / "docs/README.md")
        self.assertIn("(services/agent/AGENTS.md)", rules)
        self.assertIn("(../services/agent/docs/business-agent.md)", index)
        self.assertNotRegex(rules + index, r"standards/|## Agent skills|\.scratch|agents/|backend/|frontend/|mcp/")
        self.assertIn("$setup-matt-pocock-skills", read_text(self.root / "README.md"))
        for path in (".scratch", "docs/agents", "GLOSSARY.md", "GLOSSARY-MAP.md", "docs/adr"):
            self.assertFalse((self.root / path).exists(), path)

    def test_full_stack(self):
        plan = project_plan(self.root, "sample", "python-react", ["agent", "algorithm", "mcp"],
                            public_path="/tools", ports={"agent": 16000, "backend": 8100})
        render(self.root, plan)
        rules = read_text(self.root / "AGENTS.md")
        self.assertIn("services/backend/src/app/bootstrap/", rules)
        self.assertIn("http://localhost:8001/tools/chat/", read_text(self.root / "README.md"))
        for role in plan["components"]:
            self.assertIn(f"(services/{role}/AGENTS.md)", rules)
        index = read_text(self.root / "docs/README.md")
        self.assertNotIn("feature-selection.md", index)
        for role in ("backend", "frontend", "algorithm", "mcp"):
            self.assertIn(f"(../services/{role}/docs/README.md)", index)
        nginx = read_text(self.root / "deploy/nginx/default.conf")
        self.assertLess(nginx.index("/tools/api/agent/"), nginx.index("/tools/api/ {"))
        self.assertIn("proxy_pass http://agent:8000/api/;", nginx)
        agent_routes, backend_routes = nginx.split("location = /tools/api/health", 1)
        for directive in ("proxy_http_version 1.1;", 'proxy_set_header Connection "";'):
            self.assertEqual(agent_routes.count(directive), 2)
            self.assertNotIn(directive, backend_routes)
        self.assertIn("proxy_pass http://backend:8100/health;", nginx)
        self.assertIn("/tools/index.html", nginx)
        for filename in ("compose.yaml", "compose.dev.yaml"):
            compose = read_text(self.root / "deploy" / filename)
            self.assertEqual(compose.count("build:"), 1)
            self.assertIn("context: ../services/agent", compose)
            self.assertIn("16000:8000", compose)
            self.assertIn(".agent-workspace:/service/workspace", compose)
            self.assertIn('SERVER__PORT: "8100"', compose)
            for image in ("BACKEND", "FRONTEND", "ALGORITHM", "MCP"):
                self.assertIn(f"${{{image}_IMAGE}}", compose)
        status = read_text(self.root / "docs/STATUS.md")
        for task in ("install.ps1 -Services frontend", "AccessPolicy", "MCP_DELEGATION_ISSUER", "check-bundle-budget.mjs"):
            self.assertIn(task, status)
        for script in ("dev.sh", "dev.ps1"):
            text = read_text(self.root / "scripts" / script)
            positions = [text.index(f"'{role}'") for role in ("mcp", "agent", "frontend")]
            self.assertEqual(positions, sorted(positions))

    def test_legacy_top_level_monorepo_compatibility(self):
        plan = project_plan(self.root, "legacy", "python-react", ["agent"], services_dir="")
        plan["sources"]["repos"] = {
            "app": {"mode": "local", "ref": "main", "url": "https://example.invalid/app.git", "commit": None},
            "agent": {"mode": "local", "ref": "main", "url": "https://example.invalid/agent.git", "commit": None},
        }
        validate_manifest(plan)
        expanded = replan(plan, extra="mcp")
        self.assertEqual(expanded["components"]["frontend"]["dir"], "frontend")
        self.assertEqual(expanded["components"]["backend"]["dir"], "backend")
        self.assertEqual(expanded["components"]["agent"]["dir"], "agent")
        self.assertEqual(expanded["components"]["agent"]["frontend_dir"], "frontend/src/modules/agent")
        self.assertEqual(expanded["components"]["mcp"]["dir"], "mcp")
        render(self.root, expanded)
        self.assertIn("(mcp/AGENTS.md)", read_text(self.root / "AGENTS.md"))
        self.assertIn("(../mcp/docs/README.md)", read_text(self.root / "docs/README.md"))
        self.assertIn("`frontend/package-lock.json`", read_text(self.root / "docs/STATUS.md"))
