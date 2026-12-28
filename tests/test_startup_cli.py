import json
from pathlib import Path

from project_init.common import read_json, write_json
from project_init.source import git
from test_cli import CommandCase


class StartupCLI(CommandCase):
    def setUp(self):
        super().setUp()
        self.app = self.work / "app"
        self.app.mkdir()
        git(self.app, "init", "-q")
        self.spec = self.app / "python-service-template/startup.json"
        self.example = read_json(Path(__file__).resolve().parents[1] / "docs/startup/startup.example.json")
        write_json(self.spec, self.example)
        write_json(self.app / "standards/index.json", {})
        self.commit()
        self.sources = self.work / "sources.json"
        write_json(self.sources, {"app": {"local_path": str(self.app)}, "source_mode": "local"})
        self.args = ["new", self.work / "widget", "--name", "Customer", "--base", "python-service",
                     "--sources", self.sources]

    def commit(self):
        git(self.app, "add", "--all")
        git(self.app, "-c", "user.email=test@example.invalid", "-c", "user.name=test", "commit", "-qm", "fixture")

    def test_preview_committed_requirements_and_invalid_declaration(self):
        write_json(self.spec, {"schema_version": 2})
        output = self.cli(*self.args, "--dry-run")
        plan = json.loads(output[output.index("{"):])
        self.assertEqual(plan["startup"]["schema_version"], 1)
        self.assertEqual(plan["requirements"]["backend"]["tools"][0]["version"], "3.13.x")
        self.commit()
        self.assertIn("startup.json", self.cli(*self.args, "--dry-run", ok=False))
        self.assertFalse(self.args[1].exists())

    def test_project_identity_precedence(self):
        for args, expected in (([], "widget"), (["--project-id", "keep-id"], "keep-id")):
            plan = json.loads(self.cli(*self.args, *args, "--dry-run"))
            self.assertEqual(plan["project"]["id"], expected)
            self.assertEqual(plan["requirements"]["backend"]["identity"], expected + "-backend")

    def test_declared_identity_does_not_touch_private_paths(self):
        self.example["identity"] = [{"path": ".env.local.local", "field": "PROJECT_ID",
                                     "derive": "project_id", "expected": "demo"}]
        write_json(self.spec, self.example)
        self.commit()
        self.assertIn("identity", self.cli(*self.args, "--dry-run", ok=False))

    def test_derive_and_check_known_fields_in_all_environments(self):
        from project_init.startup import apply_identity
        for project in ("quality-hub", "another"):
            plan = {"project": {"id": project}, "components": {"backend": {"template": "python-backend"}}}
            declaration = {"identity": []}
            for env in ("local", "test", "production"):
                anchor = "app_service_platform_" + env
                name = ".env." + env
                (self.work / name).write_text(f"DATABASE__URL=postgresql://db/{anchor}\nISSUER={anchor}\n")
                declaration["identity"].append({"path": name, "field": "DATABASE__URL",
                                                "derive": "database_name", "expected": anchor})
            apply_identity(self.work, plan, "backend", declaration, write=True)
            apply_identity(self.work, plan, "backend", declaration)
            for env in ("local", "test", "production"):
                text = (self.work / (".env." + env)).read_text()
                self.assertIn("db/" + project.replace("-", "_") + "_" + env, text)
                self.assertIn("ISSUER=app_service_platform_" + env, text)
            (self.work / ".env.test").write_text("DATABASE__URL=postgresql://db/app_service_platform_test")
            with self.assertRaisesRegex(ValueError, "DATABASE__URL"):
                apply_identity(self.work, plan, "backend", declaration)

    def test_add_preview_lists_only_new_requirements(self):
        from project_init.plan import MANIFEST, project_plan
        from test_cli import agent_source
        plan = project_plan(self.root, "Demo", "java-backend", project_id="previous")
        plan["sources"]["repos"]["app"] = {"mode": "local", "ref": "main", "url": "", "commit": None}
        plan["startup"] = {"schema_version": 1}
        write_json(self.root / MANIFEST, plan)
        agent_source(self.work / "agent")
        write_json(self.sources, {"agent": {"local_path": str(self.work / "agent")}, "source_mode": "local"})
        data = json.loads(self.cli("add", "agent", "--target", self.root, "--dry-run", "--sources", self.sources))
        self.assertEqual(data["project"]["id"], "previous")
        self.assertEqual(data["requirements"]["added_roles"], ["agent"])
        self.assertIn("AGENT_BRIDGE_TOKEN", data["requirements"]["new_configuration"])
        self.assertNotIn("backend", data["requirements"])
        self.assertIn("business:agent:use", data["requirements"]["manual_permissions"])
