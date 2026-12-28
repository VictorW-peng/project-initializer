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

    def test_project_id_is_an_exact_slot_even_if_template_contains_name(self):
        from project_init.startup import apply_identity
        from project_init.common import write_text
        path = self.work / ".env.local"
        data = {"identity": [dict(path=path.name, field="PROJECT_ID", derive="project_id",
                                  expected="java-backend-template")]}
        plan = {"project": {"id": "java"}}
        write_text(path, "PROJECT_ID=java-backend-template")
        apply_identity(self.work, plan, "backend", data, write=True)
        self.assertEqual(path.read_text().strip(), "PROJECT_ID=java")
        write_text(path, "PROJECT_ID=java-other")
        with self.assertRaisesRegex(ValueError, "PROJECT_ID"):
            apply_identity(self.work, plan, "backend", data)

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
        self.assertEqual(data["requirements"]["agent"]["database"], "sqlite")
        write_json(self.sources, {"app": {"local_path": str(self.app)}, "source_mode": "local"})
        data = json.loads(self.cli("add", "algorithm", "--target", self.root, "--dry-run", "--sources", self.sources))
        self.assertNotIn("migration", data["requirements"])
        self.assertNotIn("session_change", data["requirements"])

    def test_upgrade_reports_required_delta_and_preserves_published_revision(self):
        from project_init.plan import MANIFEST, project_plan
        from test_startup_scripts import declaration, setting

        spec = declaration("python-backend", [])
        folder = self.app / "python-backend-template"
        revision = Path("src/app/db/versions/0001.py")
        from project_init.common import write_text
        scripts = ["src/app/db/startup/0001.sql", "src/app/db/startup/objects-0001.json"]
        for script in scripts:
            write_text(folder / script, "published")
        write_text(folder / revision, "initial")
        write_json(folder / "startup.json", spec)
        self.commit()
        base = git(self.app, "rev-parse", "HEAD")
        plan = project_plan(self.root, "Demo", "python-backend", project_id="previous")
        plan["sources"]["repos"]["app"] = {"mode": "local", "ref": "main", "url": "", "commit": base}
        plan["startup"] = {"schema_version": 1}
        plan["components"]["backend"]["source_commit"] = base
        write_json(self.root / MANIFEST, plan)
        component = self.root / "services/backend"
        write_json(component / "startup.json", spec)
        write_text(component / revision, "initial")
        spec["inputs"] = [setting("NEW_SECRET")]
        spec["database"]["revisions"] = [dict(domain="app", **{"from": "one", "to": "two"})]
        write_json(folder / "startup.json", spec)
        for script in scripts:
            write_text(folder / script, "changed")
        write_text(folder / "server/db/framework/V2.sql", "new")
        write_text(folder / revision, "unexpected mutation")
        self.commit()
        args = ["backend", "--target", self.root, "--sources", self.sources]
        report = json.loads(self.cli("template-diff", *args, "--ref", "HEAD"))
        self.assertEqual(report["startup"]["new_required"][0]["key"], "NEW_SECRET")
        self.assertEqual(3, sum(item["reason"] == "immutable_revision" for item in report["conflicts"]))
        self.assertIn("services/backend/server/db/framework/V2.sql", report["impact_signals"]["migrations_added"])
        self.cli("template-sync", *args, "--to", "HEAD", "--adopt-template", ok=False)
        self.assertEqual((component / revision).read_text(), "initial")

    def test_light_upgrade_uses_source_lists_not_project_exceptions(self):
        from project_init.plan import MANIFEST, project_plan
        from project_init.common import write_text
        from test_startup_scripts import declaration

        plan = project_plan(self.root, "Demo", "react-frontend", ["agent"], project_id="demo", agent_entries=["api"])
        plan["startup"] = {"schema_version": 1}
        plan["sources"]["repos"]["app"] = {"mode": "local", "ref": "main", "url": "", "commit": None}
        spec = declaration("agent", [])
        owned = "app/business/light/service.py"
        customized = "app/business/light/api.py"
        ledger = "app/business/light/ledger.py"
        removed = "app/business/light/obsolete.py"
        retained = "app/business/light/settings.py"
        spec["upgrade"]["light_managed"] = [owned, customized, removed, retained]
        folder = self.app / "backend"
        write_json(folder / "startup.json", spec)
        component = self.root / "services/agent"
        for path in (owned, customized, ledger, removed, retained):
            write_text(folder / path, "base")
            write_text(component / path, "base")
        self.commit()
        base = git(self.app, "rev-parse", "HEAD")
        plan["components"]["agent"]["source_commit"] = base
        plan["sources"]["repos"]["agent"] = {"mode": "local", "ref": "main", "url": "", "commit": base}
        write_json(self.root / MANIFEST, plan)
        added = "app/business/light/db/versions/0004_account.py"
        (folder / removed).unlink()
        spec["upgrade"]["light_managed"].remove(removed)
        write_text(component / retained, "keep")
        spec["upgrade"]["light_managed"].append(added)
        write_text(folder / added, "new file")
        write_json(folder / "startup.json", spec)
        spec["upgrade"]["light_managed"].append(ledger)
        write_json(component / "startup.json", spec)
        write_text(component / customized, "custom")
        for path in (owned, customized, ledger):
            write_text(folder / path, "new")
        self.commit()
        write_json(self.sources, {"agent": {"local_path": str(self.app)}, "source_mode": "local"})
        args = ["agent", "--target", self.root, "--sources", self.sources]
        report = json.loads(self.cli("template-diff", *args, "--ref", "HEAD"))
        self.assertIn("services/agent/" + removed, report["safe_sync"]["delete"])
        write_text(component / removed, "edited")
        deletion = json.loads(self.cli("template-diff", *args, "--ref", "HEAD"))
        self.assertIn("services/agent/" + removed, [item["path"] for item in deletion["conflicts"]])
        write_text(component / removed, "base")
        self.assertIn("services/agent/" + owned, report["safe_sync"]["replace"])
        self.assertIn("services/agent/" + customized, [v["path"] for v in report["conflicts"]])
        self.cli("template-sync", *args, "--to", "HEAD", "--adopt-template", ok=False)
        self.cli("template-sync", *args, "--to", "HEAD")
        self.assertEqual((component / owned).read_text(), "new")
        self.assertEqual((component / customized).read_text(), "custom")
        self.assertEqual((component / ledger).read_text(), "base")
        self.assertEqual((component / added).read_text(), "new file")
        again = json.loads(self.cli("template-diff", *args, "--ref", "HEAD"))
        self.assertNotIn("services/agent/" + added, [v["path"] for v in again["conflicts"]])
        self.assertFalse((component / removed).exists())
        target = git(self.app, "rev-parse", "HEAD")
        finalize = ["template-finalize", *args, "--commit", target]
        write_json(component / "startup.json", read_json(folder / "startup.json"))
        self.cli(*finalize, ok=False)
        for path in (retained, customized):
            finalize.extend(["--verified-resolution", "services/agent/" + path])
        self.cli(*finalize, "--dry-run")
        write_json(component / "startup.json", spec)
        self.cli(*finalize, "--dry-run", ok=False)
        write_json(component / "startup.json", read_json(folder / "startup.json"))
        write_text(component / customized, "<<<<<<< ours\n=======\n>>>>>>> theirs")
        self.cli(*finalize, "--dry-run", ok=False)
        write_text(component / customized, "merged")
        self.assertIn("体检", self.cli(*finalize, ok=False))
        self.assertEqual(read_json(self.root / MANIFEST)["components"]["agent"]["source_commit"], base)
        write_text(component / added, "business")
        again = json.loads(self.cli("template-diff", *args, "--ref", "HEAD"))
        self.assertIn("services/agent/" + added, [v["path"] for v in again["conflicts"]])

        # The previous fixture deliberately added ledger only to the project. Now reject even
        # an upstream declaration which claims ownership of the business file.
        write_json(folder / "startup.json", spec)
        self.commit()
        conflict = json.loads(self.cli("template-diff", *args, "--ref", "HEAD"))
        self.assertTrue(conflict["startup"]["write_blocked"])
        spec["upgrade"]["light_managed"].remove(ledger)
        spec["upgrade"]["light_managed"].append("app/business/light/*.py")
        write_json(folder / "startup.json", spec)
        self.commit()
        unsafe = json.loads(self.cli("template-diff", *args, "--ref", "HEAD"))
        self.assertTrue(unsafe["startup"]["write_blocked"])
        self.assertTrue(unsafe["conflicts"])
        self.cli("template-sync", *args, "--to", "HEAD", ok=False)
        self.assertEqual((component / ledger).read_text(), "base")

        from unittest.mock import patch
        from project_init.doctor import Report
        write_text(component / added, "new file")
        with patch("project_init.template_diff.doctor.inspect", return_value=Report()) as inspect:
            self.cli(*finalize)
            inspect.assert_called_once()
        self.assertEqual(read_json(self.root / MANIFEST)["components"]["agent"]["source_commit"], target)
        self.assertEqual((component / retained).read_text(), "keep")
        self.assertEqual((component / customized).read_text(), "merged")
