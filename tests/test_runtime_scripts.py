"""Generated runtime ownership, dependency ordering and stream isolation."""
import contextlib
import io
import os
from unittest.mock import patch

from project_init.common import write_text
from test_startup_scripts import ScriptFixture, setting


class RuntimeTests(ScriptFixture):
    def test_managed_process_requires_both_verified_status_and_health(self):
        self.generate("python-service")
        rec = self.record("backend")
        for code, output, health, source, state in (
            (0, "Running (local), PID 321, healthy: http://127.0.0.1:15014/health", "healthy", "managed", "healthy"),
            (0, "Service ready: PID 321, local, http://127.0.0.1:15014/health", "healthy", "managed", "healthy"),
            (0, "Running (test), PID 321", "healthy", "external", "conflict"),
            (1, "stale PID 321, local", "stopped", "unknown", "conflict"),
            (3, "Service is not running.", "healthy", "external", "healthy"),
            (0, "Windows service is stopped.", "stopped", "unknown", "stopped"),
            (0, "Running (local), PID 321", "conflict", "managed", "conflict"),
        ):
            with self.subTest(output=output), patch.dict(self.app, {
                    "invoke": lambda *_: (code, output), "probe": lambda *_: health}):
                result = self.app["status"](rec)
                self.assertEqual(result["state"], state)
                if state != "conflict":
                    self.assertEqual(result["source"], source)

    def test_reverse_stop_skips_external_and_failed_identity(self):
        self.generate("python-react", ["agent", "algorithm"])
        calls = []
        def status(rec):
            return dict(state="conflict" if rec.role == "algorithm" else "healthy",
                        source="external" if rec.role == "agent" else "managed")
        with patch.dict(self.app, {"status": status, "invoke": lambda r, a: (calls.append((r.role, a)) or 0, "")}):
            code, _ = self.command("stop")
        self.assertEqual(code, 1)
        self.assertEqual(calls, [("frontend", "stop"), ("backend", "stop")])

    def test_failed_backend_blocks_dependent_but_preserves_independent(self):
        self.generate("python-react", ["agent", "algorithm"])
        calls = []
        running = set()
        def status(rec):
            return dict(state="healthy" if rec.role in running else "stopped", source="managed")
        def invoke(rec, action, *args):
            calls.append((rec.role, action))
            if action == "start":
                running.add(rec.role)
            return int(rec.role == "backend" and action == "prepare"), ""
        with patch.dict(self.app, {"status": status, "invoke": invoke,
                                   "check_or_install": lambda *_: dict(state="ok")}):
            code, result = self.command("start")
            self.assertEqual(code, 1)
            self.assertEqual(running, {"algorithm"})
            for role in ("agent", "frontend"):
                self.assertEqual(result["services"][role]["state"], "blocked")
            self.assertEqual(calls, [("algorithm", "start"), ("backend", "prepare")])
            calls.clear()
            self.command("start", "agent")
            self.assertEqual(calls, [("backend", "prepare")])

    def test_logs_are_role_scoped_and_redacted(self):
        self.generate("python-service", inputs={"backend": [setting("CUSTOM_SECRET")]})
        folder = self.folders["backend"] / ".runtime"
        if os.name == "nt":
            folder /= "windows"
        write_text(folder / "service.log", "started\nBearer bad\nhidden\n")
        os.environ["CUSTOM_SECRET"] = "hidden"
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch("time.sleep", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.command_for_logs()
        self.assertIn("[backend] started", output.getvalue())
        self.assertNotRegex(output.getvalue(), "hidden|bad")

    def command_for_logs(self):
        self.app["logs"]({"backend": self.record("backend")})

    def test_shared_peer_conflict_stops_even_a_scoped_start(self):
        self.generate("python-react", ["agent"])
        for role in ("backend", "agent"):
            write_text(self.folders[role] / ".env.local", "DATABASE_USERNAME=" + role + "\n")
        with patch.dict(self.app, {"status": lambda *_: dict(state="stopped", source="unknown"),
                                   "invoke": lambda *_: self.fail("must not install, prepare or start")}):
            code, result = self.command("start", "backend")
        self.assertEqual(code, 1)
        self.assertEqual(result["services"]["backend"]["state"], "conflict")
