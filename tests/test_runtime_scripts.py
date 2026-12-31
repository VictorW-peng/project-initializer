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

    def test_reverse_stop_skips_external_and_rechecks_conflicts(self):
        self.generate("python-react", ["agent", "algorithm"])
        calls = []
        def status(rec):
            if (rec.role, "stop") in calls and rec.role != "algorithm":
                return dict(state="stopped", source="unknown")
            return dict(state="conflict" if rec.role == "algorithm" else "healthy",
                        source="external" if rec.role == "agent" else "managed")
        with patch.dict(self.app, {"status": status, "invoke": lambda r, a: (calls.append((r.role, a)) or 0, "")}):
            code, _ = self.command("stop")
        self.assertEqual(code, 1)
        self.assertEqual(calls, [("frontend", "stop"), ("backend", "stop"), ("algorithm", "stop")])

    def test_restart_recovers_unhealthy_and_stale_pid(self):
        self.generate("python-service")
        for initial in ((0, "Running (local), PID 321"), (1, "stale PID 321, local")):
            actions = []
            def invoke(rec, action):
                if action == "status":
                    if not actions:
                        return initial
                    return (3, "stopped") if actions[-1] == "stop" else (0, "Running (local), PID 123")
                actions.append(action)
                return 0, ""

            def probe(*_):
                if not actions:
                    return "conflict" if initial[0] == 0 else "stopped"
                return "stopped" if actions[-1] == "stop" else "healthy"

            with self.subTest(initial=initial), patch.dict(self.app, {
                    "invoke": invoke, "probe": probe, "check_or_install": lambda *_: dict(state="ok")}):
                code, result = self.command("restart")
                self.assertEqual(code, 0, result)
                self.assertEqual(actions, ["stop", "start"])
                self.assertEqual(result["services"]["backend"]["pid"], 123)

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
        log = folder / "service.log"
        write_text(log, "x" * 32768 + "partial\nstarted\nBearer bad\nhidden\n"
                   "prompt_tokens=10 token expired\npostgres://user:pass@host/db PASSWORD = bad api-key:bad\n"
                   "access_token=bad refreshToken:bad AGENT_BRIDGE_TOKEN=bad\nsplit hid")
        os.environ["CUSTOM_SECRET"] = "hidden"
        output = io.StringIO()
        def append(_):
            if sleep.call_count > 1:
                raise KeyboardInterrupt
            with log.open("ab") as stream:
                stream.write(b"den\n")
        with contextlib.redirect_stdout(output), patch("time.sleep", side_effect=append) as sleep:
            with self.assertRaises(KeyboardInterrupt):
                self.command_for_logs()
        self.assertEqual(output.getvalue().splitlines(), [
            "[backend] started", "[backend] Bearer [redacted]", "[backend] [redacted]",
            "[backend] prompt_tokens=10 token expired",
            "[backend] postgres://[redacted]@host/db PASSWORD = [redacted] api-key:[redacted]",
            "[backend] access_token=[redacted] refreshToken:[redacted] AGENT_BRIDGE_TOKEN=[redacted]",
            "[backend] split [redacted]",
        ])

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

    def test_linux_probe_timeout_accepts_only_verified_time_wait_and_bindable_port(self):
        import socket
        import struct
        from pathlib import Path
        from tempfile import TemporaryDirectory

        self.generate("python-service")
        rec = self.record("backend")
        port = 15014
        port_hex = f"{port:04X}"
        loopback_v4 = f"{struct.unpack('=I', socket.inet_pton(socket.AF_INET, '127.0.0.1'))[0]:08X}"
        remote_v4 = f"{struct.unpack('=I', socket.inet_pton(socket.AF_INET, '10.0.0.5'))[0]:08X}"
        loopback_v6 = "".join(f"{w:08X}" for w in struct.unpack("=4I", socket.inet_pton(socket.AF_INET6, "::1")))
        any_v6 = "0" * 32
        header = "  sl  local_address rem_address   st tx_queue rx_queue\n"

        class DummyBindSocket:
            def __init__(self, should_fail=False):
                self.should_fail = should_fail

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def setsockopt(self, *args):
                pass

            def bind(self, addr):
                if self.should_fail:
                    raise OSError("address in use")

        with TemporaryDirectory() as tmp:
            proc = Path(tmp)

            def check(tcp_rows, tcp6_rows="", *, bind_fails=False, platform="linux", windows=False):
                if tcp_rows is None:
                    (proc / "tcp").unlink(missing_ok=True)
                else:
                    (proc / "tcp").write_text(header + tcp_rows, encoding="ascii")
                if tcp6_rows is None:
                    (proc / "tcp6").unlink(missing_ok=True)
                else:
                    (proc / "tcp6").write_text(header + tcp6_rows, encoding="ascii")
                with patch.dict(self.app, {"WINDOWS": windows}), \
                        patch("sys.platform", platform), \
                        patch("socket.socket", return_value=DummyBindSocket(bind_fails)):
                    return self.app["linux_time_wait_only"](port, proc)

            # Residual local TIME_WAIT with no listener -> safe stopped.
            self.assertTrue(check(f"   0: {loopback_v4}:{port_hex} {loopback_v4}:C001 06 0:0\n"))
            # Residual client-side loopback TIME_WAIT to port -> safe stopped.
            self.assertTrue(check(f"   0: {loopback_v4}:C001 {loopback_v4}:{port_hex} 06 0:0\n"))
            # IPv6 loopback TIME_WAIT only -> safe stopped.
            self.assertTrue(check("", f"   0: {loopback_v6}:{port_hex} {loopback_v6}:C001 06 0:0\n"))
            # Missing tcp6 (IPv6 disabled) still works when tcp proves TIME_WAIT.
            self.assertTrue(check(f"   0: {loopback_v4}:{port_hex} {loopback_v4}:C001 06 0:0\n", None))
            # Unexplained timeout with NO TIME_WAIT (firewall / WSL ephemeral range) -> MUST stay conflict.
            self.assertFalse(check(""))
            # Active LISTEN in tcp or tcp6 alongside TIME_WAIT -> conflict.
            self.assertFalse(check(
                f"   0: {loopback_v4}:{port_hex} {loopback_v4}:C001 06 0:0\n"
                f"   1: {loopback_v4}:{port_hex} 00000000:0000 0A 0:0\n"))
            self.assertFalse(check(
                f"   0: {loopback_v4}:{port_hex} {loopback_v4}:C001 06 0:0\n",
                f"   0: {any_v6}:{port_hex} {any_v6}:0000 0A 0:0\n"))
            # ESTABLISHED / CLOSE_WAIT on local port -> conflict.
            for state in ("01", "03", "04", "05", "08", "09", "0B"):
                self.assertFalse(check(f"   0: {loopback_v4}:{port_hex} {loopback_v4}:C001 {state} 0:0\n"), state)
            # Non-loopback client TIME_WAIT to remote server using the same port number -> conflict.
            self.assertFalse(check(f"   0: {remote_v4}:C001 {remote_v4}:{port_hex} 06 0:0\n"))
            # Bind fails (e.g. mirrored host listener) -> conflict.
            self.assertFalse(check(f"   0: {loopback_v4}:{port_hex} {loopback_v4}:C001 06 0:0\n", bind_fails=True))
            # Missing /proc/net/tcp or Windows host -> conflict.
            self.assertFalse(check(None))
            self.assertFalse(check(f"   0: {loopback_v4}:{port_hex} {loopback_v4}:C001 06 0:0\n",
                                   platform="win32", windows=True))

        # probe(): connect timeout uses linux_time_wait_only; HTTP response timeout ALWAYS conflicts.
        class ConnectTimeout:
            def __init__(self, *args, **kwargs):
                self.closed = False

            def connect(self):
                raise TimeoutError("connect timed out")

            def close(self):
                self.closed = True

        class ResponseTimeout:
            def __init__(self, *args, **kwargs):
                self.sock = type("S", (), {"settimeout": lambda *a: None})()

            def connect(self):
                pass

            def request(self, *args, **kwargs):
                pass

            def getresponse(self):
                raise TimeoutError("http timed out")

            def close(self):
                pass

        closed_before_check = []
        created = []

        def make_conn(*args, **kwargs):
            conn = ConnectTimeout()
            created.append(conn)
            return conn

        def check_tw(p):
            closed_before_check.append(created[-1].closed)
            return True

        with patch.dict(self.app, {"HTTPConnection": make_conn, "linux_time_wait_only": check_tw}):
            self.assertEqual(self.app["probe"](rec, port), "stopped")
        self.assertEqual(closed_before_check, [True])

        with patch.dict(self.app, {"HTTPConnection": make_conn, "linux_time_wait_only": lambda p: False}):
            self.assertEqual(self.app["probe"](rec, port), "conflict")

        with patch.dict(self.app, {"HTTPConnection": ResponseTimeout,
                                   "linux_time_wait_only": lambda p: self.fail("must not excuse HTTP timeout")}):
            self.assertEqual(self.app["probe"](rec, port), "conflict")

        # stop -> immediate status -> start succeeds when TIME_WAIT-only and service script reports stopped.
        running = {"backend"}

        def fake_probe(r, p):
            return "healthy" if r.role in running else "stopped"

        def fake_invoke(r, action, *args):
            if action == "status":
                return (0, "Ready (local), PID 42, http://127.0.0.1:15014/health") if r.role in running else (3, "Service is not running.")
            if action == "stop":
                running.discard(r.role)
                return 0, "Service stopped."
            if action == "start":
                running.add(r.role)
                return 0, "Ready (local), PID 99, http://127.0.0.1:15014/health"
            return 0, ""

        with patch.dict(self.app, {"HTTPConnection": make_conn, "linux_time_wait_only": lambda p: True,
                                   "invoke": fake_invoke, "check_or_install": lambda *_: dict(state="ok")}):
            running.clear()
            code, res = self.command("status")
            self.assertEqual(code, 0, res)
            self.assertEqual(res["services"]["backend"]["state"], "stopped")
        with patch.dict(self.app, {"probe": fake_probe, "invoke": fake_invoke,
                                   "check_or_install": lambda *_: dict(state="ok")}):
            running.add("backend")
            self.assertEqual(self.command("stop")[0], 0)
            code, res = self.command("start")
            self.assertEqual(code, 0, res)
            self.assertEqual(res["services"]["backend"]["state"], "healthy")
