"""Public project defaults and private Git boundary. Also shipped beside startup.py."""
import os
import json
import re
import secrets
import tempfile
from contextlib import contextmanager
from pathlib import Path
import subprocess

if __package__:
    from .startup_contract import DB_KEYS, ENVIRONMENTS, assignment, effective, parse_env, valid_value, unique
else:
    from startup_contract import DB_KEYS, ENVIRONMENTS, assignment, effective, parse_env, valid_value, unique


def checked(root, relative):
    path = root
    rel = Path(relative)
    if rel.is_absolute() or rel.anchor or ".." in rel.parts:
        raise ValueError("配置路径越界")
    for segment in rel.parts:
        path /= segment
        if path.is_symlink() or path.is_junction():
            raise ValueError("禁止链接 " + str(relative))
    return path


class GitBoundaryError(ValueError):
    """Only fixed diagnostics and known project paths may cross the CLI boundary."""

    def __init__(self, code, name=None):
        self.code = code
        messages = {
            "git_unavailable": "Git 检查失败，请检查 Git 安装、命令路径和当前项目索引",
            "git_root": "Git 根目录无效，源码部署请使用原生部署入口",
            "tracked_private": f"{name or '私有路径'} 已跟踪，请核查索引与历史后人工处理",
            "not_ignored": f"{name} 未忽略，请修复对应 .gitignore",
        }
        super().__init__(messages[code])


def guard(root, plan):
    """Check the real index and effective ignore rules even before private files exist."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")

    def run(*args, data=None, codes=(0,)):
        try:
            proc = subprocess.run(["git", *args], input=data, cwd=root, env=env, capture_output=True)
        except OSError:
            proc = None
        if proc is None or proc.returncode not in codes:
            raise GitBoundaryError("git_unavailable") from None
        return proc.stdout

    if not (root / ".git").exists() or run("rev-parse", "--show-prefix").strip():
        raise GitBoundaryError("git_root")
    paths = []
    managed_dirs = set()
    for folder in dict.fromkeys([".", *(p["dir"] for p in plan["components"].values())]):
        managed_dirs.update(Path(folder) / name for name in (".startup", ".runtime"))
        for name in (".env", ".env.local", ".env.test", ".env.production",
                     ".startup/sync.lock", ".startup/pending.json",
                     *(f".startup/sync-{e}.json" for e in ENVIRONMENTS), ".runtime/receipts.json",
                     *(f".startup/targets/{e}.json" for e in ENVIRONMENTS)):
            paths.append(checked(root, Path(folder) / name).relative_to(root).as_posix())
    for role in plan["components"]:
        for env_name in ENVIRONMENTS:
            for kind in ("dependencies", "inputs"):
                name = f".runtime/{role}-{env_name}-{kind}.json"
                paths.append(checked(root, name).relative_to(root).as_posix())
    for raw in run("ls-files", "--cached", "-z").split(b"\0"):
        path = Path(os.fsdecode(raw))
        if any(p.casefold() in {".startup", ".runtime"} or
               (p.casefold().startswith(".env") and p != ".env.example") for p in path.parts):
            name = path.as_posix()
            if name not in paths:
                name = next((d.as_posix() for d in managed_dirs if path.is_relative_to(d)), None)
            raise GitBoundaryError("tracked_private", name)
    data = b"".join(os.fsencode(p) + b"\0" for p in paths)
    ignored = run("check-ignore", "--no-index", "-z", "--stdin", data=data, codes=(0, 1))
    missing = set(paths) - {os.fsdecode(p) for p in ignored.split(b"\0")}
    if missing:
        raise GitBoundaryError("not_ignored", min(missing))


def derived(plan, role, env, ports=None):
    project, parts, wiring = plan["project"], plan["components"], plan["wiring"]
    app = wiring.get("application", {})
    light = app.get("session_owner") == "agent"
    bridge = bool(wiring.get("agent_bridge"))
    project_id = project["id"]
    name = project_id + "-" + role
    ns = project_id.replace("-", "_")
    ports = ports or {k: str(v["ports"]["http"]) for k, v in parts.items()}
    database = ns + "_" + ("prod" if env == "production" else env)
    values = dict(project_id=project_id, service_name=name, agent_id=project_id + "-agent",
                  public_path=project["public_path"], server_port=str(ports[role]),
                  cookie_path=project["public_path"] + "api", database_name=database, database_user=database,
                  database_type=plan["startup"].get("storage", {}).get(role, "postgresql"),
                  target_file=f".startup/targets/{env}.json", cache_prefix=f"{name}:{env}:",
                  metrics_namespace=ns, bridge_enabled=str(bridge).lower(), light_enabled=str(light).lower(),
                  login_mode=app.get("login_mode", "local"), agent_prefix="/api/agent" if light else "/api",
                  agent_auth="development" if env == "local" and not (bridge or light) else "required",
                  bridge_cookie=f"app_session_{project_id}-backend_{env}")
    if values["database_type"] == "sqlite" and env != "local":
        values["database_type"] = "postgresql"
    if env == "local":
        if "frontend" in parts:
            suffix = "" if str(ports["frontend"]) == "80" else ":" + str(ports["frontend"])
            values["web_origins"] = f"http://127.0.0.1{suffix},http://localhost{suffix}"
        for key, target in {"api_proxy": "agent" if light else "backend",
                            "agent_proxy": "agent", "bridge_base_url": "backend"}.items():
            if target in parts:
                values[key] = f"http://127.0.0.1:{ports[target]}"
    return values


def applicable(item, plan, role, env, values=None, target="native", action="start"):
    wiring = plan["wiring"]
    app = wiring.get("application", {})
    owner = app.get("session_owner", "backend" if wiring.get("agent_bridge") else "none")
    context = dict(bridge=str(bool(wiring.get("agent_bridge"))).lower(),
                   light=str(owner == "agent").lower(), role=role, environment=env,
                   session_owner=owner, login_mode=app.get("login_mode", "local"), target=target)
    if values is not None:
        context.update(storage=values.get("DATABASE_TYPE", "none"), cache=values.get("CACHE_TYPE", "database"),
                       first_visit=values.get("XJ_FIRST_VISIT", "pending"), action=action,
                       migration_mode=values.get("DATABASE_MIGRATION_MODE", "validate"))
    return all(k not in context or context[k] in choices for k, choices in item["when"].items())


def configure(data, plan, role):
    for env in ENVIRONMENTS:
        values = derived(plan, role, env)
        for item in data["inputs"]:
            if "derive" in item:
                value = values.get(item["derive"])
                if value is None:
                    item["defaults"].pop(env, None)
                else:
                    item["defaults"][env] = value
            if item["key"] == "XJ_ENTRY_ENABLED":
                item["defaults"][env] = str(values["login_mode"] == "xinjing").lower()
            if item["key"] == "XJ_FIRST_VISIT" and values["login_mode"] == "xinjing":
                item["defaults"].setdefault(env, "pending")
    return data


def entries(data, plan, role, env):
    for group, items in (("框架配置", data["inputs"]), ("业务配置", data["business_inputs"])):
        for item in items:
            if item["scope"] != "first_admin" and applicable(item, plan, role, env):
                yield item.get("group", group), item


def render(data, plan, role, env, overrides=None):
    lines = []
    previous = None
    for group, item in entries(data, plan, role, env):
        if previous != group:
            lines.append(f"\n# ===== {group} =====")
            previous = group
        key = item["key"]
        value = (overrides or {}).get(key, item["defaults"].get(env))
        lines.append("# " + item["purpose"])
        lines.append(assignment(key, value) if value is not None else "# " + key + "=")
    return "\n".join(lines).lstrip() + "\n"



def read(path):
    if path.is_symlink() or path.is_junction() or (path.exists() and not path.is_file()):
        raise ValueError("配置文件不是普通文件")
    return path.read_bytes() if path.exists() else None


class Local:
    """One component, one environment. Raw values stay here, never in a change report."""
    def __init__(self, root, plan, role, data, env, process, external=None):
        self.role, self.env, self.data, self.plan = role, env, data, plan
        self.external = external
        folder = Path(plan["components"][role]["dir"])
        self.path = external if external is not None else checked(root, folder / (".env." + env))
        self.original = read(self.path)
        if external is not None and self.original is None:
            raise ValueError(f"{role} APP_ENV_FILE 不可读")
        self.text = (self.original or b"").decode("utf-8")
        self.values = parse_env(self.text)
        app = plan["wiring"].get("application", {})
        if app.get("login_mode") == "xinjing" and app.get("session_owner") == role:
            self.process = process
        else:
            self.process = {k: v for k, v in process.items()
                            if k != "AUTH_LOGIN_MODE" and not k.startswith("XJ_")}
        self.items = {i["key"]: i for _, i in entries(data, plan, role, env)}
        self.events = []
        self.blocked = False
        self.edits = {}
        self.to_generate = set()
        self.state = {"derived": {}, "generated": [], "pending": []}
        self.state_path = checked(root, folder / ".startup" / f"sync-{env}.json")
        self.state_original = read(self.state_path) if external is None else None
        self.previous = json.loads(self.state_original, object_pairs_hook=unique) if self.state_original else {}
        self.state["generated"] = self.previous.get("generated", []).copy()

    def report(self, key, status, remedy="核对当前环境文件", source="file", block=False):
        self.events.append(dict(module=self.role, environment=self.env, key=key, status=status,
                                source=source, remedy=remedy))
        self.blocked |= block

    def value(self, key, *, process=True):
        default = self.items.get(key, {}).get("defaults", {}).get(self.env)
        return effective(key, self.process if process else {}, self.values, default)

    def put(self, key, value, reason, source="declaration"):
        self.edits[key] = value
        self.values[key] = value
        self.report(key, reason, "同步后按需重启", source)

    def compare(self, ports):
        self.state["derived"] = self.previous.get("derived", {}).copy()
        suggestions = derived(self.plan, self.role, self.env, ports)
        for key, item in self.items.items():
            old = item.get("renamed_from")
            if old in self.values:
                if key in self.values:
                    self.report(key, "rename_conflict", "保留新旧键，人工核对", block=True)
                    continue
                self.text = re.sub(rf"(?m)^([ \t]*){old}([ \t]*=)", rf"\g<1>{key}\g<2>", self.text)
                self.values[key] = self.values.pop(old)
                self.report(key, "rename")
            rule = item.get("derive")
            value = suggestions.get(rule) if rule else item["defaults"].get(self.env)
            if key in self.values:
                if rule and value is not None and self.values[key] != value:
                    if self.state["derived"].get(key) == self.values[key]:
                        self.put(key, value, "derive")
                        self.state["derived"][key] = value
                    else:
                        self.report(key, "custom", "已保留，核对关联配置")
                elif not rule and value is not None and self.values[key] != value:
                    self.report(key, "different_default", "保留当前值")
            elif value is not None:
                self.put(key, value, "derive" if rule else "default")
                if rule:
                    self.state["derived"][key] = value
            elif not re.search(rf"(?m)^# {key}=", self.text):
                self.edits[key] = None
                self.report(key, "placeholder", "按需填写", "declaration")
        for key in self.values.keys() - self.items.keys():
            self.report(key, "unknown", "保留原键，核对声明")

    def missing(self):
        values = {k: self.value(k) for k in self.items}
        for key, item in self.items.items():
            if not applicable(item, self.plan, self.role, self.env, values):
                continue
            value = values[key]
            if key in self.to_generate or (value is not None and valid_value(item, value)):
                continue
            if item["required"] == "optional" and value is None:
                continue
            deferred = item["required"] == "deferred" and self.env != "production"
            if key not in self.values:
                self.state["pending"].append(key)
            self.report(key, "deferred" if deferred else "missing", item["remedy"],
                        "process" if key in self.process else "file")


def plan_local(root, plan, declarations, env="local", process=None, *, apply=False, port_sources=None, external=None):
    guard(root, plan)
    records = {role: Local(root, plan, role, data, env, process or {})
               for role, data in declarations.items()}
    ports = {k: str(v["ports"]["http"]) for k, v in plan["components"].items()}
    # Read persisted peer ports without planning writes or launching those services.
    for role, data in (port_sources or declarations).items():
        rec = records.get(role) or Local(root, plan, role, data, env, {})
        stored = rec.values.get("SERVER_PORT")
        if stored and stored != rec.previous.get("derived", {}).get("SERVER_PORT") and valid_value(
                rec.items["SERVER_PORT"], stored):
            ports[role] = stored
    for role, rec in (external or {}).items():
        stored = rec.values.get("SERVER_PORT")
        if stored and valid_value(rec.items["SERVER_PORT"], stored):
            ports[role] = stored
    for rec in records.values():
        rec.compare(ports)
    link({**records, **(external or {})}, plan, prepare=env == "local", generate=apply)
    for rec in records.values():
        rec.missing()
    return records


def updated(rec):
    newline = "\r\n" if "\r\n" in rec.text else "\n"
    if rec.original is None:
        return render(rec.data, rec.plan, rec.role, rec.env, rec.edits).encode("utf8")
    text = rec.text
    for key, value in rec.edits.items():
        line = "# " + key + "=" if value is None else assignment(key, value)
        pattern = rf"(?m)^[ \t]*{key}[ \t]*=[^\r\n]*"
        if not re.search(pattern, text):
            pattern = rf"(?m)^# {key}=[^\r\n]*"
        text, count = re.subn(pattern, lambda _: line, text, count=1)
        if not count:
            if text and not text.endswith("\n"):
                text += newline
            text += "# " + rec.items[key]["purpose"] + newline + line + newline
    return text.encode("utf8")


def encode(data):
    return (json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()


def replace(root, path, expected, content):
    """Stage inside the ignored state directory. Never truncate or follow a link."""
    path = checked(root, path.relative_to(root))
    if content == expected:
        return
    directory = checked(root, ".startup")
    directory.mkdir(exist_ok=True)
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as f:
        temporary = Path(f.name)
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    try:
        if read(checked(root, path.relative_to(root))) != expected:
            raise ValueError(f"{path.name} 同步期间发生变化，请核对后重试")
        if expected is None:
            os.link(temporary, path)
        else:
            temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def locked(root):
    path = checked(root, ".startup/sync.lock")
    path.parent.mkdir(exist_ok=True)
    with path.open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError("另一个配置同步正在运行，或目录不可写") from None
        yield


def commit(root, plan, records):
    if any(r.blocked for r in records):
        return
    records = [r for r in records if r.external is None]
    if not records:
        return
    guard(root, plan)
    with locked(root):
        _write_changes(root, plan, records)


def _write_changes(root, plan, records):
    journal = checked(root, ".startup/pending.json")
    previous = read(journal)
    if previous is not None:
        allowed = {(Path(part["dir"]) / path).as_posix()
                   for part in plan["components"].values() for env in ENVIRONMENTS
                   for path in (".env." + env, f".startup/sync-{env}.json")}
        # Recompute from current files. Never replay paths or values from the journal.
        paths = json.loads(previous)
        if not isinstance(paths, list) or not set(paths).issubset(allowed):
            raise ValueError("同步中断记录与项目不符，请人工核对")
        records[0].report("SYNC", "recovered", "已按当前文件重新比较")
    writes = []
    for rec in records:
        if read(rec.path) != rec.original or read(rec.state_path) != rec.state_original:
            raise ValueError(f"{rec.role} 文件已变化，请重新运行同步")
        for path, before, after in ((rec.path, rec.original, updated(rec)),
                                    (rec.state_path, rec.state_original, encode(rec.state))):
            if before != after:
                writes.append((path, before, after))
    if not writes and previous is None:
        return
    marker = encode([p.relative_to(root).as_posix() for p, _, _ in writes])
    replace(root, journal, previous, marker)
    for path, before, after in writes:
        replace(root, path, before, after)
    if read(journal) != marker:
        raise ValueError("同步中断记录发生变化，请复查")
    if journal.exists():
        journal.unlink()


def sync(root, plan, declarations, apply=False, process=None, *, selected=None, port_sources=None, external=None):
    records = plan_local(root, plan, declarations, process=process, apply=apply,
                         port_sources=port_sources, external=external)
    if apply:
        selected = set(records) if selected is None else set(selected)
        pending = [rec for role, rec in records.items() if role in selected]
        # Only create missing deployment files. Never synchronize existing deployment inputs.
        for env in ("test", "production"):
            for role, data in declarations.items():
                if role not in selected:
                    continue
                folder = Path(plan["components"][role]["dir"])
                if checked(root, folder / (".env." + env)).exists():
                    continue
                rec = Local(root, plan, role, data, env, {})
                rec.compare(None)
                rec.missing()
                pending.append(rec)
        if not any(rec.blocked for rec in records.values()):
            commit(root, plan, pending)
    return records


def link(records, plan, *, prepare=False, generate=False):
    """Compare effective inputs before any service action. Only copy persisted local values."""
    def conflict(group, key, reason="conflict"):
        for rec in group:
            rec.report(key, reason, "核对同库、项目和桥接两端配置", block=True)

    def share(group, key):
        if len(group) < 2:
            return
        persisted = {r.values[key] for r in group if key in r.values and key not in r.edits}
        if len(persisted) == 1 and prepare:
            value = next(iter(persisted))
            if value and all(valid_value(r.items[key], value) for r in group):
                for rec in group:
                    if rec.external is None and (key not in rec.values or key in rec.edits):
                        rec.put(key, value, "shared", "peer")
                        rec.state["derived"].pop(key, None)
        # An explicit blank is not a missing field which terminal input can fill.
        blank_peer = key in DB_KEYS and "" in persisted and any(key not in r.values for r in group)
        if blank_peer or len(persisted) > 1 or len({r.value(key) for r in group if r.value(key) is not None}) > 1:
            conflict(group, key)

    db = [records[k] for k in plan["startup"]["shared_database"] if k in records]
    if len(db) > 1:
        for key in DB_KEYS:
            share(db, key)
        if any(r.value("DATABASE_TYPE") != "postgresql" for r in db):
            conflict(db, "DATABASE_TYPE")
    bridge = [records[k] for k in ("backend", "agent") if k in records] if plan["wiring"].get("agent_bridge") else []
    if len(bridge) == 2:
        identities = [r.value(k) for r, k in zip(bridge, ("AGENT_BRIDGE_APP_ID", "AGENT_ID"))]
        if identities[0] != identities[1]:
            conflict(bridge, "AGENT_ID")
    for rec in records.values():
        if (rec.value("DATABASE_TYPE") == "sqlite"
                and (set(plan["components"]) != {"agent"} or rec.env != "local")
                and not any(e["key"] == "DATABASE_TYPE" and e["status"] == "conflict" for e in rec.events)):
            rec.report("DATABASE_TYPE", "conflict", "仅独立本地 Agent 可使用 SQLite", block=True)
        for key, item in rec.items.items():
            if item.get("generate") and key in rec.state["generated"] and not rec.values.get(key):
                rec.report(key, "lost", "已建立密钥缺失，请确认恢复或显式轮换", block=True)
    if bridge:
        share(bridge, "AGENT_BRIDGE_TOKEN")
    if not prepare:
        return
    common = None
    for rec in records.values():
        if rec.external is not None:
            continue
        for key, item in rec.items.items():
            rule = item.get("generate")
            if not rule:
                continue
            if key not in rec.values and key not in rec.process and not rec.blocked:
                if rule == "bridge" and any(r.external is not None or
                                            (key in r.values and not r.values[key]) for r in bridge):
                    continue
                if not generate:
                    rec.to_generate.add(key)
                    rec.report(key, "generate", "同步后按需重启", "local")
                    continue
                if rule == "bridge" and common is None:
                    common = secrets.token_urlsafe(48)
                rec.put(key, common if rule == "bridge" else secrets.token_urlsafe(48), "generate", "local")
            if rec.values.get(key) and key not in rec.state["generated"]:
                rec.state["generated"].append(key)
