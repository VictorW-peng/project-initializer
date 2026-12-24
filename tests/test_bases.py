"""Offline export checks against the sibling app-project-templates checkout."""
from pathlib import Path
from tempfile import TemporaryDirectory
import tomllib
import unittest
import xml.etree.ElementTree as ET

from project_init.common import ENVIRONMENTS, read_json, read_text
from project_init.exporters.manifest_exporter import export_component
from project_init.plan import project_plan


APP = Path(__file__).resolve().parents[2] / "app-project-templates"


@unittest.skipUnless(APP.is_dir(), "需要同级目录 app-project-templates")
class BaseExportTests(unittest.TestCase):
    def export(self, base=None, *, frontend=None, backend=None, **options):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root = Path(work.name)
        plan = project_plan(
            root, "示例 <A&B>", base, project_id="demo-app", version="2.1.3",
            frontend=frontend, backend=backend, **options,
        )
        for role in ("frontend", "backend", "algorithm"):
            if role in plan["components"]:
                plan["components"][role]["source_commit"] = "a" * 40
                export_component(root, APP, plan, role)
        return root

    def test_python_web_swaps_ports_and_keeps_the_dependency_graph(self):
        root = self.export("python-react", public_path="/tools", ports={"frontend": 15210, "backend": 15212})
        front = root / "services/frontend"
        back = root / "services/backend"

        # Frontend checks
        front_app = read_json(front / "application.json")
        self.assertEqual(front_app["name"], "demo-app-frontend")
        self.assertEqual(front_app["project_dir"], "services/frontend")
        self.assertEqual(front_app["template"], "app-project-templates")
        self.assertEqual(front_app["template_dir"], "react-frontend-template")
        self.assertEqual(front_app["baseline"]["commit"], "a" * 40)
        lock = read_json(front / "package-lock.json")
        before = read_json(APP / "react-frontend-template/package-lock.json")
        self.assertEqual(lock["name"], "demo-app-frontend")
        self.assertEqual(lock["packages"][""].get("name"), lock["name"])
        self.assertEqual(lock["packages"][""]["version"], "2.1.3")
        del lock["packages"][""], before["packages"][""]
        self.assertEqual(lock["packages"], before["packages"])
        self.assertIn("127.0.0.1:15210/tools/app", read_text(front / "docs/guide.md"))
        self.assertIn(r":15210\/tools\/app", read_text(front / "tests/readme.test.mjs"))
        self.assertIn(":15212", read_text(front / "tests/tool-config.test.mjs"))
        self.assertIn("FRONTEND_PORT ?? 15210", read_text(front / "vite.config.ts"))
        self.assertIn("示例 <A&B>", read_text(front / "tests/e2e/app.spec.ts"))

        # Backend checks
        back_app = read_json(back / "application.json")
        self.assertEqual(back_app["name"], "demo-app-backend")
        self.assertEqual(back_app["template_dir"], "python-backend-template")
        self.assertFalse((back / "tests-template").exists())
        self.assertFalse((back / "docs/docs/template-initialization.md").exists())
        self.assertNotIn("template-initialization.md", read_text(back / "AGENTS.md"))
        self.assertNotIn("template-initialization.md", read_text(back / "docs/README.md"))
        self.assertNotIn("template-initialization.md", read_text(back / "docs/docs/README.md"))
        for environment in ENVIRONMENTS:
            settings = read_text(front / f".env.{environment}").splitlines()
            self.assertIn("PUBLIC_PATH=/tools/", settings)
            self.assertIn("FRONTEND_PORT=15210", settings)
            self.assertIn("API_PROXY_TARGET=http://127.0.0.1:15212", settings)
            backend_env = read_text(back / f".env.{environment}").splitlines()
            self.assertIn("SERVER__PORT=15212", backend_env)
            self.assertIn("OBSERVABILITY__METRICS_NAMESPACE=demo_app", backend_env)

    def test_python_backend_and_algorithm_have_distinct_artifacts(self):
        root = self.export("python-service", capabilities=["algorithm"])
        for role, port in (("backend", 15014), ("algorithm", 15015)):
            service = root / "services" / role
            name = f"demo-app-{role}"
            metadata = tomllib.loads(read_text(service / "pyproject.toml"))
            self.assertEqual(metadata["project"]["name"], name)
            self.check_service_docs(service, name, "HTTP 服务或 CLI/批处理", flat=False)
            lock = tomllib.loads(read_text(service / "uv.lock"))
            packages = [p for p in lock["package"] if p["source"] == {"virtual": "."}]
            self.assertEqual([(p["name"], p["version"]) for p in packages], [(name, "2.1.3")])
            self.assertIn(f"{name}.tar.gz", read_text(service / "scripts/package.py"))
            self.assertIn(f'title="{name}"', read_text(service / "src/service_app/application.py"))
            self.assertIn(f"SERVICE_PORT={port}", read_text(service / ".env.local"))
            self.assertEqual(read_json(service / "application.json")["name"], name)
            self.assertTrue((service / "tests/test_packaging.py").is_file())

    def test_java_web_keeps_reactor_parents_and_rewrites_dockerfile(self):
        root = self.export("java-react", ports={"backend": 15211, "frontend": 15210})
        dest = root / "services/backend"
        self.assertFalse((dest / "docs/project-guide.md").exists())
        self.assertNotIn("project-guide.md", read_text(dest / "README.md"))
        self.assertNotIn("project-guide.md", read_text(dest / "AGENTS.md"))
        self.assertNotIn("project-guide.md", read_text(dest / "docs/README.md"))
        self.assertIn("demo-app-backend.jar", read_text(dest / "docs/README.md"))
        self.assertIn("demo-app-backend.jar", read_text(dest / "Dockerfile"))
        self.assertIn("15211", read_text(dest / "Dockerfile"))
        self.assertIn("demo-app-backend.jar", read_text(dest / "scripts/linux/project.sh"))
        self.assertIn("demo-app-backend.jar", read_text(dest / "scripts/windows/project.ps1"))
        parent = ET.parse(dest / "pom.xml").findtext("{*}artifactId")
        self.assertEqual(parent, "demo-app-backend-parent")
        for module in dest.glob("app-*/pom.xml"):
            self.assertEqual(ET.parse(module).findtext("{*}parent/{*}artifactId"), parent)
        server = ET.parse(dest / "app-server/pom.xml")
        self.assertEqual(server.findtext("{*}artifactId"), "demo-app-backend")
        self.assertEqual(server.findtext("{*}build/{*}finalName"), "demo-app-backend")
        self.assertEqual(read_json(dest / "application.json")["template_dir"], "java-backend-template")
        for environment in ENVIRONMENTS:
            lines = read_text(dest / f".env.{environment}").splitlines()
            self.assertIn("PYTHON_SERVICE_ENABLED=false", lines)
            self.assertIn("SERVER_PORT=15211", lines)

    def test_flat_java_service_preserves_script_and_test_layout(self):
        root = self.export("java-service", layout="flat")
        self.check_service_docs(root, "demo-app-backend", "服务用途", flat=True)
        for file in ("Dockerfile", "scripts/linux/project.sh", "scripts/windows/project.ps1"):
            self.assertIn("target/demo-app-backend.jar", read_text(root / file))
        self.assertIn("SERVICE_PORT=15013", read_text(root / ".env.local"))
        self.assertEqual(read_json(root / "application.json")["project_dir"], ".")
        self.assertTrue((root / "tests").is_dir())

    def check_service_docs(self, service, name, purpose, *, flat):
        self.assertFalse((service / "docs/initialization.md").exists())
        rules = read_text(service / "AGENTS.md")
        self.assertIn(purpose, rules)
        self.assertIn("认证归属、API 路径", rules)
        self.assertIn("[能力选择](docs/feature-selection.md)", rules)
        self.assertNotIn("initialization.md", rules)
        index = read_text(service / "docs/README.md")
        self.assertNotIn("initialization.md", index)
        options = read_text(service / "docs/feature-selection.md")
        self.assertIn(name, options)
        self.assertIn("认证与权限", options)
