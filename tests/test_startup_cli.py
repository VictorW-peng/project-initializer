import json
from pathlib import Path

from project_init.common import read_json, write_json
from project_init.source import git
from project_init.plan import startup_plan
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
        self.assertEqual(plan["startup"]["schema_version"], 2)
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
        from project_init.plan import project_plan
        from test_startup_scripts import declaration
        for project in ("quality-hub", "java"):
            plan = project_plan(self.work, "Demo", "python-backend", project_id=project)
            plan["startup"] = startup_plan(plan)
            spec = declaration("python-backend", [])
            private = self.work / ".env.local"
            private.write_text("ISSUER=untouched")
            apply_identity(self.work, plan, "backend", spec, write=True)
            data = read_json(self.work / "startup.json")
            apply_identity(self.work, plan, "backend", data)
            values = {i["key"]: i["defaults"] for i in data["inputs"]}
            for env, suffix in (("local", "local"), ("test", "test"), ("production", "prod")):
                self.assertEqual(values["PROJECT_ID"][env], project)
                self.assertEqual(values["DATABASE_NAME"][env], project.replace("-", "_") + "_" + suffix)
            self.assertEqual(private.read_text(), "ISSUER=untouched")
            values["PROJECT_ID"]["local"] = project + "-other"
            with self.assertRaisesRegex(ValueError, "startup.json"):
                apply_identity(self.work, plan, "backend", data)

    def test_add_preview_lists_only_new_requirements(self):
        from project_init.plan import MANIFEST, project_plan
        from test_cli import agent_source
        plan = project_plan(self.root, "Demo", "java-backend", project_id="previous")
        plan["sources"]["repos"]["app"] = {"mode": "local", "ref": "main", "url": "", "commit": None}
        plan["startup"] = startup_plan(plan)
        write_json(self.root / MANIFEST, plan)
        agent_source(self.work / "agent")
        write_json(self.sources, {"agent": {"local_path": str(self.work / "agent")}, "source_mode": "local"})
        data = json.loads(self.cli("add", "agent", "--target", self.root, "--dry-run", "--sources", self.sources))
        self.assertEqual(data["project"]["id"], "previous")
        self.assertEqual(data["requirements"]["added_roles"], ["agent"])
        self.assertIn("AGENT_BRIDGE_TOKEN", data["requirements"]["new_configuration"])
        self.assertNotIn("backend", data["requirements"])
        self.assertIn("business:agent:use", data["requirements"]["manual_permissions"])
        self.assertEqual(data["requirements"]["agent"]["database"], "postgresql")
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
        plan["startup"] = startup_plan(plan)
        plan["components"]["backend"]["source_commit"] = base
        write_json(self.root / MANIFEST, plan)
        component = self.root / "services/backend"
        write_json(component / "startup.json", spec)
        write_text(component / revision, "initial")
        spec["inputs"].append(setting("NEW_SECRET"))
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
        plan["startup"] = startup_plan(plan)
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
        from project_init.startup import apply_identity
        apply_identity(component, plan, "agent", read_json(folder / "startup.json"), write=True)
        self.cli(*finalize, ok=False)
        for path in (retained, customized):
            finalize.extend(["--verified-resolution", "services/agent/" + path])
        self.cli(*finalize, "--dry-run")
        write_json(component / "startup.json", spec)
        self.cli(*finalize, "--dry-run", ok=False)
        from project_init.startup import apply_identity
        apply_identity(component, plan, "agent", read_json(folder / "startup.json"), write=True)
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
        with patch("project_init.template_diff.doctor.inspect", return_value=Report()) as inspect, \
                patch("project_init.template_diff.startup.local"):

            self.cli(*finalize)
            inspect.assert_called_once()
        self.assertEqual(read_json(self.root / MANIFEST)["components"]["agent"]["source_commit"], target)
        self.assertEqual((component / retained).read_text(), "keep")
        self.assertEqual((component / customized).read_text(), "merged")

    def test_agent_upgrade_preserves_selected_storage_and_ignores_root_dev_and_test_host(self):
        from unittest.mock import patch
        from project_init.common import write_text
        from project_init.doctor import Report
        from project_init.plan import MANIFEST, project_plan
        from project_init.startup import apply_identity
        from test_startup_scripts import declaration

        repo = self.work / "agent-upgrade"
        repo.mkdir()
        git(repo, "init", "-q")
        spec_v1 = declaration("agent", [])
        write_json(repo / "backend/startup.json", spec_v1)
        write_text(repo / "backend/app/framework/core.py", "v1\n")
        write_text(repo / "backend/.env.example", "DATABASE_TYPE=postgresql\n")
        write_text(repo / "backend/template.json", '{"version":"0.1.0"}\n')
        git(repo, "add", "--all")
        git(repo, "-c", "user.email=test@example.invalid", "-c", "user.name=test", "commit", "-qm", "v1")
        base_sha = git(repo, "rev-parse", "HEAD")

        # Upstream updates framework and adds repo-root dev.* and test-host/.
        spec_v2 = declaration("agent", [])
        write_json(repo / "backend/startup.json", spec_v2)
        write_text(repo / "backend/app/framework/core.py", "v2\n")
        write_text(repo / "backend/.env.example", "DATABASE_TYPE=postgresql\n")
        write_text(repo / "dev.ps1", "# template repo root launcher\n")
        write_text(repo / "dev.sh", "#!/usr/bin/env bash\n")
        write_text(repo / "test-host/index.html", "<html></html>\n")
        write_json(repo / "test-host/package.json", {"name": "test-host", "dependencies": {}})
        git(repo, "add", "--all")
        git(repo, "-c", "user.email=test@example.invalid", "-c", "user.name=test", "commit", "-qm", "v2")
        target_sha = git(repo, "rev-parse", "HEAD")

        cfg = self.work / "agent-sources.json"
        write_json(cfg, {"agent": {"local_path": str(repo)}, "source_mode": "local"})

        # Both PostgreSQL and explicit-SQLite standalone Agents preserve their storage on upgrade
        # and never receive template repo-root dev.* or test-host/.
        for selected in ("postgresql", "sqlite"):
            with self.subTest(storage=selected):
                target_root = self.work / f"solo-{selected}"
                plan = project_plan(target_root, "Solo", "none", ["agent"], project_id="solo-" + selected)
                plan["startup"] = startup_plan(plan, selected)
                plan["sources"]["repos"]["agent"] = {"mode": "local", "ref": "main", "url": "", "commit": base_sha}
                plan["components"]["agent"]["source_commit"] = base_sha
                write_json(target_root / MANIFEST, plan)
                comp = target_root / "services/agent"
                write_text(comp / "app/framework/core.py", "v1\n")
                write_text(comp / "template.json", '{"version":"0.1.0"}\n')
                apply_identity(comp, plan, "agent", spec_v1, write=True)
                write_text(comp / ".env.local", f"DATABASE_TYPE={selected}\n")

                args = ["agent", "--target", target_root, "--sources", cfg]
                diff = json.loads(self.cli("template-diff", *args, "--ref", target_sha))
                self.assertIn("services/agent/app/framework/core.py", diff["safe_sync"]["replace"])
                self.assertNotIn("dev.ps1", json.dumps(diff))
                self.assertNotIn("dev.sh", json.dumps(diff))
                self.assertNotIn("test-host", json.dumps(diff))
                self.cli("template-sync", *args, "--to", target_sha)
                self.assertEqual((comp / "app/framework/core.py").read_text(), "v2\n")
                self.assertFalse((target_root / "dev.ps1").exists())
                self.assertFalse((target_root / "dev.sh").exists())
                self.assertFalse((target_root / "test-host").exists())
                self.assertFalse((comp / "dev.ps1").exists())
                self.assertFalse((comp / "test-host").exists())
                storage = next(i for i in read_json(comp / "startup.json")["inputs"] if i["key"] == "DATABASE_TYPE")
                self.assertEqual(storage["defaults"]["local"], selected)
                self.assertEqual(storage["defaults"]["test"], "postgresql")
                self.assertEqual(storage["defaults"]["production"], "postgresql")
                self.assertIn(f"DATABASE_TYPE={selected}", (comp / ".env.example").read_text("utf-8"))
                with patch("project_init.template_diff.doctor.inspect", return_value=Report()), \
                        patch("project_init.template_diff.startup.local"):
                    self.cli("template-finalize", *args, "--commit", target_sha)
                manifest_after = read_json(target_root / MANIFEST)
                self.assertEqual(manifest_after["components"]["agent"]["source_commit"], target_sha)
                self.assertEqual(manifest_after["startup"]["storage"], {"agent": selected})
                self.assertEqual((comp / ".env.local").read_text("utf-8"), f"DATABASE_TYPE={selected}\n")
