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
        write_text(self.root / "service.sh", "native script")
        write_text(self.root / ".gitignore", "native-cache/\n")
        render(self.root, project_plan(self.root, "sample", "python-service", layout="flat"))
        for name in documents:
            self.assertTrue((self.root / name).read_bytes().endswith(b"native content\r\n"))
        self.assertEqual(read_text(self.root / "service.sh"), "native script")
        self.assertIn("native-cache/", read_text(self.root / ".gitignore"))
        self.assertFalse((self.root / "deploy/nginx").exists())
        dev_compose = read_text(self.root / "deploy/compose.dev.yaml")
        self.assertIn("build:", dev_compose)
        self.assertIn("target: http", dev_compose)
        self.assertIn("127.0.0.1:15014:15014", dev_compose)
        prod_compose = read_text(self.root / "deploy/compose.yaml")
        self.assertNotIn("build:", prod_compose)
        self.assertIn("${BACKEND_IMAGE}", prod_compose)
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

    def test_full_stack_modern_and_frontend_only_agent(self):
        plan = project_plan(
            self.root, "sample", frontend="react-frontend", backend="python-backend",
            capabilities=["agent", "algorithm", "mcp"],
            public_path="/tools", ports={"agent": 16000, "backend": 15112},
        )
        render(self.root, plan)
        rules = read_text(self.root / "AGENTS.md")
        self.assertIn("services/backend/src/app/bootstrap/", rules)
        self.assertIn("services/frontend/src/modules/", rules)
        self.assertIn("http://localhost:15010/tools/chat/", read_text(self.root / "README.md"))
        for role in plan["components"]:
            self.assertIn(f"(services/{role}/AGENTS.md)", rules)
        index = read_text(self.root / "docs/README.md")
        for role in ("backend", "frontend", "algorithm", "mcp"):
            self.assertIn(f"(../services/{role}/docs/README.md)", index)
        # Modern react-frontend uses built-in container Nginx instead of deploy/nginx/default.conf.
        self.assertFalse((self.root / "deploy/nginx/default.conf").exists())
        dev_compose = read_text(self.root / "deploy/compose.dev.yaml")
        self.assertEqual(dev_compose.count("build:"), 5)
        self.assertIn("context: ../services/agent", dev_compose)
        self.assertIn("context: ../services/frontend", dev_compose)
        self.assertIn('PUBLIC_PATH: "/tools/"', dev_compose)
        self.assertIn('API_PROXY_TARGET: "http://backend:15012"', dev_compose)
        self.assertIn('AGENT_PROXY_TARGET: "http://agent:8000"', dev_compose)
        self.assertIn("16000:8000", dev_compose)
        self.assertIn(".agent-workspace:/service/workspace", dev_compose)
        prod_compose = read_text(self.root / "deploy/compose.yaml")
        self.assertNotIn("build:", prod_compose)
        for image in ("BACKEND", "FRONTEND", "ALGORITHM", "MCP", "AGENT"):
            self.assertIn(f"${{{image}_IMAGE}}", prod_compose)
        status = read_text(self.root / "docs/STATUS.md")
        for task in ("install.ps1 -Services frontend", "AccessPolicy", "MCP_DELEGATION_ISSUER", "check-bundle-budget.mjs"):
            self.assertIn(task, status)
        for script in ("dev.sh", "dev.ps1"):
            text = read_text(self.root / "scripts" / script)
            positions = [text.index(f"'{role}'") for role in ("mcp", "algorithm", "backend", "agent", "frontend")]
            self.assertEqual(positions, sorted(positions))

        # Frontend + Agent without local backend works cleanly.
        fe_only_root = self.root / "fe-agent"
        fe_only_root.mkdir()
        fe_plan = project_plan(fe_only_root, "chatapp", frontend="react-frontend", backend="none", capabilities=["agent"])
        render(fe_only_root, fe_plan)
        self.assertIn("API_PROXY_TARGET", read_text(fe_only_root / "docs/STATUS.md"))
        self.assertIn("host.docker.internal:15011", read_text(fe_only_root / "deploy/compose.dev.yaml"))

    def test_legacy_coupled_and_top_level_monorepo_compatibility(self):
        plan = project_plan(
            self.root, "legacy", None, ["agent"], legacy_base="python-react", services_dir="",
        )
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
        self.assertEqual(expanded["components"]["mcp"]["ports"]["http"], 15017)
        render(self.root, expanded)
        self.assertTrue((self.root / "deploy/nginx/default.conf").is_file())
        self.assertIn("(mcp/AGENTS.md)", read_text(self.root / "AGENTS.md"))
        self.assertIn("(../mcp/docs/README.md)", read_text(self.root / "docs/README.md"))
        self.assertIn("`frontend/package-lock.json`", read_text(self.root / "docs/STATUS.md"))
