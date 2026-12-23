from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from project_init import assembly, root_assets
from project_init.common import read_text, write_text
from project_init.plan import project_plan
from project_init.source import configuration, resolve


@unittest.skipUnless(all(configuration(None)[key]["local_path"].is_dir() for key in ("mcp", "app")),
                     "需要本地 MCP 和公共规范源")
class McpDocsTests(unittest.TestCase):
    def check_links(self, root, dst):
        for doc in dst.rglob("*.md"):
            if doc.is_relative_to(root / "standards"):
                continue
            body = read_text(doc)
            self.assertNotRegex(body, r"## Agent skills|docs/agents/|template\.py init|mcp-service-template")
            for link in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", body):
                if "://" not in link:
                    self.assertTrue((doc.parent / link).exists(), f"{doc} -> {link}")

    def test_service_docs(self):
        with TemporaryDirectory() as directory:
            work = Path(directory).resolve()
            for layout in ("flat", "monorepo"):
                with self.subTest(layout=layout):
                    root = work / layout
                    plan = project_plan(root, "demo", "none", ["mcp"], layout=layout, ports={"mcp": 15555})
                    sources = resolve(plan, ["mcp"], configuration(None), work / ("sources-" + layout), "local")
                    source = sources["mcp"]
                    # Exercise changes to the temporary Git snapshot only.
                    extra_sections = []
                    if layout == "monorepo" and source.is_relative_to(work):
                        agents_src = "backend/AGENTS.md" if (source / "backend/AGENTS.md").is_file() else "AGENTS.md"
                        for src_rel, dst_rel in ((agents_src, "AGENTS.md"), ("docs/access.md", "docs/access.md"), ("docs/results.md", "docs/results.md")):
                            write_text(source / src_rel, read_text(source / src_rel) + "\n## 新增技术规则\n")
                            extra_sections.append(dst_rel)
                    assembly.export(root, plan, sources, ["mcp"])
                    root_assets.render(root, plan)
                    dst = root / plan["components"]["mcp"]["dir"]
                    self.assertFalse((root / "CONTEXT.md").exists())
                    for path in (".scratch", "docs/agents", "docs/adr", "docs/initialization.md"):
                        self.assertFalse((dst / path).exists(), path)
                    glossary = "docs/mcp-glossary.md" if layout == "flat" else "CONTEXT.md"
                    self.assertIn("**工具契约**", read_text(dst / glossary))
                    self.assertIn(Path(glossary).name, read_text(dst / "docs/README.md"))
                    entry = "(onboarding.md)" if layout == "flat" else "(../services/mcp/docs/README.md)"
                    self.assertIn(entry, read_text(root / "docs/README.md"))
                    self.assertIn("OBSERVABILITY_", read_text(dst / "AGENTS.md"))
                    self.assertIn("AUDIT_HMAC_SECRET", read_text(dst / "docs/observability.md"))
                    self.assertIn("order_limit", read_text(dst / "docs/onboarding.md"))
                    self.assertIn("127.0.0.1:15555/mcp", read_text(dst / "docs/guide.md"))
                    self.assertTrue((dst / "docs/releases/README.md").is_file())
                    app_json = read_text(dst / "application.json")
                    self.assertIn('"repository"', app_json)
                    self.assertIn('"commit"', app_json)
                    service_src = source / "backend" if (source / "backend/scripts/template.py").is_file() else source
                    for src_root, path in (
                        (service_src, "scripts/template.py"),
                        (service_src, "tests/test_template.py"),
                        (source, "examples/equipment/verify.py"),
                    ):
                        self.assertEqual((src_root / path).read_bytes(), (dst / path).read_bytes())
                    for path in extra_sections:
                        self.assertIn("## 新增技术规则", read_text(dst / path))
                    self.check_links(root, dst)
