"""Project-local startup helper. Only generated projects execute this file."""
import sys

if sys.version_info[:2] != (3, 13):
    print("Python 3.13.x required. Use py -3.13 or python3.13.", file=sys.stderr)
    raise SystemExit(2)

import argparse
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
import getpass
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import time
import warnings

from startup_contract import DB_KEYS, environment, load, unique, valid_value
from environment import GitBoundaryError, commit, Local, checked, guard, link, read, sync, applicable, replace, encode

ROOT = Path(__file__).resolve().parent.parent
PLAN = {}  # @PLAN@
WINDOWS = os.name == "nt"
TOOLS = {"OS", "PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "COMSPEC", "WINDIR", "PROGRAMFILES",
         "PROGRAMFILES(X86)", "PROGRAMDATA", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "TMPDIR",
         "HOME", "USER", "USERNAME", "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "LANG", "LC_ALL", "TERM",
         "JAVA_HOME", "M2_HOME", "MAVEN_HOME", "UV_BIN", "UV_CACHE_DIR", "UV_OFFLINE", "NPM_CONFIG_OFFLINE", "SERVICE_VENV"}


class ProtocolError(ValueError):
    pass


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


COMMANDS = ("start", "stop", "restart", "status", "logs", "check", "update", "help")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ProtocolError("invalid arguments")


def parse():
    parser = Parser(add_help=False, allow_abbrev=False)
    parser.add_argument("action", choices=COMMANDS, nargs="?", default="help")
    parser.add_argument("environment", nargs="?")
    parser.add_argument("--services")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        args.env = environment(args.environment, os.environ.get("APP_ENV"))
    except ValueError:
        raise ProtocolError("APP_ENV") from None
    roles = PLAN["components"]
    names = args.services.split(",") if args.services is not None else list(roles)
    if len(set(names)) != len(names) or set(names) - roles.keys():
        raise ProtocolError("invalid selection")
    args.roles = [role for role in roles if role in names]
    return args


def main():
    args = parse()
    if args.action == "help":
        return 0, dict(commands=COMMANDS, services=args.roles, environment=args.env,
                       usage="dev start [local|test] --services " + ",".join(args.roles),
                       recovery="dev check / dev update / dev restart")
    return run(args)


def dispatch():
    try:
        code, result = main()
    except GitBoundaryError as exc:
        code, result = 1, {"error": exc.code, "reason": str(exc)}
    except ProtocolError:
        code, result = 2, {"reason": "参数、APP_ENV 或声明协议无效，请核对 dev help 和模板版本"}
    except (OSError, ValueError, TypeError, KeyError, EOFError, getpass.GetPassWarning, subprocess.SubprocessError):
        code, result = 1, {"reason": "检查路径、Git、私有文件和同步记录，修复后重试 dev check"}
    except KeyboardInterrupt:
        return 130
    result.update(protocol=1, status="ok" if code == 0 else "failed")
    if "--json" in sys.argv:
        print(json.dumps(result, ensure_ascii=True))
    else:
        for key, value in result.items():
            if key == "services" and isinstance(value, dict):
                for role, record in value.items():
                    print(f"[{role}] " + json.dumps(record, ensure_ascii=False))
            else:
                print(key, json.dumps(value, ensure_ascii=False))
    return code




def declarations():
    manifest = json.loads(read(checked(ROOT, "project-manifest.json")), object_pairs_hook=unique)
    try:
        for key in ("wiring", "startup", "project", "components"):
            for field, item in PLAN[key].items():
                actual = manifest[key][field]
                if key == "components":
                    actual = {k: actual[k] for k in item}
                if actual != item:
                    raise ProtocolError("manifest")
        if set(manifest["components"]) != set(PLAN["components"]):
            raise ProtocolError("components")
        schema = json.loads(read(checked(ROOT, "scripts/startup.schema.json")))
        return {role: load(checked(ROOT, part["dir"]), part["template"], schema)
                for role, part in PLAN["components"].items()}
    except (ValueError, TypeError, KeyError):
        raise ProtocolError("startup.json") from None


def config_path(folder, value):
    path = Path(value)
    if path.is_absolute():
        return checked(Path(path.anchor), path.relative_to(path.anchor))
    return checked(folder, path)


def resolve(role, data, args):
    setting = role.upper() + "_APP_ENV_FILE"
    external = os.environ.get(setting, os.environ.get("APP_ENV_FILE") if role in args.roles else None)
    if "APP_ENV_FILE" in os.environ and len(args.roles) > 1:
        raise ProtocolError("use per-service files")
    folder = checked(ROOT, PLAN["components"][role]["dir"])
    if external is not None and not external:
        raise ProtocolError("APP_ENV_FILE")
    path = config_path(folder, external) if external is not None else None
    rec = Local(ROOT, PLAN, role, data, args.env, os.environ, external=path)
    rec.missing()
    return rec


def invoke(rec, action, interactive=False):
    folder = checked(ROOT, PLAN["components"][rec.role]["dir"])
    script = checked(folder, "service.ps1" if WINDOWS else "service.sh")
    if not script.is_file():
        return 1, ""
    command = (["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File"]
               if WINDOWS else ["bash"])
    if interactive and WINDOWS:
        command.remove("-NonInteractive")
    command.extend((str(script), action))
    env = tools_env()
    if rec.data["template"].startswith("java-") and os.environ.get("MAVEN_ARGS") in {"-o", "--offline"}:
        # The native script uses its project settings only when MAVEN_ARGS is unset.
        env["MAVEN_ARGS"] = "--offline --settings .mvn/maven-settings.xml"
    if action == "prepare" and not interactive:
        command.extend((rec.env, "-json" if WINDOWS else "--json"))
    if action in ("start", "prepare"):
        if action == "start" or interactive:
            command.append(rec.env)
        env.update(APP_ENV=rec.env)
        env.update({k: rec.process[k] for k in rec.items if k in rec.process})
        if rec.external is not None:
            env["APP_ENV_FILE"] = str(rec.external)
        if (action == "prepare" and "FIRST_ADMIN_FILE" in os.environ
                and PLAN["wiring"].get("application", {}).get("session_owner") == rec.role):
            env["FIRST_ADMIN_FILE"] = os.environ["FIRST_ADMIN_FILE"]
    elif action == "install" and rec.data["template"] == "python-service":
        command.append("http")
    proc = subprocess.run(command, cwd=folder, env=env, capture_output=not interactive,
                          stdin=None if interactive else subprocess.DEVNULL,
                          timeout=30 if action == "status" else None)
    if action == "prepare" and not interactive and not proc.returncode:
        result = json.loads(proc.stdout, object_pairs_hook=unique)
        expected = dict(protocol=1, phase="prepare", service=rec.data["template"], environment=rec.env,
                        status="ok", missing=[])
        if not isinstance(result, dict) or any(result.get(k) != v for k, v in expected.items()):
            raise ProtocolError("prepare")
    return proc.returncode, (proc.stdout or b"").decode("utf8", "replace")


def _is_loopback_proc_ip(hex_ip, ipv6):
    if ipv6:
        if len(hex_ip) != 32:
            return False
        raw = b"".join(struct.pack("=I", int(hex_ip[i:i + 8], 16)) for i in range(0, 32, 8))
        addr = ipaddress.IPv6Address(raw)
        return addr.is_loopback or (addr.ipv4_mapped is not None and addr.ipv4_mapped.is_loopback)
    if len(hex_ip) != 8:
        return False
    return ipaddress.IPv4Address(struct.pack("=I", int(hex_ip, 16))).is_loopback


def linux_time_wait_only(port, proc_net=Path("/proc/net")):
    """Return True only when Linux /proc/net proves residual TIME_WAIT and no listener on port."""
    if WINDOWS or not sys.platform.startswith("linux"):
        return False
    has_time_wait = False
    for name, ipv6 in (("tcp", False), ("tcp6", True)):
        path = proc_net / name
        try:
            lines = path.read_text("ascii").splitlines()
        except FileNotFoundError:
            if not ipv6:
                return False
            continue
        except (OSError, UnicodeError):
            return False
        if not lines:
            return False
        for line in lines[1:]:
            if not line.strip():
                continue
            parts = line.split()
            if len(parts) < 4:
                return False
            local_hex, sep1, local_port_hex = parts[1].partition(":")
            rem_hex, sep2, rem_port_hex = parts[2].partition(":")
            state = parts[3].upper()
            if not (sep1 and sep2) or len(state) != 2:
                return False
            try:
                local_port = int(local_port_hex, 16)
                rem_port = int(rem_port_hex, 16)
            except ValueError:
                return False
            if local_port == port:
                if state != "06":
                    return False
                has_time_wait = True
            elif rem_port == port:
                try:
                    loopback = (_is_loopback_proc_ip(local_hex, ipv6)
                                and _is_loopback_proc_ip(rem_hex, ipv6))
                except ValueError:
                    return False
                if loopback:
                    if state in {"01", "02", "03"}:
                        return False
                    if state == "06":
                        has_time_wait = True
    if not has_time_wait:
        return False
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe_sock:
            probe_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe_sock.bind(("127.0.0.1", port))
    except OSError:
        return False
    return True


def probe(rec, port):
    # Windows can take slightly over two seconds to report a refused loopback connection.
    connection = HTTPConnection("127.0.0.1", port, timeout=4 if WINDOWS else 2)
    timed_out = False
    try:
        connection.connect()
    except ConnectionRefusedError:
        return "stopped"
    except TimeoutError:
        timed_out = True
    except OSError:
        return "conflict"
    else:
        try:
            connection.sock.settimeout(2)
            connection.request("GET", PLAN["health"][rec.role], headers={"Connection": "close"})
            response = connection.getresponse()
            identity = {"X-App-Project": PLAN["project"]["id"], "X-App-Env": rec.env,
                        "X-App-Service": rec.data["template"]}
            if 200 <= response.status < 300 and all(response.getheader(k) == v for k, v in identity.items()):
                if response.length is not None:
                    response.read(min(response.length, 65536))
                return "healthy"
            return "conflict"
        except (OSError, HTTPException):
            return "conflict"
    finally:
        connection.close()
    return "stopped" if timed_out and linux_time_wait_only(port) else "conflict"


def status(rec):
    raw = rec.value("SERVER_PORT") or ""
    if not re.fullmatch("[0-9]{1,5}", raw) or not 0 < int(raw) < 65536:
        return dict(state="conflict", source="invalid_port")
    port = int(raw)
    health = probe(rec, port)
    code, output = invoke(rec, "status")
    pid = re.search(r"\bPID\s+([0-9]{1,10})\b", output)
    managed = code == 0 and pid and re.search(rf"\b{rec.env}\b", output)
    stopped = code in {0, 3} and re.search(r"\b(stopped|not running)\b", output, re.I)
    if not stopped and not managed:
        health = "conflict"
    if managed and health == "stopped":
        health = "conflict"
    source = "managed" if managed else "external" if health == "healthy" else "unknown"
    path = PLAN["project"]["public_path"] if rec.role == "frontend" else PLAN["health"][rec.role]
    return dict(state=health, source=source, port=port, pid=int(pid[1]) if managed else None,
                url=f"http://127.0.0.1:{port}{path}", login="unverified", chat="unverified")



def receipt(rec):
    folder = checked(ROOT, PLAN["components"][rec.role]["dir"])
    files = {
        "java": ["pom.xml", *sorted(p.relative_to(folder) for p in folder.glob("app-*/pom.xml"))],
        "python": ["pyproject.toml", "uv.lock"],
        "react": ["package.json", "package-lock.json"],
    }
    family = rec.data["template"].split("-")[0]
    digest = sha256()
    digest.update(encode([WINDOWS, rec.data["tools"]]))
    if family == "react":
        digest.update(read(checked(folder, ".npmrc")) or b"")
    elif family == "java":
        digest.update(read(checked(folder, ".mvn/maven-settings.xml")) or b"")
    for name in files["python" if family == "agent" else family]:
        content = read(checked(folder, name))
        if not content:
            return None
        digest.update(encode(str(name)))
        digest.update(content)
    return digest.hexdigest()


def runtime(rec, name):
    return checked(ROOT, f".runtime/{rec.role}-{rec.env}-{name}.json")


def inputs(rec):
    digest = sha256()
    digest.update(encode(rec.data))
    digest.update(encode({k: rec.value(k) for k in rec.items}))
    digest.update(encode(receipt(rec)))
    return digest.hexdigest()


def dependencies_present(rec):
    folder = checked(ROOT, PLAN["components"][rec.role]["dir"])
    template = rec.data["template"]
    if template == "react-frontend":
        modules = checked(folder, "node_modules")
        marker = ".windows-dependencies.json" if WINDOWS else ".linux-dependencies"
        return checked(modules, marker).is_file() and checked(modules, "vite/bin/vite.js").is_file()
    if template.startswith("java-"):
        return checked(folder, ".runtime/windows/maven-inputs" if WINDOWS else ".runtime/maven-inputs").is_file()
    if template.startswith("python-") or template == "agent":
        name = ".venv-windows" if WINDOWS and template != "agent" else ".venv"
        venv = Path(os.environ.get("SERVICE_VENV", folder / name)) if template == "python-service" else folder / name
        return (venv / ("Scripts/python.exe" if WINDOWS else "bin/python")).is_file()
    return True


def install(rec, check):
    key = receipt(rec)
    if not key:
        return "missing_lock"
    path = runtime(rec, "dependencies")
    previous = read(path)
    current = encode(key)
    if previous == current and dependencies_present(rec):
        return "installed"
    if check:
        return "install_required"
    if "install" not in rec.data["actions"] or invoke(rec, "install")[0] or receipt(rec) != key:
        return "install_failed"
    replace(ROOT, path, previous, current)
    return "installed"


def tools(rec):
    platform = "windows" if WINDOWS else "linux"
    return [i["name"] + " " + i["version"] for i in rec.data["tools"]
            if platform in i.get("platforms", [platform]) and not has_tool(i)]


def blockers(rec):
    def has_file(key):
        value = rec.value(key)
        folder = checked(ROOT, PLAN["components"][rec.role]["dir"])
        try:
            return value and config_path(folder, value).is_file()
        except ValueError:
            return False

    problems = [e["key"] for e in rec.events if e["status"] == "missing"]
    if rec.value("PROJECT_ID") != PLAN["project"]["id"]:
        problems.append("PROJECT_ID")
    if rec.value("DATABASE_TYPE") == "postgresql" and rec.value("DATABASE_SSL_MODE") in ("verify-ca", "verify-full"):
        if not has_file("DATABASE_SSL_ROOT_CERT"):
            problems.append("DATABASE_SSL_ROOT_CERT")
    if rec.value("AUTH_LOGIN_MODE") == "xinjing":
        if not has_file("XJ_PUBLIC_KEY_FILE"):
            problems.append("XJ_PUBLIC_KEY_FILE")
    if rec.value("DATABASE_TYPE") == "sqlite" and (set(PLAN["components"]) != {"agent"} or rec.env != "local"):
        problems.append("DATABASE_TYPE")
    return sorted(set(problems))


def dependencies(role):
    if role == "agent" and PLAN["wiring"].get("agent_bridge"):
        return ["backend"]
    if role == "frontend":
        owner = PLAN["wiring"].get("application", {}).get("session_owner")
        if owner:
            return [owner]
    return []


def check_or_install(rec, action):
    problems = blockers(rec)
    item = dict(state="ok", missing=problems, tools=tools(rec), database="unverified",
                login="unverified", chat="unverified",
                model="unconfigured" if any(e["status"] == "deferred" for e in rec.events) else "unverified")
    if rec.blocked or item["tools"] or (problems and action in ("start", "restart")):
        item.update(state="failed", dependencies="unverified")
    else:
        item["dependencies"] = install(rec, action == "check")
        if item["dependencies"] != "installed" or problems:
            item["state"] = "failed"
    return item



def collect(records, pending):
    """Prompt once per shared group. Process values and explicit blanks never get persisted."""
    changes = {}

    def configure(peer, key, value):
        peer.put(key, value, "configured", "terminal")
        changes[peer.role] = peer

    for role in pending:
        rec = records[role]
        if rec.blocked or rec.external:
            continue
        shared = PLAN["startup"]["shared_database"]
        values = {k: rec.value(k) for k in rec.items}
        for key, item in rec.items.items():
            if (item["required"] != "blocking" or key in rec.process or key in rec.values
                    or not applicable(item, PLAN, role, rec.env, values)):
                continue
            peers = [rec]
            if key in DB_KEYS and role in shared:
                peers = [records[r] for r in shared if r in records and not records[r].external]
            if key == "DATABASE_PASSWORD":
                for field in ("DATABASE_HOST", "DATABASE_PORT", "DATABASE_NAME", "DATABASE_USERNAME",
                              "DATABASE_SSL_MODE"):
                    if field in rec.process or field not in rec.items or field in rec.edits:
                        continue
                    default = rec.value(field)
                    # Only offer public suggestions. Never echo or replace a manual value.
                    if not default or any(default != p.items[field]["defaults"].get(p.env) for p in peers):
                        continue
                    proposed = input(f"{role} {field} [{default}] ").strip()
                    if proposed:
                        if not valid_value(rec.items[field], proposed):
                            raise ValueError("invalid database field")
                        for peer in peers:
                            configure(peer, field, proposed)
            label = f"{role} {key} ({item['purpose']}) "
            if item["sensitive"]:
                with warnings.catch_warnings():
                    warnings.simplefilter("error", getpass.GetPassWarning)
                    value = getpass.getpass(label)
            else:
                value = input(label)
            if not valid_value(item, value):
                raise ValueError("invalid input")
            for peer in peers:
                configure(peer, key, value)
    for rec in changes.values():
        if rec.state_original is not None:
            rec.state = dict(rec.previous)
        if rec.role not in pending and rec.original is not None:
            # The comparison may also project renames, new tokens or changed ports.
            # Only persist shared connection inputs into an existing unselected peer.
            rec.text = rec.original.decode("utf8")
            for key in list(rec.edits):
                if key in DB_KEYS and rec.edits[key] is not None and key not in rec.process:
                    continue
                del rec.edits[key]
                if rec.state_original is None:
                    rec.state["derived"].pop(key, None)
                    if key in rec.state["generated"]:
                        rec.state["generated"].remove(key)
        rec.state["pending"] = [k for k in rec.state.get("pending", []) if k not in rec.edits]
    if changes:
        commit(ROOT, PLAN, list(changes.values()))
    return changes


def logs(records):
    offsets = {}
    secrets = {r.value(k) for r in records.values() for k, item in r.items.items()
               if item["sensitive"] and r.value(k)}
    secrets = sorted(secrets, key=len, reverse=True)
    while True:
        for role in records:
            folder = checked(ROOT, Path(PLAN["components"][role]["dir"]) / ".runtime")
            if WINDOWS:
                folder = checked(folder, "windows")
            for path in folder.glob("*.log"):
                if path.is_symlink() or not path.is_file():
                    continue
                with path.open("rb") as stream:
                    size = path.stat().st_size
                    pos = offsets.get(path, max(0, size - 32768))
                    if pos > size:
                        pos = 0
                    offsets[path] = pos
                    if pos:
                        stream.seek(pos - 1)
                        if stream.read(1) != b"\n":
                            if not stream.readline().endswith(b"\n"):
                                continue
                            offsets[path] = stream.tell()
                    for line in stream:
                        if not line.endswith(b"\n"):
                            break
                        offsets[path] = stream.tell()
                        text = line.decode("utf8", "replace").rstrip()
                        for value in secrets:
                            text = text.replace(value, "[redacted]")
                        text = re.sub(r"Bearer\s+\S+", "Bearer [redacted]", text, flags=re.I)
                        text = re.sub(r"://[^/\s:@]+:[^/\s@]+@", "://[redacted]@", text)
                        text = re.sub(r"(password|passwd|secret|api[_-]?key|access[_-]?token|"
                                      r"refresh[_-]?token|bridge[_-]?token)(\s*[:=]\s*)\S+",
                                      r"\1\2[redacted]", text, flags=re.I)
                        print(f"[{role}] {text}", flush=True)
        if not offsets:
            return 1, dict(reason="尚无服务日志")
        time.sleep(0.5)


def run(args):
    docs = declarations()
    guard(ROOT, PLAN)
    action = args.action
    roles = args.roles
    if args.env == "production" and action not in ("check", "help"):
        raise ProtocolError("use the production deployment entry")
    if action in ("start", "restart"):
        selected = set(roles)
        for role in reversed(PLAN["components"]):
            if role in selected:
                selected.update(dependencies(role))
        roles = [k for k in PLAN["components"] if k in selected]
    if "APP_ENV_FILE" in os.environ and len(roles) > 1:
        raise ProtocolError("APP_ENV_FILE")
    records = {k: resolve(k, docs[k], args) for k in roles}
    changes = []
    states = {}
    if action in ("start", "restart", "stop", "status"):
        states = {k: status(rec) for k, rec in records.items()}
    if action in ("stop", "restart"):
        for role in reversed(args.roles):
            state = states[role]
            if state["source"] != "external" and state["state"] != "stopped":
                if invoke(records[role], "stop")[0]:
                    state["state"] = "failed"
                else:
                    states[role] = status(records[role])
    if action in ("status", "stop"):
        return int(any(s["state"] in ("failed", "conflict") for s in states.values())), {"services": states}
    if action == "logs":
        if args.json:
            raise ProtocolError("logs is a stream")
        return logs(records)
    for role, state in states.items():
        rec = records[role]
        if state["source"] == "managed" and state["state"] == "healthy":
            if read(runtime(rec, "inputs")) != encode(inputs(rec)):
                state["state"] = "restart_required"
    pending = [k for k in roles if not states or states[k]["state"] == "stopped"]
    # Include the other end of an explicit shared binding in the comparison.
    # It must never inherit a scoped external file or become a service to launch.
    peers = {"backend", "agent"} if PLAN["wiring"].get("agent_bridge") else set(PLAN["startup"]["shared_database"])
    if peers.intersection(roles):
        for peer in peers.difference(roles):
            records[peer] = resolve(peer, docs[peer], args)
    if pending and action != "check" and args.env == "local":
        writable = {k: docs[k] for k in records if records[k].external is None}
        if writable.keys() & set(roles):
            port_sources = {k: v for k, v in docs.items()
                            if k in writable or (k not in records and k in ("frontend", "backend", "agent"))}
            planned = sync(ROOT, PLAN, writable, apply=True, process=os.environ, selected=roles,
                           port_sources=port_sources,
                           external={k: r for k, r in records.items() if r.external is not None})
            changes.extend(e for r in planned.values() for e in r.events)
            for role, rec in planned.items():
                if role not in roles:
                    # Keep the complete projection for comparison and fresh-clone initialization.
                    records[role] = rec
                else:
                    records[role] = resolve(role, docs[role], args)
                    records[role].blocked = rec.blocked
    link(records, PLAN)
    if (pending and action != "check" and args.env == "local" and not args.json
            and sys.stdin.isatty() and sys.stderr.isatty() and not any(r.blocked for r in records.values())):
        for role in collect(records, pending):
            records[role] = resolve(role, docs[role], args)
        link(records, PLAN)
    for role in pending:
        rec = records[role]
        try:
            if rec.blocked:
                states[role] = dict(state="conflict", keys=[e["key"] for e in rec.events])
                continue
            if action not in ("check", "update") and any(
                    states[k]["state"] != "healthy" for k in dependencies(role)):
                states[role] = dict(state="blocked", requires=dependencies(role))
                continue
            info = states[role] = check_or_install(rec, action)
            if action == "update":
                previous = read(runtime(rec, "inputs"))
                info["restart_required"] = previous is not None and previous != encode(inputs(rec))
            if action in ("check", "update") or info["state"] == "failed":
                continue
            if "prepare" in rec.data["actions"]:
                terminal = not args.json and sys.stdin.isatty() and sys.stderr.isatty()
                if invoke(rec, "prepare", terminal)[0]:
                    info.update(state="failed", phase="prepare", remedy="核对目标批准、权限、迁移与首次开通")
                    continue
            if invoke(rec, "start")[0]:
                info.update(state="failed", phase="start")
                continue
            state = status(rec)
            if state["state"] != "healthy":
                info.update(state="failed", phase="probe")
                continue
            path = runtime(rec, "inputs")
            replace(ROOT, path, read(path), encode(inputs(rec)))
            states[role] = {**info, **state}
        except ProtocolError:
            raise
        except (OSError, ValueError, subprocess.SubprocessError):
            states[role] = dict(state="failed", remedy="核对工具、依赖与服务状态")
    failed = any(s["state"] not in ("ok", "healthy") for s in states.values())
    return int(failed), dict(services=states, changes=changes, environment=args.env)


if __name__ == "__main__":
    sys.exit(dispatch())
