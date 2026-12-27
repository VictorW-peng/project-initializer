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
from unittest.mock import patch

from project_init.common import write_text
from project_init.plan import project_plan
from project_init.root_assets import render

WINDOWS = os.name == "nt"
SHELL = shutil.which("powershell.exe" if WINDOWS else "bash")
SUFFIX = "ps1" if WINDOWS else "sh"
BASH = os.environ.get("TEST_BASH") if WINDOWS else SHELL
SELECT = "-Services" if WINDOWS else "--services"


@unittest.skipUnless(SHELL, "PowerShell or Bash required")
class ScriptTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "业务 demo"
        self.plan = project_plan(self.root, "Demo", "python-react", ["agent", "algorithm"],
                                 public_path="/reports")
        render(self.root, self.plan)

    def invoke(self, command, *args, ok=True, shell=SHELL, **options):
        argv = [shell]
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

    @patch.dict(os.environ, {"AGENT_ID": "fixture-agent"})
    def test_selection_order_and_interrupt(self):
        roles = ["algorithm", "backend", "agent", "frontend"]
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

    @unittest.skipUnless(WINDOWS, "Windows PowerShell required")
    def test_windows_java_react_first_check(self):
        render(self.root, project_plan(self.root, "Demo", "java-react"))
        tools = self.root.parent / "tools"
        # Test-Component should only look up these commands, never execute them.
        for tool in ("node.exe", "npm.cmd", "mvn.cmd", "java.exe", "javac.exe"):
            write_text(tools / tool, "")
        required = {
            "backend": (".env.local", "pom.xml"),
            "frontend": (".env.local", "package.json", "package-lock.json", ".npmrc"),
        }
        for role, names in required.items():
            for name in names:
                value = "TOKEN_SECRET=fixture-only-value\n" if name == ".env.local" else ""
                write_text(self.root / "services" / role / name, value)

        def check(shell, ok=True):
            out = self.invoke("check", SELECT, "backend,frontend", shell=shell, ok=ok, PATH=str(tools))
            self.assertNotIn("fixture-only-value", out)
            return out

        legacy = ("windows/install.ps1", "windows/start.ps1", "windows/stop.ps1")
        for entries in (("service.ps1",), legacy):
            for role in required:
                folder = self.root / "services" / role
                (folder / "service.ps1").unlink(missing_ok=True)
                for entry in entries:
                    write_text(folder / entry, "throw 'unexpected execution'")
            for shell in filter(None, (SHELL, shutil.which("pwsh.exe"))):
                with self.subTest(shell=shell, entries=entries):
                    out = check(shell)
                    self.assertEqual(out.count("[OK] Required files and commands present"), 2)
                    self.assertIn("[WARN] Dependencies missing.", out)
                    self.assertIn("[NOT CHECKED] Maven dependencies.", out)
                    for role, names in required.items():
                        for name in (legacy if entries == legacy else names):
                            with self.subTest(role=role, missing=name):
                                path = self.root / "services" / role / name
                                original = path.read_bytes()
                                path.unlink()
                                try:
                                    lines = check(shell, ok=False).splitlines()
                                    failures = [line for line in lines if line.startswith("[FAIL]")]
                                    expected = f"[FAIL] {role} - Restore required files or tools: {name}"
                                    self.assertEqual(failures, [expected])
                                finally:
                                    path.write_bytes(original)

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

    def _python_settings(self, check):
        folder = self.root / self.plan["components"]["backend"]["dir"]
        for name in ("service.ps1", "service.sh", "pyproject.toml", "uv.lock"):
            write_text(folder / name, "")
        for base, override, warning in (("replace-me", "fixture-only-value", False),
                                        ("fixture-only-value", "", True)):
            with self.subTest(warning=warning):
                write_text(folder / ".env.local", f"DATABASE__URL={base}\n")
                write_text(folder / ".env.local.local", f"DATABASE__URL={override}\n")
                out = check()
                self.assertNotIn("fixture-only-value", out)
                self.assertEqual("DATABASE__URL" in out, warning)

    @unittest.skipUnless(WINDOWS, "Windows PowerShell required")
    def test_windows_python_private_settings(self):
        tools = self.root.parent / "tools"
        for name in ("uv.exe", "python.exe"):
            write_text(tools / name, "")
        with patch.dict(os.environ):
            os.environ.pop("DATABASE__URL", None)
            for shell in filter(None, (SHELL, shutil.which("pwsh.exe"))):
                with self.subTest(shell=shell):
                    self._python_settings(lambda: self.invoke("check", SELECT, "backend", shell=shell, PATH=str(tools)))

    @unittest.skipUnless(BASH, "Bash required (set TEST_BASH on Windows)")
    def test_bash_python_private_settings(self):
        self._python_settings(lambda: self._bash("-c", "unset DATABASE__URL; command() { return 0; }; "
                                                "source scripts/dev.sh check --services backend"))

    def _check_stopped(self, suffix, invoke):
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1", 0))
            port = reserved.getsockname()[1]
            front = self.plan["components"]["frontend"]
            front["ports"]["http"] = port
            render(self.root, self.plan)
            entry = self.root / front["dir"] / f"service.{suffix}"
            line = ("Write-Output 'Windows service is stopped.'" if suffix == "ps1"
                    else "echo 'Service is stopped.'")
            for tail, expected in (("", "Stopped"), ("exit 0", "Stopped"), ("exit 1", "Unknown"),
                                   ("echo extra", "Unknown")):
                with self.subTest(suffix=suffix, tail=tail):
                    write_text(entry, f"{line}\n{tail}\n")
                    self.assertIn(f"frontend {port} {expected}", invoke())

    @unittest.skipUnless(WINDOWS, "Windows PowerShell required")
    def test_windows_native_stopped(self):
        self._check_stopped("ps1", lambda: self.invoke("dev", "status", SELECT, "frontend"))

    def _bash(self, *args):
        result = subprocess.run([BASH, "--noprofile", "--norc", *args], cwd=self.root,
                                capture_output=True, timeout=20, encoding="utf8", errors="replace")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout + result.stderr

    @unittest.skipUnless(BASH, "Bash required (set TEST_BASH on Windows)")
    def test_bash_native_stopped(self):
        self._check_stopped("sh", lambda: self._bash("scripts/dev.sh", "status", "--services", "frontend"))

    @unittest.skipUnless(BASH, "Bash required (set TEST_BASH on Windows)")
    def test_bash_react_receipt_and_required_tools(self):
        folder = self.root / self.plan["components"]["frontend"]["dir"]
        for name in ("service.sh", ".env.local", "package.json", "package-lock.json", ".npmrc",
                     "node_modules/.linux-dependencies"):
            write_text(folder / name, "")
        # Record tool lookups without requiring Linux utilities on the test host.
        out = self._bash("-c", 'command() { echo "lookup $2" >&2; return 0; }; '
                               'source scripts/dev.sh check --services frontend')
        self.assertIn("[OK] frontend dependency files present", out)
        for tool in ("flock", "curl"):
            self.assertIn(f"lookup {tool}", out)

    @patch.dict(os.environ, {"AGENT_ID": "fixture-app", "AGENT_BRIDGE_TOKEN": "fixture-only-token",
                             "AGENT_AUTH_MODE": "development", "AGENT_BRIDGE_ENABLED": "false"})
    def test_scoped_agent_start_environment(self):
        expected = ["backend fixture-app true", "agent fixture-app required true http://127.0.0.1:15012 app_session_demo-backend_test",
                    "frontend development false"]
        for role, keys in (("backend", "AGENT_BRIDGE_APP_ID AGENT_BRIDGE_ENABLED"),
                           ("agent", "AGENT_ID AGENT_AUTH_MODE AGENT_BRIDGE_ENABLED AGENT_BRIDGE_BASE_URL AGENT_BRIDGE_COOKIE_NAME"),
                           ("frontend", "AGENT_AUTH_MODE AGENT_BRIDGE_ENABLED")):
            dst = self.root / self.plan["components"][role]["dir"]
            ps = " ".join("$env:" + key for key in keys.split())
            sh = " ".join("$" + key for key in keys.split())
            write_text(dst / "service.ps1", f'Write-Output "{role} {ps}"\n')
            write_text(dst / "service.sh", f'echo "{role} {sh}"\n')
        runs = []
        if WINDOWS:
            for shell in filter(None, (SHELL, shutil.which("pwsh.exe"))):
                runs.append(self.invoke("dev", "start", "test", SELECT, "backend,agent,frontend", shell=shell))
        if BASH:
            runs.append(self._bash("scripts/dev.sh", "start", "test", "--services", "backend,agent,frontend"))
        if not runs:
            self.skipTest("Requires PowerShell or Bash")
        for out in runs:
            for line in expected:
                self.assertIn(line, out)
            self.assertNotIn("fixture-only-token", out)

    @patch.dict(os.environ, {"AGENT_ID": "fixture-app", "AGENT_BRIDGE_ENABLED": "false",
                             "AGENT_LIGHT_ENABLED": "false", "AGENT_BRIDGE_TOKEN": "fixture-private"})
    def test_light_environment(self):
        plan = project_plan(self.root, "Demo", "react-frontend", ["agent"], public_path="/tools/",
                            ports={"frontend": 15210, "agent": 15216})
        render(self.root, plan)
        folder = self.root / "services/agent"
        keys = ("AGENT_ID", "AGENT_LIGHT_ENABLED", "AGENT_AUTH_MODE", "AGENT_BRIDGE_ENABLED", "AGENT_API_PREFIX",
                "SERVER_PORT", "AUTH__COOKIE_PATH", "AUTH__WEB_ORIGINS", "AGENT_BRIDGE_TOKEN")
        write_text(folder / "service.ps1", 'Write-Output "' + " ".join("$env:" + key for key in keys) + '"\n')
        write_text(folder / "service.sh", 'echo "' + " ".join("$" + key for key in keys) + '"\n')
        outputs = []
        if WINDOWS:
            for shell in filter(None, (SHELL, shutil.which("pwsh.exe"))):
                outputs.append(self.invoke("dev", "start", "test", SELECT, "agent", shell=shell))
                self.assertIn("AGENT_BRIDGE_ENABLED", self.invoke("dev", "start", "test", SELECT, "agent", shell=shell,
                                                                AGENT_BRIDGE_ENABLED="true", ok=False))
        if BASH:
            outputs.append(self._bash("scripts/dev.sh", "start", "test", "--services", "agent"))
        with patch.dict(os.environ, POSTGRESQL_DATABASE_URL="fixture-private", OPENAI_API_KEY="fixture-private"):
            frontend = self.root / "services/frontend"
            write_text(frontend / "service.ps1", 'Write-Output "frontend $env:POSTGRESQL_DATABASE_URL $env:AGENT_BRIDGE_TOKEN $env:OPENAI_API_KEY"')
            write_text(frontend / "service.sh", 'echo "frontend $POSTGRESQL_DATABASE_URL $AGENT_BRIDGE_TOKEN $OPENAI_API_KEY"')
            if WINDOWS:
                for shell in filter(None, (SHELL, shutil.which("pwsh.exe"))):
                    self.assertNotIn("fixture-private", self.invoke("dev", "start", "test", SELECT, "frontend", shell=shell))
            if BASH:
                self.assertNotIn("fixture-private", self._bash("scripts/dev.sh", "start", "test", "--services", "frontend"))
        for output in outputs:
            self.assertIn("fixture-app true required false /api/agent 15216 /tools/api "
                          "http://127.0.0.1:15210,http://localhost:15210", output)
            self.assertNotIn("fixture-private", output)

    @patch.dict(os.environ, AGENT_ID="fixture-app", AGENT_BRIDGE_ENABLED="false", XJ_ENTRY_ENABLED="false",
                XJ_SUPPLEMENT="fixture-private", XJ_KID="fixture-private", XJ_LOCAL_MEMBER_IDS="fixture-private", XJ_FIRST_VISIT="base_role",
                XJ_BASE_ROLE_KEY="", XJ_PUBLIC_KEY_FILE="", XJ_RESOURCE_CODE="", XJ_AUDIENCE="")
    def test_xinjing_isolation(self):
        tools = self.root.parent / "tools"
        write_text(tools / "uv.exe", "")
        for base, owner in (("python-react", "backend"), ("react-frontend", "agent")):
            plan = project_plan(self.root, "Demo", base, ["agent"], login_mode="xinjing")
            render(self.root, plan)
            roles = ",".join(plan["components"])
            for role, part in plan["components"].items():
                folder = self.root / part["dir"]
                for name in ("pyproject.toml", "uv.lock", ".env.example" if role == "agent" else ".env.local"):
                    write_text(folder / name, "")
                keys = ("AUTH_LOGIN_MODE", "XJ_ENTRY_ENABLED", "XJ_KID", "XJ_LOCAL_MEMBER_IDS", "XJ_FIRST_VISIT", "XJ_SUPPLEMENT")
                if role == owner:
                    ps = 'if ($env:XJ_KID -and $env:XJ_LOCAL_MEMBER_IDS) { echo "$env:AUTH_LOGIN_MODE $env:XJ_ENTRY_ENABLED $env:XJ_FIRST_VISIT" }'
                    sh = '[[ -n $XJ_KID && -n $XJ_LOCAL_MEMBER_IDS ]] && echo "$AUTH_LOGIN_MODE $XJ_ENTRY_ENABLED $XJ_FIRST_VISIT"'
                else:
                    ps = "if (" + " -or ".join("$env:" + k for k in keys) + ") { throw 'leaked' }"
                    sh = "test -z \"" + "".join("${" + k + "-}" for k in keys) + "\""
                write_text(folder / "service.ps1", ps + "\n")
                write_text(folder / "service.sh", sh + "\n")
            outputs = []
            if WINDOWS:
                for shell in filter(None, (SHELL, shutil.which("pwsh.exe"))):
                    outputs.append((self.invoke("dev", "start", "test", SELECT, roles, shell=shell),
                                    self.invoke("check", SELECT, owner, shell=shell,
                                                PATH=str(tools) + os.pathsep + os.environ["PATH"])))
            if BASH:
                outputs.append((self._bash("scripts/dev.sh", "start", "test", "--services", roles),
                                self._bash("-c", f"command() {{ return 0; }}; source scripts/dev.sh check --services {owner}")))
            for started, checked in outputs:
                self.assertIn("xinjing false base_role", started)
                self.assertNotIn("fixture-private", started + checked)
                self.assertIn("XJ_BASE_ROLE_KEY", started)
                self.assertIn("XJ_BASE_ROLE_KEY", checked)
                self.assertNotIn("XJ_PUBLIC_KEY_FILE", checked)

    @patch.dict(os.environ, AGENT_ID="fixture-app", AGENT_BRIDGE_ENABLED="false")
    def test_default_login_isolation(self):
        for key in tuple(os.environ):
            if key == "AUTH_LOGIN_MODE" or key.startswith("XJ_"):
                del os.environ[key]
        for base in ("react-frontend", "java-react"):
            plan = project_plan(self.root, "Demo", base, ["agent"])
            render(self.root, plan)
            roles = ",".join(plan["components"])
            for part in plan["components"].values():
                folder = self.root / part["dir"]
                write_text(folder / "service.ps1",
                           "if ($env:AUTH_LOGIN_MODE -or (Get-ChildItem Env:XJ_*)) { throw 'unexpected login' }")
                write_text(folder / "service.sh",
                           'test -z "${AUTH_LOGIN_MODE-}${!XJ_*}" || exit 1')
            for inherited in ({"XJ_FIRST_VISIT": "pending"},
                              {"AUTH_LOGIN_MODE": "xinjing", "XJ_FIRST_VISIT": "pending",
                               "XJ_ENTRY_ENABLED": "false", "XJ_SUPPLEMENT": "sentinel"}):
                with self.subTest(base=base, keys=list(inherited)), patch.dict(os.environ, inherited):
                    if WINDOWS:
                        for shell in filter(None, (SHELL, shutil.which("pwsh.exe"))):
                            self.invoke("dev", "start", "test", SELECT, roles, shell=shell)
                    if BASH:
                        self._bash("scripts/dev.sh", "start", "test", "--services", roles)

    def test_bridge_check(self):
        tools = self.root.parent / "tools"
        write_text(tools / "uv.exe", "")
        for role in ("backend", "agent", "algorithm"):
            folder = self.root / self.plan["components"][role]["dir"]
            for name in ("service.ps1", "service.sh", "pyproject.toml", "uv.lock",
                         ".env.example" if role == "agent" else ".env.local"):
                write_text(folder / name, "")

        def runs():
            roles = "backend,agent,algorithm" if enabled else "backend,algorithm"
            if WINDOWS:
                for shell in filter(None, (SHELL, shutil.which("pwsh.exe"))):
                    yield self.invoke("check", SELECT, roles, shell=shell,
                                      PATH=str(tools) + os.pathsep + os.environ["PATH"])
            if BASH:
                yield self._bash("-c", 'command() { return 0; }; '
                                 f'source scripts/dev.sh check --services {roles}')

        for enabled in (True, False):
            if not enabled:
                render(self.root, project_plan(self.root, "Demo", "python-react", ["algorithm"]))
            for token in ("  ", "fixture-only-token"):
                with patch.dict(os.environ, AGENT_ID="fixture-only-id" if token.isspace() else "",
                                AGENT_BRIDGE_TOKEN=token):
                    for output in runs():
                        with self.subTest(enabled=enabled, missing_token=token.isspace()):
                            self.assertNotIn("fixture-only", output)
                            self.assertEqual(output.count("AGENT_ID"), 2 if enabled and not token.isspace() else 0)
                            self.assertEqual(output.count("AGENT_BRIDGE_TOKEN"), 2 if enabled and token.isspace() else 0)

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
