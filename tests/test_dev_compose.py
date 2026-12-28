"""Development Compose contracts, without running a container or reading private inputs."""
import os
import re
import unittest
from unittest.mock import patch

from project_init import assembly, doctor
from project_init.common import read_json, read_text, write_text
from project_init.plan import project_plan
from project_init.root_assets import render
from test_cli import CommandCase


BACKENDS = (
    ("java", 15011, "APP_ENV", "SERVER_ADDRESS", "SERVER_PORT", "/api/actuator/health/readiness"),
    ("python", 15012, "APP__ENV", "SERVER__HOST", "SERVER__PORT", "/health/readiness"),
)


def service(text, role):
    return re.search(rf"(?m)^  {role}:\n((?:    .*\n?)+)", text)[1]


class DevelopmentComposeTests(CommandCase):
    def test_business_backend_build_and_overrides(self):
        for lang, port, env, host, key, _ in BACKENDS:
            for flat in (True, False):
                with self.subTest(lang=lang, flat=flat):
                    root = self.work / f"{lang}-{flat}"
                    base = lang + ("-backend" if flat else "-react")
                    plan = project_plan(root, "Demo", base, layout="flat" if flat else "monorepo",
                                        ports={"backend": 15200 + port % 100})
                    render(root, plan)
                    dev = read_text(root / "deploy/compose.dev.yaml")
                    prod = read_text(root / "deploy/compose.yaml")
                    context = ".." if flat else "../services/backend"
                    backend = service(dev, "backend")
                    self.assertIn(f"build:\n      context: {context}\n      target: development\n", backend)
                    self.assertIn(f"env_file:\n      - path: {context}/.env.local\n"
                                  f"      - path: {context}/.env.local.local\n        required: false\n", backend)
                    for expected in (f"{env}: local", f'{host}: "0.0.0.0"', f'{key}: "{port}"',
                                     f'"127.0.0.1:{port + 200}:{port}"'):
                        self.assertIn(expected, backend)
                    self.assertNotRegex(backend, r"DATABASE_|TOKEN_SECRET|REDIS_PASSWORD|command:|entrypoint:")
                    self.assertNotIn(".env.local", prod)
                    self.assertNotIn("build:", prod)
                    self.assertIn(f"{env}: production", prod)
                    self.assertIn("${BACKEND_IMAGE}", prod)

    def test_agent_runtime_and_login_owner(self):
        for base in ("java-react", "python-react", "react-frontend"):
            with self.subTest(base=base):
                root = self.work / base
                plan = project_plan(root, "Demo", base, capabilities=["agent"], project_id="demo", public_path="/tools/",
                                    ports={"agent": 15800, "frontend": 15210}, login_mode="xinjing")
                render(root, plan)
                dev = read_text(root / "deploy/compose.dev.yaml")
                agent = service(dev, "agent")
                front = service(dev, "frontend")
                light = base == "react-frontend"
                prefix = "/api/agent" if light else "/api"
                for value in ("target: backend", "path: ../services/agent/.env.local", "APP_ENV: local",
                              'SERVER_PORT: "8000"', 'SERVER_HOST: "0.0.0.0"', '"127.0.0.1:15800:8000"',
                              f'AGENT_API_PREFIX: "{prefix}"', f'AGENT_LIGHT_ENABLED: "{str(light).lower()}"',
                              f"http://127.0.0.1:8000{prefix}/health", 'AGENT_AUTH_MODE: "required"'):
                    self.assertIn(value, agent)
                self.assertIn('AUTH_LOGIN_MODE: "xinjing"', agent if light else service(dev, "backend"))
                self.assertEqual(dev.count("AUTH_LOGIN_MODE:"), 1)
                self.assertIn('AGENT_PROXY_TARGET: "http://agent:8000"', front)
                self.assertIn('PUBLIC_PATH: "/tools/"', front)
                self.assertIn("APP_ENV: production", front)
                self.assertIn('"127.0.0.1:15210:15010"', front)
                self.assertNotIn("env_file:", front)
                if light:
                    self.assertIn('API_PROXY_TARGET: "http://agent:8000"', front)
                    self.assertNotIn("AGENT_BRIDGE_BASE_URL", dev)
                else:
                    self.assertIn("${AGENT_BRIDGE_BASE_URL:?", agent)
                    self.assertIn('AGENT_BRIDGE_COOKIE_NAME: "app_session_demo-backend_local"', agent)
                    self.assertEqual(dev.count("${AGENT_BRIDGE_TOKEN:?"), 2)

    def test_development_preflight_without_upstream(self):
        plan = project_plan(self.root, "Demo", "java-react")
        render(self.root, plan)
        part = plan["components"]["backend"]
        dst = self.root / part["dir"]
        entry = "deploy/development/container.sh"

        def inspect():
            report = doctor.Report()
            doctor.inspect_development_backend(self.root, part, report)
            return report

        write_text(dst / "Dockerfile", "# FROM base AS development\nFROM base AS runtime\n")
        self.assertIn("开发 Compose 不可用", "".join(inspect().warnings))
        write_text(dst / "Dockerfile", f"FROM base AS development\nCOPY {entry} ./container.sh\n")
        write_text(dst / ".dockerignore", "**\n")
        self.assertIn(".dockerignore", "".join(inspect().errors))
        write_text(dst / ".dockerignore", f"**\n!{entry}\n")
        self.assertIn(entry, "".join(inspect().errors))
        write_text(dst / entry, "#!/bin/sh\n")
        self.assertEqual(inspect(), doctor.Report())
        for statement in ("WORKDIR /tmp\nCOPY " + entry + " ./container.sh", f"RUN echo COPY {entry} ./container.sh",
                          f"COPY {entry} scripts/", f"COPY {entry} ./container.sh/"):
            with self.subTest(statement=statement):
                write_text(dst / "Dockerfile", f"FROM base AS development\n{statement}\n")
                self.assertIn(entry, "".join(inspect().errors))
        write_text(dst / "Dockerfile", f"FROM base AS development\n  copy {entry} /app/container.sh\n")
        self.assertEqual(inspect(), doctor.Report())
        compose = self.root / "deploy/compose.dev.yaml"
        original = read_text(compose)
        for before, after in (("target: development", "target: runtime"), (".env.local.local", ".env.local")):
            write_text(compose, original.replace(before, after))
            self.assertIn("compose.dev.yaml", "".join(inspect().errors))

    @unittest.skipUnless(os.getenv("PROJECT_INIT_DEVELOPMENT_SOURCES"), "需要公开开发阶段来源")
    def test_development_entry_required_at_creation_and_doctor(self):
        export = assembly.export_component
        entry = "deploy/development/container.sh"
        for lang, destination in (("java", "./container.sh"), ("python", "scripts/")):
            options = ("--name", "Demo", "--base", lang + "-backend", "--no-commit",
                       "--source-mode", "local", "--sources", os.environ["PROJECT_INIT_DEVELOPMENT_SOURCES"])
            root = self.work / lang
            self.cli("new", root, *options)
            docker = root / "services/backend/Dockerfile"
            recipe = read_text(docker)
            copy = f"COPY {entry} {destination}"
            self.assertIn(copy, recipe)
            for case, damaged in (
                ("comment", recipe.replace(copy, "# " + copy)),
                ("runtime", recipe.replace(copy, "") + f"\n{copy}\n"),
                ("wrong-target", recipe.replace(copy, f"COPY {entry} wrong/")),
            ):
                with self.subTest(lang=lang, case=case, command="doctor"):
                    write_text(docker, damaged)
                    self.assertIn(entry, self.cli("doctor", root, ok=False))

                def broken_export(staging, *args, **kwargs):
                    export(staging, *args, **kwargs)
                    write_text(staging / "services/backend/Dockerfile", damaged)

                with self.subTest(lang=lang, case=case, command="new"), patch.object(
                        assembly, "export_component", side_effect=broken_export):
                    target = self.work / f"{lang}-{case}"
                    self.assertIn(entry, self.cli("new", target, *options, ok=False))
                    self.assertFalse(target.exists())

    @unittest.skipUnless(os.getenv("PROJECT_INIT_DEVELOPMENT_SOURCES"), "需要配套公开开发阶段来源")
    def test_exported_build_context_and_doctor(self):
        for lang, port, _, _, _, probe in BACKENDS:
            with self.subTest(lang=lang):
                root = self.work / lang
                self.cli("new", root, "--name", "Demo", "--base", lang + "-react", "--public-path", "/tools/",
                         "--capabilities", "agent", "--login-mode", "xinjing", "--port", f"backend={port + 200}",
                         "--sources", os.environ["PROJECT_INIT_DEVELOPMENT_SOURCES"], "--source-mode", "local", "--no-commit")
                backend = root / "services/backend"
                docker = backend / "Dockerfile"
                recipe = read_text(docker)
                self.assertIn("FROM base AS development", recipe)
                self.assertIn(probe, recipe)
                self.assertIn(str(port), recipe)
                self.assertNotIn(str(port + 200), recipe)
                self.assertFalse((backend / ".env.local.local").exists())
                for role in ("backend", "agent", "frontend"):
                    folder = root / "services" / role
                    ignore = read_text(folder / ".dockerignore")
                    self.assertTrue(ignore.startswith("**"))
                    for sources in re.findall(r"(?m)^COPY (?!--)(.+?) \S+$", read_text(folder / "Dockerfile")):
                        for source in sources.split():
                            self.assertTrue(list(folder.glob(source)), (role, source))
                self.assertIn("!deploy/development/container.sh", read_text(backend / ".dockerignore"))
                front = read_text(root / "services/frontend/Dockerfile")
                self.assertIn("$(cat dist/PUBLIC_PATH)runtime-config.json", front)
                config = read_json(root / "deploy/runtime-config.dev.json")
                self.assertEqual(config["app"]["env"], "production")
                self.assertEqual(config["permissions"]["localDefaults"], [])
                self.assertTrue(config["auth"]["localLoginEnabled"])
                key = "DATABASE_PASSWORD" if lang == "java" else "DATABASE__URL"
                write_text(backend / ".env.local.local", f"{key}=fixture-only\n")
                report = self.cli("doctor", root)
                self.assertNotIn("fixture-only", report)
                self.assertNotIn("开发 Compose 不可用", report)
                write_text(docker, recipe.replace("FROM base AS development", "# FROM base AS development"))
                self.assertIn("开发 Compose 不可用", self.cli("doctor", root))
