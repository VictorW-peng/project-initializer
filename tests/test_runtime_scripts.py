"""Run generated wrappers against local stand-ins on each native platform."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import shutil
import socket
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from project_init.common import write_text
from project_init.plan import project_plan
from project_init.root_assets import render

WINDOWS = os.name == "nt"
SHELL = shutil.which("powershell.exe" if WINDOWS else "bash")
SUFFIX = "ps1" if WINDOWS else "sh"
SELECT = "-Services" if WINDOWS else "--services"


@unittest.skipUnless(SHELL, "PowerShell or Bash required")
class ScriptTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "业务 demo"
        self.plan = project_plan(self.root, "Demo", "python-react", ["agent", "algorithm", "mcp"],
                                 public_path="/reports")
        render(self.root, self.plan)

    def invoke(self, command, *args, ok=True, **options):
        argv = [SHELL]
        if WINDOWS:
            argv += ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File"]
        script = self.root / "scripts" / f"{command}.{SUFFIX}"
        result = subprocess.run([*argv, script, *args], cwd=self.root.parent, capture_output=True, timeout=20,
                                encoding="utf8", errors="replace", env=dict(os.environ, **options))
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode == 0, ok, output)
        return output

    def native(self, role, action, ps, sh):
        folder = self.root / self.plan["components"][role]["dir"]
        if WINDOWS:
            write_text(folder / "windows" / f"{action}.ps1", ps)
        else:
            write_text(folder / f"{action}.sh", sh)

    def test_selection_order_and_interrupt(self):
        roles = ["mcp", "algorithm", "backend", "agent", "frontend"]
        for role in roles:
            for action in ("start", "stop", "install"):
                self.native(role, action,
                            f'param($Environment, $Mode)\nWrite-Output "mock-{role} $Environment$Mode"\n'
                            f'if ($env:FAIL_ROLE -eq "{role}") {{ exit 2 }}',
                            f'echo "mock-{role} $1"\nif [[ $FAIL_ROLE == "{role}" ]]; then exit 2; fi\n')
        for action, order in (("start", roles), ("stop", roles[::-1])):
            result = self.invoke("dev", action)
            self.assertEqual([line.split()[0][5:] for line in result.splitlines() if line.startswith("mock-")], order)
        out = self.invoke("dev", "start", "test", SELECT, "frontend,backend")
        self.assertLess(out.index("mock-backend test"), out.index("mock-frontend test"))
        self.assertNotIn("mock-agent", out)
        self.assertIn("mock-algorithm http", self.invoke("install", SELECT, "algorithm"))
        for command, args in (("install", []), ("dev", ["start"])):
            out = self.invoke(command, *args, ok=False, FAIL_ROLE="backend")
            self.assertIn("mock-backend", out)
            self.assertNotIn("mock-agent", out)
            self.assertIn("Completed:", out)
            self.assertIn("Remaining:", out)
        for selection in ("", "backend,unknown", "backend,backend", "backend,"):
            self.assertNotIn("mock-", self.invoke("dev", "start", SELECT, selection, ok=False))
        self.assertNotIn("mock-", self.invoke("dev", "start", "production", ok=False))

    def test_flat_checks_are_read_only(self):
        self.plan = project_plan(self.root, "Demo", "none", ["agent"], layout="flat")
        render(self.root, self.plan)
        for action in ("install", "start", "stop"):
            self.native("agent", action, "Write-Output 'native-called'", "echo native-called\n")
        write_text(self.root / ".env.local", "OPENAI_API_KEY=test-private-value\n")
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        out = self.invoke("check", SELECT, "agent", ok=False, OPENAI_MODEL="")
        self.assertNotIn("test-private-value", out)
        self.assertNotIn("native-called", out)
        self.assertIn("uv.lock", out)
        self.assertIn("OPENAI_MODEL", out)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.assertIn("native-called", self.invoke("install", SELECT, "agent"))
        self.assertNotIn("native-called", self.invoke("install", SELECT, "frontend", ok=False))

    @unittest.skipUnless(WINDOWS or shutil.which("curl"), "curl required for Bash HTTP probes")
    def test_status_distinguishes_http_from_process_ownership(self):
        requests = []

        class Probe(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                self.send_response(200 if self.path == "/reports/runtime-config.json" else 503)
                self.end_headers()

            def log_message(self, *args):
                pass

        servers = [HTTPServer(("127.0.0.1", 0), Probe) for _ in range(2)]
        for server in servers:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(server.server_close)
            self.addCleanup(thread.join)
            self.addCleanup(server.shutdown)
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1", 0))
            ports = [s.server_port for s in servers] + [reserved.getsockname()[1]]
            for role, port in zip(("frontend", "backend", "algorithm"), ports):
                self.plan["components"][role]["ports"]["http"] = port
                (self.root / self.plan["components"][role]["dir"]).mkdir(parents=True, exist_ok=True)
            self.native("agent", "status", "Write-Output Stopped", "echo Stopped\n")
            render(self.root, self.plan)
            out = self.invoke("dev", "status", SELECT, "frontend,backend,agent,algorithm")
            self.assertIn(f"frontend {ports[0]} Accessible", out)
            self.assertIn(f"backend {ports[1]} Not ready", out)
            self.assertIn(f"algorithm {ports[2]} Unknown", out)
            self.assertIn("agent 15016 Stopped", out)
            self.assertEqual(requests, ["/health/readiness", "/reports/runtime-config.json"])

    def test_unified_service_entrypoint_auto_detection(self):
        for entry in ("service", "dev"):
            with self.subTest(entry=entry):
                self.plan = project_plan(self.root, "Demo", "none", ["agent"], layout="flat")
                render(self.root, self.plan)
                for old in ("service.ps1", "service.sh", "dev.ps1", "dev.sh"):
                    path = self.root / old
                    if path.exists():
                        path.unlink()
                if WINDOWS:
                    write_text(
                        self.root / f"{entry}.ps1",
                        "param($Action, $Env)\n"
                        "if ($Action -eq 'status') { exit 3 }\n"
                        f"Write-Output \"{entry}-$Action $Env\"\n",
                    )
                else:
                    write_text(
                        self.root / f"{entry}.sh",
                        "#!/usr/bin/env bash\n"
                        "if [[ $1 == status ]]; then exit 3; fi\n"
                        f"echo \"{entry}-$1 $2\"\n",
                    )
                write_text(self.root / ".env.example", "SERVER_PORT=15016\n")
                write_text(self.root / "pyproject.toml", "[project]\nname='demo'\n")
                write_text(self.root / "uv.lock", "version = 1\n")
                self.assertIn(f"{entry}-install", self.invoke("install", SELECT, "agent"))
                self.assertIn(f"{entry}-start test", self.invoke("dev", "start", "test", SELECT, "agent"))
                self.assertIn(f"{entry}-stop", self.invoke("dev", "stop", SELECT, "agent"))
                self.assertIn("agent 15016 Stopped", self.invoke("dev", "status", SELECT, "agent"))
