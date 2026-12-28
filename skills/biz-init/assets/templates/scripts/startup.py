"""Project-local startup helper. Only generated projects execute this file."""
import sys

if sys.version_info[:2] != (3, 13):
    print("Python 3.13.x required. Use py -3.13 or python3.13.", file=sys.stderr)
    raise SystemExit(2)

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

from startup_contract import MODEL, load

ROOT = Path(__file__).resolve().parent.parent
PLAN = {}  # @PLAN@
WINDOWS = os.name == "nt"
TOOLS = {"PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "COMSPEC", "WINDIR", "PROGRAMFILES",
         "PROGRAMFILES(X86)", "PROGRAMDATA", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "TMPDIR",
         "HOME", "USER", "USERNAME", "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "LANG", "LC_ALL", "TERM",
         "JAVA_HOME", "M2_HOME", "MAVEN_HOME", "UV_BIN", "UV_CACHE_DIR", "SERVICE_VENV", "PSMODULEPATH"}


class ProtocolError(ValueError):
    pass


def safe(path):
    for item in [*path.relative_to(ROOT).parents, path.relative_to(ROOT)]:
        node = ROOT / item
        if node.is_symlink() or node.is_junction():
            raise ValueError("unsafe link in project")
    return path


def settings(path):
    if not safe(path).exists():
        return {}
    result = {}
    for row in path.read_text("utf-8-sig").splitlines():
        row = row.strip()
        if not row or row.startswith("#"):
            continue
        key, sep, value = row.removeprefix("export ").partition("=")
        key, value = key.strip(), value.strip()
        if not sep or not re.fullmatch(r"[A-Z_][A-Z0-9_]*", key) or key in result:
            raise ValueError(f"{path.name} invalid or duplicate assignment")
        if value.startswith(("'", '"')):
            if len(value) < 2 or value[-1] != value[0]:
                raise ValueError(f"{path.name} invalid quoting")
            value = value[1:-1]
        result[key] = value
    return result


def tools_env():
    return {**{k: v for k, v in os.environ.items() if k.upper() in TOOLS},
            "PYTHONDONTWRITEBYTECODE": "1", "UV_PYTHON_DOWNLOADS": "never"}


def matches(actual, expected):
    if expected == "required":
        return True
    found = re.search(r"\b(\d+)(?:\.(\d+))?(?:\.(\d+))?", actual)
    if not found:
        return False
    numbers = tuple(int(n or 0) for n in found.groups())
    for part in expected.replace(" ", "").split(","):
        match = re.fullmatch(r"(>=|<=|>|<|==)?(\d+(?:\.\d+){0,2})(?:\.x)?", part)
        if not match:
            return False
        operator, value = match.groups()
        goal = tuple(map(int, value.split(".")))
        current = numbers[:len(goal)]
        if not {">=": current >= goal, "<=": current <= goal, "<": current < goal,
                ">": current > goal, "==": current == goal}[operator or "=="]:
            return False
    return True


def has_tool(tool):
    name = tool["name"].lower()
    if name in ("python", "python3"):
        return matches(sys.version.split()[0], tool["version"])
    name = {"jdk": "javac", "maven": "mvn", "nodejs": "node"}.get(name, name)
    if name not in {"java", "javac", "mvn", "node", "npm", "uv", "git", "curl", "flock", "setsid", "bash"}:
        return False
    binary = shutil.which(os.environ.get("UV_BIN", name) if name == "uv" else name)
    if not binary:
        return False
    if tool["version"] == "required":
        return True
    probe = subprocess.run([binary, "--version"], capture_output=True, env=tools_env(), timeout=10)
    return not probe.returncode and matches((probe.stdout + probe.stderr).decode("utf8", "replace"), tool["version"])


def invalid(item, value):
    if value is None:
        return "missing"
    if (not value.strip() or value in item.get("placeholders", []) or
            re.search(r"REPLACE_WITH_|replace-me|^<.*>$|^\$\{", value, re.I)):
        return "placeholder"
    if "\0" in value or "\n" in value or "\r" in value:
        return "invalid"
    if item.get("choices") and value not in item["choices"]:
        return "invalid"
    if item["kind"] == "port" and not (value.isascii() and value.isdigit() and 0 < int(value) < 65536):
        return "invalid"
    if item["kind"] == "integer" and not re.fullmatch(r"-?[0-9]+", value):
        return "invalid"
    if item["kind"] == "boolean" and value.lower() not in ("true", "false"):
        return "invalid"
    return ""


class Service:
    def __init__(self, role, args, schema):
        self.role, self.args = role, args
        self.part = PLAN["components"][role]
        self.folder = safe(ROOT / self.part["dir"])
        self.template = self.part["template"]
        try:
            self.data = load(self.folder, self.template, schema)
        except ValueError as error:
            raise ProtocolError(f"{role}/startup.json invalid declaration") from error
        self.env = args.environment
        self.values, self.origins = {}, {}
        self.active = {}
        self.fixed = {}
        self.layers = {}
        self.private = self.folder / (f".env.{self.env}" if role == "agent" else f".env.{self.env}.local")

    def conditions(self):
        app = PLAN["wiring"].get("application", {})
        return dict(environment=self.env, target=self.args.target, role=self.role,
                    session_owner=app.get("session_owner", "none"), login_mode=app.get("login_mode", "local"),
                    light=str(app.get("session_owner") == "agent").lower(),
                    bridge=str(bool(PLAN["wiring"].get("agent_bridge"))).lower(),
                    cache=self.values.get("CACHE_TYPE", "database"), first_visit=self.values.get("XJ_FIRST_VISIT", "pending"),
                    storage="postgresql" if self.data["database"] else "none",
                    migration_mode=self.values.get("DATABASE_MIGRATION_MODE", "validate"), action=self.args.action)

    def resolve(self):
        self.layers = {"process": os.environ, "environment_private": settings(self.private)}
        if self.role != "agent":
            self.layers.update(private=settings(self.folder / ".env.private"),
                               public=settings(self.folder / f".env.{self.env}"))
        for item in self.data["inputs"]:
            if item["scope"] not in ("runtime", "public"):
                continue
            key = item["key"]
            for source in item["sources"].get(self.args.target, []):
                layer = self.layers.get(source, {})
                if key in layer:
                    self.values[key], self.origins[key] = layer[key], source
                    break
        self.values.update(self.fixed)
        conditions = self.conditions()
        for item in self.data["inputs"]:
            if (item["scope"] in ("runtime", "public") and self.args.target in item["sources"]
                    and all(conditions[k] in v for k, v in item["when"].items())):
                self.active[item["key"]] = item

    def invoke(self, action):
        suffix = "ps1" if WINDOWS else "sh"
        entry = next((name for name in ("service", "dev")
                      if safe(self.folder / f"{name}.{suffix}").is_file()), None)
        script = (f"{entry}.{suffix}" if entry else
                  f"windows/{action}.ps1" if WINDOWS else f"{action}.sh")
        path = safe(self.folder / script)
        if not path.is_file():
            print(f"[FAIL] {self.role} restore {script}")
            return False
        args = [action] if entry else []
        if action == "install":
            if self.template == "python-service":
                args.extend(["-Mode", "http"] if WINDOWS and not entry else ["http"])
        else:
            args.extend(["-Environment", self.env] if WINDOWS and not entry else [self.env])
        command = (["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]
                   if WINDOWS else ["bash"])
        env = tools_env()
        if action != "install":
            env.update({key: value for key, value in self.values.items() if key in self.active})
            env.update(self.fixed)
        result = subprocess.run([*command, str(path), *args], cwd=self.folder, env=env,
                                capture_output=action == "check", timeout=30 if action == "check" else None)
        return result.returncode == 0

    def installed(self):
        if "check" in self.data["actions"]:
            return self.invoke("check")
        if self.role == "frontend":
            receipt = "node_modules/.windows-dependencies.json" if WINDOWS else "node_modules/.linux-dependencies"
        elif self.template.startswith("java"):
            receipt = ".runtime/maven-inputs" if self.template == "java-backend" else "target/classes"
        else:
            receipt = ".venv-windows/Scripts/python.exe" if WINDOWS else ".venv/bin/python"
        return (self.folder / receipt).exists()

    def check(self):
        ok = True
        system = "windows" if WINDOWS else "linux"
        for tool in self.data["tools"]:
            if system in tool.get("platforms", [system]) and not has_tool(tool):
                print(f"[FAIL] {self.role} tool_version {tool['name']} {tool['version']}")
                ok = False
        for key, item in self.active.items():
            reason = invalid(item, self.values.get(key))
            if reason and item["required"] != "optional":
                block = item["required"] == "blocking" and key not in MODEL
                print(f"[{'FAIL' if block else 'deferred'}] {self.role} {key} {reason} "
                      f"({self.origins.get(key, self.private.name)}) {item['remedy']}")
                ok &= not block
        if not self.installed():
            print(f"[FAIL] {self.role} not_installed or service check failed; verify install and configuration")
            ok = False
        return ok


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("setup", "check", "install", "start"))
    parser.add_argument("environment", choices=("local", "test"), default="local", nargs="?")
    parser.add_argument("--services")
    parser.add_argument("--target", choices=("native",), default="native")
    args = parser.parse_args()
    if args.action in ("setup", "start"):
        raise ProtocolError("startup action not available")
    roles = PLAN["components"]
    wanted = args.services.split(",") if args.services is not None else list(roles)
    if len(set(wanted)) != len(wanted) or set(wanted) - roles.keys():
        parser.error("unknown or duplicate service")
    schema = json.loads(Path(__file__).with_name("startup.schema.json").read_text("utf8"))
    services = [Service(role, args, schema) for role in roles if role in wanted]
    if args.action == "install":
        for service in services:
            if not service.invoke("install"):
                print(f"[FAIL] {service.role} install")
                return 1
        return 0
    for service in services:
        service.resolve()
    if not all([service.check() for service in services]):
        return 1
    print("[OK] offline check only. Database, administrator, login and conversation unverified.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ProtocolError as error:
        print(error, file=sys.stderr)
        raise SystemExit(2)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(error if type(error) is ValueError else "Invalid configuration or command failed", file=sys.stderr)
        raise SystemExit(1)
