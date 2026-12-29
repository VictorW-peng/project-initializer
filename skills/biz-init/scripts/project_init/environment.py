"""Public project defaults and private Git boundary. Also shipped beside startup.py."""
import os
from pathlib import Path
import subprocess

if __package__:
    from .startup_contract import ENVIRONMENTS, assignment
else:
    from startup_contract import ENVIRONMENTS, assignment


def checked(root, relative):
    path = root
    if Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise ValueError("配置路径越界")
    for segment in Path(relative).parts:
        path /= segment
        if path.is_symlink() or path.is_junction():
            raise ValueError("禁止链接 " + str(relative))
    return path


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
            raise ValueError("Git 检查失败，请检查 Git 和当前项目索引") from None
        return proc.stdout

    if not (root / ".git").exists() or run("rev-parse", "--show-prefix").strip():
        raise ValueError("Git 根目录无效，源码部署请使用原生部署入口")
    paths = []
    for folder in dict.fromkeys([".", *(p["dir"] for p in plan["components"].values())]):
        for name in (".env", ".env.local", ".env.test", ".env.production",
                     ".startup/sync.json", ".startup/pending.json", ".runtime/receipts.json",
                     *(f".startup/targets/{e}.json" for e in ENVIRONMENTS)):
            paths.append(checked(root, Path(folder) / name).relative_to(root).as_posix())
    for raw in run("ls-files", "--cached", "-z").split(b"\0"):
        path = Path(os.fsdecode(raw))
        if any(p.casefold() in {".startup", ".runtime"} or
               (p.casefold().startswith(".env") and p != ".env.example") for p in path.parts):
            raise ValueError(f"{path.as_posix()} 已跟踪，请核查索引与历史后人工处理")
    data = b"".join(os.fsencode(p) + b"\0" for p in paths)
    ignored = run("check-ignore", "--no-index", "-z", "--stdin", data=data, codes=(0, 1))
    missing = set(paths) - {os.fsdecode(p) for p in ignored.split(b"\0")}
    if missing:
        raise ValueError(f"{sorted(missing)[0]} 未忽略，请修复对应 .gitignore")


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
