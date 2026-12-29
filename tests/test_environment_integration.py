"""Opt-in end-to-end checks against the two selected committed template repositories."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from project_init.startup_contract import parse_env

CLI = Path(__file__).resolve().parents[1] / "skills/biz-init/scripts/cli.py"
PAIR = os.environ.get("PROJECT_INIT_PAIRED_SOURCES")


@unittest.skipUnless(PAIR, "需要两仓 v2 Git 模板")
class TwoClones(unittest.TestCase):
    def run_cli(self, *args):
        proc = subprocess.run([sys.executable, "-B", CLI, *args], env=self.env, capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf8", "replace"))
        self.assertNotIn(b"fixture-secret", proc.stdout + proc.stderr)
        return proc.stdout

    def test_add_and_pull(self):
        self.env = dict(os.environ, GIT_AUTHOR_NAME="Test", GIT_COMMITTER_NAME="Test",
                        GIT_AUTHOR_EMAIL="test@example.org", GIT_COMMITTER_EMAIL="test@example.org",
                        PYTHONUTF8="1")
        for base in ("java-react", "python-react"):
            with self.subTest(base=base), TemporaryDirectory() as tmp:
                a, b = Path(tmp) / "first", Path(tmp) / "second"
                self.run_cli("new", a, "--name", "应用环境", "--base", base, "--public-path",
                             "/tools/", "--sources", PAIR)

                def git(root, *args):
                    subprocess.run(["git", "-C", root, *args], env=self.env, capture_output=True, check=True)

                git(tmp, "clone", str(a), str(b))
                self.run_cli("env", b, "--apply")
                for n, root in enumerate((a, b)):
                    private = root / "services/backend/.env.local"
                    lines = private.read_text("utf8").splitlines()
                    for k, line in enumerate(lines):
                        for key in ("DATABASE_HOST", "DATABASE_NAME", "DATABASE_USERNAME"):
                            if line.startswith(key + "="):
                                lines[k] = f"{key}=infra{n}"
                        if line.startswith("SERVER_PORT="):
                            lines[k] = f"SERVER_PORT=1670{n}"
                        if line == "# DATABASE_PASSWORD=":
                            lines[k] = f"DATABASE_PASSWORD=fixture-secret-{n}#="
                    private.write_text("\n".join(lines) + "\n", "utf8")
                ignore = a / "services/backend/.dockerignore"
                ignore.write_bytes(ignore.read_bytes() + b"\nsite-local-extra\n")
                before = ignore.read_bytes()
                self.run_cli("add", "agent", "--target", a, "--sources", PAIR)
                self.assertEqual(before, ignore.read_bytes())
                git(a, "add", ".")
                git(a, "commit", "-qm", "add agent")
                git(b, "pull", "--ff-only")
                preview = json.loads(self.run_cli("env", b, "--json"))
                self.assertIn("shared", {event["status"] for event in preview["changes"]})
                self.assertFalse((b / "services/agent/.env.local").exists())
                self.assertEqual(preview, json.loads(self.run_cli("env", b, "--apply", "--json")))
                for n, root in enumerate((a, b)):
                    backend, agent = [parse_env((root / f"services/{r}/.env.local").read_text("utf8"))
                                      for r in ("backend", "agent")]
                    for key in ("DATABASE_HOST", "DATABASE_NAME", "DATABASE_USERNAME"):
                        self.assertEqual(agent[key], f"infra{n}")
                    self.assertEqual(agent["DATABASE_PASSWORD"], f"fixture-secret-{n}#=")
                    self.assertEqual(agent["AGENT_BRIDGE_BASE_URL"], f"http://127.0.0.1:1670{n}")
                    self.assertEqual(agent["AGENT_BRIDGE_TOKEN"], backend["AGENT_BRIDGE_TOKEN"])
                    self.assertEqual(backend["AGENT_BRIDGE_ENABLED"], "true")
                    self.assertEqual(backend["AUTH_COOKIE_PATH"], "/tools/api")
                    self.assertEqual(json.loads((root / "project-manifest.json").read_bytes())
                                     ["startup"]["shared_database"], ["backend", "agent"])
