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
