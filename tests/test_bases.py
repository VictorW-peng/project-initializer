"""Offline export checks against the sibling app-service-platform checkout."""
from pathlib import Path
from tempfile import TemporaryDirectory
import tomllib
import unittest
import xml.etree.ElementTree as ET

from project_init.common import ENVIRONMENTS, read_json, read_text
from project_init.exporters.manifest_exporter import export_base
from project_init.plan import project_plan


APP = Path(__file__).resolve().parents[2] / "app-service-platform"


@unittest.skipUnless(APP.is_dir(), "需要同级目录 app-service-platform")
class BaseExportTests(unittest.TestCase):
    def export(self, base, **options):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root = Path(work.name)
        plan = project_plan(root, "示例 <A&B>", base, project_id="3d-app", version="2.1.3", **options)
        for role in ("backend", "algorithm"):
            if role in plan["components"]:
                export_base(root, APP, plan, role)
        return root

    def test_python_web_swaps_ports_and_keeps_the_dependency_graph(self):
        root = self.export("python-react", public_path="/tools", ports={"frontend": 8000, "backend": 8002})
        guide = read_text(root / "docs/development.md")
        self.assertIn("services/backend/src/app/bootstrap/", guide)
        self.assertIn("../services/backend/docs/standards/database-compatibility-standard.md", guide)
        self.assertIn("services/frontend/src/modules/", guide)
        self.assertIn("services/backend/docs/database/", guide)
        self.assertIn("npm run api:sync", guide)
        self.assertIn("DBA", guide)
        self.assertNotIn("通用主提示词", guide)
        self.assertNotIn("连接 134", guide)
        self.assertNotIn("Python React Template", read_text(root / "services/backend/docs/guide.md"))
        self.assertIn("(../../AGENTS.md)", read_text(root / "services/backend/AGENTS.md"))
        self.assertIn("(../../AGENTS.md)", read_text(root / "services/frontend/AGENTS.md"))
        self.assertEqual({p.name for p in (root / "docs").iterdir()}, {"development.md"})
        front = root / "services/frontend"
        lock = read_json(front / "package-lock.json")
        before = read_json(APP / "python-react-template/frontend/package-lock.json")
        self.assertEqual(lock["name"], "3d-app-frontend")
        self.assertEqual(lock["packages"][""].get("name"), lock["name"])
        self.assertEqual(lock["packages"][""]["version"], "2.1.3")
        del lock["packages"][""], before["packages"][""]
        self.assertEqual(lock["packages"], before["packages"])
        self.assertIn("<title>示例 &lt;A&amp;B&gt;</title>", read_text(front / "index.html"))
        self.assertIn("127.0.0.1:8000/tools/app", read_text(front / "docs/guide.md"))
        self.assertIn("前端默认开发端口 8000，Python 后端 8002。", read_text(front / "docs/guide.md"))
        self.assertIn(r":8000\/tools\/app", read_text(front / "tests/readme.test.mjs"))
        self.assertIn(":8002", read_text(front / "tests/tool-config.test.mjs"))
        self.assertIn("FRONTEND_PORT ?? 8000", read_text(front / "vite.config.ts"))
        for environment in ENVIRONMENTS:
            settings = read_text(front / f".env.{environment}").splitlines()
            self.assertIn("PUBLIC_PATH=/tools/", settings)
            self.assertIn("FRONTEND_PORT=8000", settings)
            self.assertIn("API_PROXY_TARGET=http://127.0.0.1:8002", settings)
            backend = read_text(root / "services/backend" / f".env.{environment}").splitlines()
            self.assertIn("SERVER__PORT=8002", backend)
            self.assertIn("OBSERVABILITY__METRICS_NAMESPACE=app_3d_app", backend)
        self.assertFalse((root / "tests").exists())

    def test_python_backend_and_algorithm_have_distinct_artifacts(self):
        root = self.export("python-service", capabilities=["algorithm"])
        for role, port in (("backend", 8000), ("algorithm", 18080)):
            service = root / "services" / role
            name = f"3d-app-{role}"
            metadata = tomllib.loads(read_text(service / "pyproject.toml"))
            self.assertEqual(metadata["project"]["name"], name)
            self.check_service_docs(service, name, "HTTP 服务或 CLI/批处理", flat=False)
            lock = tomllib.loads(read_text(service / "uv.lock"))
            packages = [p for p in lock["package"] if p["source"] == {"virtual": "."}]
            self.assertEqual([(p["name"], p["version"]) for p in packages], [(name, "2.1.3")])
            self.assertIn(f"{name}.tar.gz", read_text(service / "scripts/package.py"))
            self.assertIn(f"title=\"{name}\"", read_text(service / "src/service_app/application.py"))
            self.assertIn(f"DEFAULT_PORT={port}", read_text(service / "start.sh"))
            self.assertTrue((service / "tests/test_packaging.py").is_file())

    def test_java_web_keeps_reactor_parents_and_disables_legacy_service(self):
        root = self.export("java-react", ports={"backend": 9060, "frontend": 9061})
        self.assertEqual({p.name for p in (root / "docs").iterdir()}, {"development.md", "feature-selection.md"})
        guide = read_text(root / "docs/development.md")
        self.assertIn("OPENAPI_SOURCE=http://127.0.0.1:9060/api/v3/api-docs", guide)
        self.assertIn("(../standards/java/alibaba-java-taishan-coding-standard.md)", guide)
        self.assertIn("(../services/backend/docs/development.md)", guide)
        self.assertIn("services/frontend/src/modules/", guide)
        self.assertIn("(feature-selection.md)", guide)
        options = read_text(root / "docs/feature-selection.md")
        self.assertIn("ORACLE_ENABLED", options)
        self.assertIn("CACHE_TYPE", options)
        self.assertIn("../services/backend/docs/operations/cache.md", options)
        self.assertNotRegex(guide + options, r"project-guide\.md|本次框架决定|2026-10-18|python-mcp-template")
        backend_readme = read_text(root / "services/backend/docs/README.md")
        self.assertIn("3d-app-backend.jar", backend_readme)
        self.assertIn("(../../../docs/STATUS.md)", backend_readme)
        self.assertIn("services/backend/docs/designs/", read_text(root / "services/backend/platform-business/AGENTS.md"))
        for doc in root.rglob("*.md"):
            self.assertNotRegex(read_text(doc), "java-react-template|Java React Template", str(doc))
        self.assertEqual(read_json(root / "services/frontend/project.json")["id"], "3d-app")
        self.assertTrue((root / "services/frontend/build.env").is_file())
        dest = root / "services/backend"
        parent = ET.parse(dest / "pom.xml").findtext("{*}artifactId")
        for module in dest.glob("platform-*/pom.xml"):
            self.assertEqual(ET.parse(module).findtext("{*}parent/{*}artifactId"), parent)
        server = ET.parse(dest / "platform-server/pom.xml")
        self.assertEqual(server.findtext("{*}artifactId"), "3d-app-backend")
        self.assertEqual(server.findtext("{*}build/{*}finalName"), "3d-app-backend")
        for environment in ENVIRONMENTS:
            lines = read_text(dest / f".env.{environment}").splitlines()
            self.assertIn("PYTHON_SERVICE_ENABLED=false", lines)
            self.assertIn("SERVER_PORT=9060", lines)

    def test_flat_java_service_preserves_script_and_test_layout(self):
        root = self.export("java-service", layout="flat")
        self.check_service_docs(root, "3d-app-backend", "服务用途", flat=True)
        for file in ("build.sh", "start.sh", "restart.sh", "windows/project.ps1"):
            self.assertIn("target/3d-app-backend.jar", read_text(root / file))
        self.assertIn("SERVICE_PORT=8080", read_text(root / ".env.local"))
        self.assertTrue((root / "tests").is_dir())

    def check_service_docs(self, service, name, purpose, *, flat):
        self.assertFalse((service / "docs/initialization.md").exists())
        rules = read_text(service / "AGENTS.md")
        self.assertIn(purpose, rules)
        self.assertIn("认证归属、API 路径", rules)
        self.assertIn("[能力选择](docs/feature-selection.md)", rules)
        self.assertIn("(docs/STATUS.md)" if flat else "(../../docs/STATUS.md)", rules)
        index = read_text(service / "docs/README.md")
        self.assertIn("(STATUS.md)" if flat else "(../../../docs/STATUS.md)", index)
        options = read_text(service / "docs/feature-selection.md")
        self.assertIn(name, options)
        self.assertIn("认证与权限", options)
        docs = rules + index + options + read_text(service / "README.md")
        self.assertNotRegex(docs, r"initialization\.md|模板基线|派生|维护仓库|Service Template|-service-template")
