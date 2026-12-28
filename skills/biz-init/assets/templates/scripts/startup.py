"""Project-local startup helper. Only generated projects execute this file."""
import sys

if sys.version_info[:2] != (3, 13):
    print("Python 3.13.x required. Use py -3.13 or python3.13.", file=sys.stderr)
    raise SystemExit(2)

import argparse
import getpass
import ipaddress
import json
import secrets
import tempfile
from urllib.parse import quote
import warnings
import os
from pathlib import Path
from urllib.parse import urlsplit
import re
import shutil
import subprocess

from startup_contract import MODEL, SOURCE_ORDER, load

ROOT = Path(__file__).resolve().parent.parent
PLAN = {}  # @PLAN@
WINDOWS = os.name == "nt"
TOOLS = {"OS", "PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "COMSPEC", "WINDIR", "PROGRAMFILES",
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
    for part in re.split(r"[, ]+", expected.strip()):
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
    if name in ("java", "javac") and os.environ.get("JAVA_HOME"):
        binary = shutil.which(str(Path(os.environ["JAVA_HOME"]) / "bin" / name))
    else:
        binary = shutil.which(os.environ.get("UV_BIN", name) if name == "uv" else name)
    if not binary:
        return False
    if tool["version"] == "required":
        return True
    probe = subprocess.run([binary, "--version"], capture_output=True, env=tools_env(), timeout=10)
    output = (probe.stdout + probe.stderr).decode("utf8", "replace")
    if name == "node":
        version = re.fullmatch(r"v([0-9]+\.[0-9]+\.[0-9]+)", output.strip())
        if not version:
            return False
        output = version[1]
    return not probe.returncode and matches(output, tool["version"])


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


def prompt(label, hidden=False, *, default=None):
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise ValueError("noninteractive: set the indicated process variable or service private file")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        if default is not None:
            label += f" [{default}]"
        value = getpass.getpass(label + ": ") if hidden else input(label + ": ")
        if value == "" and default is not None:
            return default
    if not value.strip() or any(c in value for c in "\r\n\0"):
        raise ValueError("invalid input")
    return value


def connection(key, defaults=(None, None, None)):
    host = prompt("PostgreSQL host", default=defaults[0])
    if ":" in host:
        host = "[" + str(ipaddress.IPv6Address(host.strip("[]"))) + "]"
    elif not re.fullmatch(r"[A-Za-z0-9._-]+", host):
        raise ValueError("invalid database host")
    port = prompt("PostgreSQL port", default=defaults[1])
    if invalid({"kind": "port"}, port):
        raise ValueError("invalid database port")
    database = quote(prompt("database", default=defaults[2]), safe="")
    target = f"{host}:{port}/{database}"
    if key == "DATABASE_URL":
        return "jdbc:postgresql://" + target
    user = quote(prompt("database user"), safe="")
    password = quote(prompt("database password", hidden=True), safe="")
    driver = "asyncpg" if key == "POSTGRESQL_DATABASE_URL" else "psycopg"
    return f"postgresql+{driver}://{user}:{password}@{target}"


def write_private(path, original, additions):
    safe(path)
    if (path.read_bytes() if path.exists() else None) != original:
        raise ValueError(f"{path.name} changed, retry setup")
    if (ROOT / ".git").exists():
        ignored = subprocess.run(["git", "check-ignore", "-q", "--", path.relative_to(ROOT)],
                                 cwd=ROOT, env=tools_env(), capture_output=True)
        if ignored.returncode:
            raise ValueError(f"{path.name} must be ignored and untracked")
    body = original or b""
    newline = b"\r\n" if b"\r\n" in body else b"\n"
    if body and not body.endswith(b"\n"):
        body += newline
    for key, value in additions.items():
        if value.strip() != value or value.startswith(("'", '"')) or any(c in value for c in "\n\r\0"):
            raise ValueError(f"{key} use process injection for this value")
        body += f"{key}={value}".encode("utf8") + newline
    handle, name = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    stage = Path(name)
    try:
        with os.fdopen(handle, "wb") as stream:
            if WINDOWS:
                acl = "[System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value"
                sid = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command", acl], env=tools_env()).strip()
                subprocess.run(["icacls.exe", name, "/inheritance:r", "/grant:r", "*" + sid.decode() + ":F"],
                               check=True, capture_output=True, env=tools_env())
            stream.write(body)
        if original is None:
            os.link(stage, path)
        elif safe(path).read_bytes() == original:
            stage.replace(path)
        else:
            raise ValueError(f"{path.name} changed, retry setup")
    finally:
        stage.unlink(missing_ok=True)


def reachable(key, value):
    if key not in {"DATABASE_URL", "DATABASE__URL", "POSTGRESQL_DATABASE_URL", "REDIS_HOST",
                   "OPENAI_BASE_URL", "AGENT_BRIDGE_BASE_URL", "API_PROXY_TARGET"}:
        return True
    try:
        url = urlsplit("//" + value if key == "REDIS_HOST" else value.removeprefix("jdbc:"))
        host = (url.hostname or "").lower().rstrip(".")
        if not host or host in ("localhost", "localhost.localdomain") or host.endswith(".localhost"):
            return False
        if key == "API_PROXY_TARGET" and (url.scheme not in ("http", "https") or url.username is not None):
            return False
        if key == "AGENT_BRIDGE_BASE_URL" and (url.scheme != "https" or url.username is not None
                                              or url.path not in ("", "/") or url.query or url.fragment):
            return False
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            return True
        address = getattr(address, "ipv4_mapped", None) or address
        return not (address.is_loopback or address.is_unspecified)
    except ValueError:
        return False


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
        if self.data["database"]:
            self.fixed["PROJECT_ID"] = PLAN["project"]["id"]
            self.fixed["APP__ENV" if self.template == "python-backend" else "APP_ENV"] = self.env
        self.layers = {}
        self.paired = {}
        app = PLAN["wiring"].get("application", {})
        if role == app.get("session_owner"):
            self.fixed["AUTH_LOGIN_MODE"] = app.get("login_mode", "local")
            if app.get("login_mode") == "xinjing":
                self.fixed["XJ_ENTRY_ENABLED"] = "true"
        if role == "agent" and app.get("session_owner") == "agent":
            port = PLAN["components"]["frontend"]["ports"]["http"]
            suffix = "" if port == 80 else f":{port}"
            self.fixed.update(AGENT_AUTH_MODE="required", AGENT_LIGHT_ENABLED="true", AGENT_BRIDGE_ENABLED="false",
                              AGENT_API_PREFIX="/api/agent", AUTH__COOKIE_PATH=PLAN["project"]["public_path"] + "api",
                              AUTH__WEB_ORIGINS=f"http://127.0.0.1{suffix},http://localhost{suffix}")
        bridge = PLAN["wiring"].get("agent_bridge")
        if role == "agent":
            self.fixed.update(AGENT_ID=PLAN["project"]["id"] + "-agent", SERVER_PORT=str(self.part["ports"]["http"]))
            if not bridge and app.get("session_owner") != "agent":
                self.fixed.update(AGENT_AUTH_MODE="development" if self.env == "local" else "required",
                                  AGENT_API_PREFIX="/api", AGENT_LIGHT_ENABLED="false", AGENT_BRIDGE_ENABLED="false")
            if bridge:
                port = PLAN["components"]["backend"]["ports"]["http"]
                self.fixed.update(AGENT_AUTH_MODE="required", AGENT_BRIDGE_ENABLED="true",
                                  AGENT_API_PREFIX="/api", AGENT_LIGHT_ENABLED="false",
                                  AGENT_BRIDGE_BASE_URL=f"http://127.0.0.1:{port}",
                                  AGENT_BRIDGE_COOKIE_NAME=f"app_session_{PLAN['project']['id']}-backend_{self.env}")
        if role == "backend" and bridge:
            self.fixed.update(AGENT_BRIDGE_APP_ID=PLAN["project"]["id"] + "-agent", AGENT_BRIDGE_ENABLED="true")
        if args.target == "compose":
            self.fixed.pop("AGENT_BRIDGE_BASE_URL", None)
            self.fixed.pop("SERVER_PORT", None)
            if role == "frontend" and app.get("session_owner") in ("agent", "backend"):
                owner = app["session_owner"]
                internal = PLAN["components"][owner]["container_port"]
                self.fixed["API_PROXY_TARGET"] = f"http://{owner}:{internal}"
        self.private = self.folder / (f".env.{self.env}" if role == "agent" else f".env.{self.env}.local")

        self.native_private = self.private
        if args.target == "compose":
            self.private = self.folder / f".env.{self.env}.compose.local"

    def conditions(self):
        app = PLAN["wiring"].get("application", {})
        storage = "postgresql" if self.data["database"] else "none"
        if self.role == "agent" and app.get("session_owner") != "agent" and not any(
                self.values.get(key) for key in ("POSTGRESQL_DATABASE_URL", "DATABASE_TARGET_FILE")):
            storage = "sqlite"
        if self.values.get("DATABASE__URL", "").startswith("oracle"):
            storage = "oracle"
        return dict(environment=self.env, target=self.args.target, role=self.role,
                    session_owner=app.get("session_owner", "none"), login_mode=app.get("login_mode", "local"),
                    light=str(app.get("session_owner") == "agent").lower(),
                    bridge=str(bool(PLAN["wiring"].get("agent_bridge"))).lower(),
                    cache=self.values.get("CACHE_TYPE", "database"), first_visit=self.values.get("XJ_FIRST_VISIT", "pending"),
                    storage=storage,
                    migration_mode=self.values.get("DATABASE_MIGRATION_MODE", "validate"), action=self.args.action)

    def resolve(self):
        self.active.clear()
        self.values.clear()
        self.origins.clear()
        self.original = safe(self.private).read_bytes() if self.private.exists() else None
        self.layers = {"process": os.environ, "environment_private": settings(self.native_private)}
        if self.args.target == "compose":
            prefix = self.role.upper() + "_CONTAINER_"
            self.layers.update(container_process={k[len(prefix):]: v for k, v in os.environ.items()
                                                  if k.startswith(prefix)}, container_private=settings(self.private))
            if self.role == "frontend" and set(self.layers["container_private"]) - {"API_PROXY_TARGET"}:
                raise ValueError("frontend container file must only contain API_PROXY_TARGET")
            if {"FIRST_ADMIN_FILE", "DATABASE_MIGRATION_CREDENTIAL_FILE"} & self.layers["container_private"].keys():
                raise ValueError(f"{self.role} forbidden credential in runtime file")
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
                    if (self.args.target == "compose" and source in ("environment_private", "private", "public")
                            and not reachable(key, layer[key])):
                        break
                    self.values[key], self.origins[key] = layer[key], source
                    break
        if self.template == "java-backend" and self.env == "local":
            self.values.setdefault("CACHE_TYPE", "database")
        for key, expected in self.fixed.items():
            if self.origins.get(key) in ("process", "environment_private", "private") and self.values[key] != expected:
                raise ValueError(f"{self.role} {key} conflict ({self.origins[key]})")
        if self.fixed.get("XJ_ENTRY_ENABLED") == "true":
            visit = "XJ_FIRST_VISIT"
            if not any(item["key"] == visit for item in self.data["inputs"]):
                for source in SOURCE_ORDER[self.args.target]:
                    if visit in self.layers.get(source, {}):
                        self.values[visit], self.origins[visit] = self.layers[source][visit], source
                        break
            self.values.setdefault(visit, "pending")
            if self.values[visit] not in ("pending", "prelinked", "base_role"):
                raise ValueError(f"{self.role} XJ_FIRST_VISIT invalid")
            if self.args.target == "native":
                if "XJ_LOCAL_MEMBER_IDS" in os.environ:
                    self.fixed["XJ_LOCAL_MEMBER_IDS"] = os.environ["XJ_LOCAL_MEMBER_IDS"]
                if visit not in self.origins or self.origins[visit] != "public":
                    self.fixed[visit] = self.values[visit]
        self.values.update(self.fixed)
        conditions = self.conditions()
        if self.role == "agent" and conditions["storage"] == "postgresql":
            self.values.setdefault("DATABASE_TARGET_FILE", f".startup/{self.env}.json")
        for item in self.data["inputs"]:
            if (item["scope"] in ("runtime", "public") and self.args.target in item["sources"]
                    and all(conditions[k] in v for k, v in item["when"].items())):
                self.active[item["key"]] = item

    def confirm_java_suggestions(self):
        # Only show simple public suggestions. Never echo or carry forward JDBC credentials or options.
        for key in ("DATABASE_URL", "DATABASE_USERNAME"):
            if self.origins.get(key) != "public" or key in self.additions or key not in self.active:
                continue
            original = self.values[key]
            if key == "DATABASE_URL":
                match = re.fullmatch(r"jdbc:postgresql://([a-zA-Z0-9._-]+|\[[0-9a-fA-F:]+\]):"
                                     r"([0-9]{1,5})/([a-zA-Z0-9_-]+)", original)
                value = connection(key, match.groups()) if match else connection(key)
            else:
                user = original if re.fullmatch(r"[A-Za-z_][A-Za-z_0-9-]*", original) else None
                value = prompt("database user", default=user)
            if value != original:
                if "environment_private" not in self.active[key]["sources"]["native"] or invalid(self.active[key], value):
                    raise ValueError(f"{key} invalid or not writable")
                self.additions[key] = value

    def collect(self):
        self.additions = self.paired.copy()
        ok = True
        if self.role == "agent" and "DATABASE_TARGET_FILE" in self.active and "DATABASE_TARGET_FILE" not in self.origins:
            if self.conditions()["light"] == "true" or self.origins.get("POSTGRESQL_DATABASE_URL") != "process":
                self.additions["DATABASE_TARGET_FILE"] = self.values["DATABASE_TARGET_FILE"]
        if self.args.target == "compose":
            if self.fixed.get("XJ_ENTRY_ENABLED") == "true" and "XJ_FIRST_VISIT" not in self.layers["container_private"]:
                self.additions["XJ_FIRST_VISIT"] = self.values["XJ_FIRST_VISIT"]
            for key, item in self.active.items():
                origin = self.origins.get(key)
                if origin in ("container_private", "container_process") and not reachable(key, self.values[key]):
                    print(f"[FAIL] {self.role} {key} container_address ({origin}); correct the source")
                    ok = False
                    continue
                if key in self.fixed or key in self.layers["container_private"]:
                    continue
                if origin in ("environment_private", "private") or (origin == "container_process" and key == "API_PROXY_TARGET"):
                    if not invalid(item, self.values[key]):
                        self.additions[key] = self.values[key]
        for key, item in self.active.items():
            if item["required"] != "blocking" or key in MODEL or key == "DATABASE_TARGET_FILE":
                continue
            reason = invalid(item, self.values.get(key))
            if key in self.paired or not reason:
                continue
            if self.origins.get(key) in ("process", "environment_private", "private", "container_private", "container_process"):
                print(f"[FAIL] {self.role} {key} {reason} ({self.origins[key]}); correct the source")
                ok = False
                continue
            writable = "container_private" if self.args.target == "compose" else "environment_private"
            if writable not in item["sources"][self.args.target]:
                print(f"[FAIL] {self.role} {key} {reason} {item['remedy']}")
                ok = False
                continue
            if key == "AGENT_BRIDGE_TOKEN" and PLAN["wiring"].get("agent_bridge"):
                print("[FAIL] configure AGENT_BRIDGE_TOKEN once with setup for backend,agent")
                ok = False
                continue
            if item.get("generate") == "token":
                value = secrets.token_urlsafe(48)
            elif not sys.stdin.isatty() or not sys.stderr.isatty():
                print(f"[FAIL] {self.role} {key} {reason}; use process or {self.private.name}")
                ok = False
                continue
            elif key in ("DATABASE__URL", "POSTGRESQL_DATABASE_URL", "DATABASE_URL"):
                value = connection(key)
            else:
                if self.template == "java-backend" and key == "DATABASE_PASSWORD" and self.args.target == "native":
                    self.confirm_java_suggestions()
                value = prompt(f"{self.role} {key} ({item['purpose']})", item["sensitive"] or item["kind"] == "secret")
            if invalid(item, value) or (self.args.target == "compose" and not reachable(key, value)):
                raise ValueError(f"{key} invalid")
            self.additions[key] = value
        mode = "DATABASE_MIGRATION_MODE"
        if (ok and self.env == "test" and self.args.target == "native" and self.conditions()["storage"] == "postgresql"
                and mode in self.active and mode not in self.values
                and "environment_private" in self.active[mode]["sources"]["native"]
                and sys.stdin.isatty() and sys.stderr.isatty()):
            answer = input(f"{self.role}: independent test database? Enable auto migration after target "
                           "verification during prepare [y/N] ")
            if answer.strip().lower() in ("y", "yes"):
                self.additions[mode] = "auto"
        return ok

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
        if action == "prepare" and (not entry or action not in self.data["actions"]):
            raise ProtocolError(f"{self.role} prepare entry missing")
        # A cold Agent check validates the full locked dependency graph and imports the application.
        timeout = 180 if self.role == "agent" else 30
        result = subprocess.run([*command, str(path), *args], cwd=self.folder, env=env,
                                capture_output=action == "check", timeout=timeout if action == "check" else None)
        return result.returncode == 0

    def installed(self):
        if self.template == "python-service":
            venv = self.folder / (os.environ.get("SERVICE_VENV") or (".venv-windows" if WINDOWS else ".venv"))
            marker = venv / ".service-mode"
            return ((venv / ("Scripts/python.exe" if WINDOWS else "bin/python")).is_file()
                    and marker.is_file() and marker.read_text("utf-8-sig").strip() == "http")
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
        for tool in ([] if self.args.target == "compose" else self.data["tools"]):
            if system in tool.get("platforms", [system]) and not has_tool(tool):
                print(f"[FAIL] {self.role} tool_version {tool['name']} {tool['version']}")
                ok = False
        for key, item in self.active.items():
            reason = invalid(item, self.values.get(key))
            if not reason and self.args.target == "compose" and not reachable(key, self.values[key]):
                print(f"[FAIL] {self.role} {key} container_address; use a reachable host and trusted HTTPS "
                      "for the bridge or use native development.")
                ok = False
                continue
            if key == "XJ_PUBLIC_KEY_FILE" and not reason and self.args.target == "native":
                path = self.folder / self.values[key]
                if not path.is_file() or not os.access(path, os.R_OK):
                    reason = "unreadable"
            if key in MODEL and reason:
                print(f"[deferred] {self.role} {key}: model not configured; sending unavailable.")
                continue
            if key == "DATABASE_TARGET_FILE" and reason == "missing":
                print(f"[unverified] {self.role} confirm target during prepare")
                continue
            if key == "AGENT_BRIDGE_BASE_URL" and self.args.target == "compose" and reason:
                print("[FAIL] trusted container HTTPS origin required, or use native development")
                ok = False
                continue
            if reason and item["required"] != "optional":
                block = item["required"] == "blocking" and key not in MODEL
                print(f"[{'FAIL' if block else 'deferred'}] {self.role} {key} {reason} "
                      f"({self.origins.get(key, self.private.name)}) {item['remedy']}")
                ok &= not block
        if self.args.target == "compose":
            if self.role == "agent":
                for key in ("DATABASE_TARGET_FILE", "XJ_FIRST_VISIT"):
                    if key in self.active and key not in self.layers["container_private"]:
                        print(f"[FAIL] agent {key} run setup --target compose")
                        ok = False
            external = self.role == "frontend" and "API_PROXY_TARGET" not in self.fixed
            if external and "API_PROXY_TARGET" not in self.layers["container_private"]:
                print(f"[FAIL] frontend set API_PROXY_TARGET in {self.private.name} for Compose")
                ok = False
            if self.data["database"] and not self.private.exists():
                print(f"[FAIL] {self.role} create {self.private.name} with setup --target compose")
                ok = False
            if not shutil.which("docker"):
                print("[FAIL] docker compose not installed")
                return False
            print("[unverified] container build and connectivity")
            return ok
        if not self.installed():
            print(f"[FAIL] {self.role} not_installed or service check failed; verify install and configuration")
            ok = False
        return ok


def bridge(services, setup=False):
    if not PLAN["wiring"].get("agent_bridge"):
        return
    key = "AGENT_BRIDGE_TOKEN"
    pair = [s for s in services if s.role in ("backend", "agent")]
    if any(key not in s.active for s in pair):
        raise ProtocolError("missing AGENT_BRIDGE_TOKEN declaration")
    stored = {}
    for service in pair:
        for name in ("container_private", "environment_private", "private"):
            layer = service.layers.get(name, {})
            if key in layer:
                stored[service.role] = layer[key]
                break
    if len(set(stored.values())) > 1:
        raise ValueError("AGENT_BRIDGE_TOKEN conflict: backend and agent private sources")
    if len(pair) < 2:
        return
    effective = {s.values[key] for s in pair if key in s.values}
    if len(effective) > 1:
        raise ValueError("AGENT_BRIDGE_TOKEN conflict: backend and agent effective sources")
    if not setup or any(s.origins.get(key) in ("process", "container_process") for s in pair):
        return
    token = next(iter(stored.values())) if stored else secrets.token_urlsafe(48)
    if not re.fullmatch(r"[!-+\--~]+", token) or invalid(pair[0].active[key], token):
        raise ValueError("invalid AGENT_BRIDGE_TOKEN in private source")
    for service in pair:
        if service.role not in stored:
            service.paired[key] = token


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("setup", "check", "install", "start"))
    parser.add_argument("environment", choices=("local", "test"), default="local", nargs="?")
    parser.add_argument("--services")
    parser.add_argument("--target", choices=("native", "compose"), default="native")
    args = parser.parse_args()
    if args.target == "compose" and (args.environment != "local" or args.action not in ("setup", "check")):
        raise ProtocolError("compose supports setup/check local; see deploy/README.md")
    roles = PLAN["components"]
    wanted = args.services.split(",") if args.services is not None else list(roles)
    if len(set(wanted)) != len(wanted) or set(wanted) - roles.keys():
        parser.error("unknown or duplicate service")
    schema = json.loads(Path(__file__).with_name("startup.schema.json").read_text("utf8"))
    services = [Service(role, args, schema) for role in roles if role in wanted]
    if args.action == "setup":
        for service in services:
            service.resolve()
        bridge(services, setup=True)
        if not all([service.collect() for service in services]):
            return 1
        for service in services:
            if service.additions or (args.target == "compose" and service.data["database"] and service.original is None):
                write_private(service.private, service.original, service.additions)
    if args.target == "native" and args.action in ("install", "setup"):
        for service in services:
            if not service.invoke("install"):
                print(f"[FAIL] {service.role} install")
                return 1
        if args.action == "install":
            return 0
    for service in services:
        service.resolve()
    bridge(services)
    if not all([service.check() for service in services]):
        return 1
    if args.target == "compose":
        print("See deploy/README.md for image preparation and the service prepare commands.")
        return 0
    if args.action == "setup":
        print(f"Next: scripts/dev.ps1 start {args.environment} or bash scripts/dev.sh start {args.environment}")
    print("[OK] offline check only. Database, administrator, login and conversation unverified.", flush=True)
    if args.action == "start":
        for service in services:
            if service.conditions()["storage"] == "postgresql" and not service.invoke("prepare"):
                print(f"[FAIL] {service.role} prepare blocked. Resolve the reported issue and retry dev start.")
                return 1
        started = []
        for service in services:
            if not service.invoke("start"):
                print(f"[FAIL] start {service.role}. Completed: {', '.join(started)}. Inspect dev status.")
                return 1
            started.append(service.role)
        if "frontend" in started:
            port = roles["frontend"]["ports"]["http"]
            print(f"Verify login at http://localhost:{port}{PLAN['project']['public_path']}")
        print("Verify service readiness, login and conversation separately.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ProtocolError as error:
        print(error, file=sys.stderr)
        raise SystemExit(2)
    except (OSError, ValueError, subprocess.SubprocessError, EOFError, getpass.GetPassWarning) as error:
        print(error if type(error) is ValueError else "Invalid configuration or command failed", file=sys.stderr)
        raise SystemExit(1)
