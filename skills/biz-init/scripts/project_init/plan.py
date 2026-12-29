"""Resolve CLI inputs once, and reuse the same invariants for doctor and add."""
from pathlib import Path
import re

from . import __version__
from .common import LEGACY_TEMPLATES, contract
from .source import public_url, required

FRONTENDS = ("react-frontend", "none")
BACKENDS = ("java-backend", "python-backend", "java-service", "python-service", "none")
BASES = (
    "java-react", "python-react",
    "java-backend", "python-backend", "react-frontend",
    "java-service", "python-service", "none",
)
CAPABILITIES = ("agent", "algorithm")
SERVICES_DIR = "services"
DEFAULT_PORTS = {
    "frontend": 15010,
    "java-backend": 15011,
    "python-backend": 15012,
    "java-service": 15013,
    "python-service": 15014,
    "algorithm": 15015,
    "agent": 15016,
}
LIGHT_PREFIX = "/api/agent"
START_ORDER = ("algorithm", "backend", "agent", "frontend")
MANIFEST = "project-manifest.json"
AGENT_ENTRIES = ("drawer", "page", "panel", "widget", "api")
ID = r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*"
LEGACY_ID = r"[a-z0-9]+(?:-[a-z0-9]+)*"
COMMIT_SHA = r"[0-9a-f]{40}|[0-9a-f]{64}"
VERSION = r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}"


def loopback_origins(port: int) -> tuple[str, str]:
    suffix = "" if port == 80 else f":{port}"
    return f"http://127.0.0.1{suffix}", f"http://localhost{suffix}"


def derive_id(name: str, target: Path) -> str | None:
    if re.fullmatch(ID, target.name):
        return target.name
    for value in (name, target.name):
        if value.isascii():
            slug = re.sub("[^a-z0-9]+", "-", value.lower()).strip("-")
            if slug and re.fullmatch(ID, slug):
                return slug
    return None


def _resolve_roles(base, frontend, backend, capabilities, legacy_base):
    if legacy_base is not None:
        if legacy_base not in LEGACY_TEMPLATES:
            raise ValueError(f"不支持的历史底座 {legacy_base}")
        roles = {"frontend": legacy_base, "backend": legacy_base}
    else:
        if base is not None and (frontend is not None or backend is not None):
            raise ValueError("不能同时指定 --base 与 --frontend/--backend")
        if base is not None:
            if base not in BASES:
                raise ValueError("底座、布局或模板源模式无效")
            if base == "java-react":
                frontend, backend = "react-frontend", "java-backend"
            elif base == "python-react":
                frontend, backend = "react-frontend", "python-backend"
            elif base == "react-frontend":
                frontend, backend = "react-frontend", "none"
            elif base == "none":
                frontend, backend = "none", "none"
            else:
                frontend, backend = "none", base
        else:
            frontend = "none" if frontend is None else frontend
            backend = "none" if backend is None else backend
        if frontend not in FRONTENDS or backend not in BACKENDS:
            raise ValueError("前端基座或业务后端选项无效")
        roles = {}
        if frontend != "none":
            roles["frontend"] = frontend
        if backend != "none":
            roles["backend"] = backend
    for cap in CAPABILITIES:
        if cap in capabilities:
            roles[cap] = "python-service" if cap == "algorithm" else cap
    if not roles:
        raise ValueError("至少需要选择一个组件（前端基座、业务后端或扩展能力）")
    return roles


def _default_port(role: str, template: str) -> int:
    if role == "backend":
        if template in DEFAULT_PORTS:
            return DEFAULT_PORTS[template]
        return 8080 if template.startswith("java") else 8000
    if role == "frontend":
        return 8001 if template in LEGACY_TEMPLATES else DEFAULT_PORTS["frontend"]
    return DEFAULT_PORTS[role]


def project_plan(target: Path, name: str, base: str | None = None, capabilities=(), project_id=None,
                 version="0.1.0", layout="monorepo", public_path=None, ports=None,
                 source_mode="local", *, frontend: str | None = None, backend: str | None = None,
                 services_dir: str = SERVICES_DIR, legacy_base: str | None = None,
                 legacy_id: bool = False, agent_entries=None, login_mode="local") -> dict:
    if not isinstance(name, str) or not name.strip() or not name.isprintable():
        raise ValueError("请提供有效的 --name")
    if project_id is None:
        project_id = derive_id(name, target)
    id_pattern = LEGACY_ID if legacy_id else ID
    if not isinstance(project_id, str) or not re.fullmatch(id_pattern, project_id):
        raise ValueError("请用 --project-id 指定小写字母开头的 ASCII kebab-case 项目标识")
    if not isinstance(version, str) or not re.fullmatch(VERSION, version):
        raise ValueError("--version 应为 X.Y.Z")
    if layout not in ("flat", "monorepo") or source_mode not in ("local", "git"):
        raise ValueError("底座、布局或模板源模式无效")
    if not isinstance(capabilities, (tuple, list)) or any(c not in CAPABILITIES for c in capabilities):
        raise ValueError("能力必须为 agent、algorithm 的列表")
    if len(set(capabilities)) != len(capabilities):
        raise ValueError("不能重复选择同一能力")
    roles = _resolve_roles(base, frontend, backend, capabilities, legacy_base)
    if roles.get("backend") == "python-backend" and len(project_id + "-backend") > 128:
        raise ValueError("Python 应用 --project-id 最多 120 个字符，追加 -backend 后 APP__SERVICE_NAME 最多 128 个字符")
    web = "frontend" in roles
    if not web and public_path is not None:
        raise ValueError("无前端不能传入 --public-path")
    path = "/" if public_path is None else public_path
    if not isinstance(path, str) or not re.fullmatch(r"/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]*", path):
        raise ValueError("--public-path 应为 / 或 /tools/ 等合法绝对路径")
    path = path.rstrip("/") + "/"
    if layout == "flat" and (len(roles) != 1 or "frontend" in roles or "algorithm" in roles):
        raise ValueError("flat 仅允许单一无前端服务（java-backend、python-backend、java-service、python-service、agent）")
    if ports is None:
        ports = {}
    if not isinstance(ports, dict) or ports.keys() - roles.keys():
        raise ValueError("端口必须对应已选择的组件")
    components, used, standards = {}, {}, set()
    for role, template in roles.items():
        port = ports.get(role, _default_port(role, template))
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError(f"{role} 端口超出整数范围 1–65535")
        if port in used:
            raise ValueError(f"{role} 和 {used[port]} 端口冲突 {port}")
        used[port] = role
        standards.update(contract(template)["standards"])
        comp_dir = "." if layout == "flat" else (f"{services_dir}/{role}" if services_dir else role)
        components[role] = {"template": template, "dir": comp_dir,
                            "ports": {"http": port}, "source_commit": None}
    wired = web and "agent" in roles
    wiring = {"agent": wired}
    if roles.get("frontend") == "react-frontend" and roles.get("backend") in ("java-backend", "python-backend"):
        wiring["application"] = {"session_owner": "backend", "entry": "business", "api_target": "backend"}
    if "agent" not in roles:
        if agent_entries is not None:
            raise ValueError("--agent-entry 需要选择 agent")
    else:
        application = roles.get("backend") in ("java-backend", "python-backend")
        if agent_entries is None:
            agent_entries = ["drawer" if application else "page"] if web else ["api"]
        if (not isinstance(agent_entries, list) or not agent_entries
                or any(e not in AGENT_ENTRIES for e in agent_entries)
                or len(set(agent_entries)) != len(agent_entries)):
            raise ValueError("agent_entries 必须是非空且不重复的入口列表")
        if "api" in agent_entries and len(agent_entries) != 1:
            raise ValueError("仅 API 与网页入口互斥")
        if "api" not in agent_entries:
            if not web:
                raise ValueError("聊天入口需要 React 前端")
            components["agent"]["frontend_dir"] = f"{components['frontend']['dir']}/src/modules/agent"
        wiring["agent_entries"] = agent_entries
        if application:
            wiring["agent_bridge"] = "backend"
        elif roles.get("frontend") == "react-frontend" and "backend" not in roles:
            entry = "chat" if agent_entries == ["page"] else "business"
            wiring["application"] = {"session_owner": "agent", "api_target": "agent", "entry": entry}
        if wired:
            wiring["agent_proxy"] = "agent"
    if login_mode not in ("local", "xinjing"):
        raise ValueError("--login-mode 仅支持 local 或 xinjing")
    if login_mode == "xinjing":
        if "application" not in wiring:
            raise ValueError("--login-mode xinjing 需要 React 与唯一的应用会话服务")
        wiring["application"]["login_mode"] = login_mode
    return {
        "schema_version": 1,
        "initializer": {"created_version": __version__, "current_version": __version__},
        "project": {"id": project_id, "name": name.strip(), "version": version,
                    "layout": layout, "public_path": path},
        "sources": {"mode": source_mode, "repos": {}},
        "components": components, "standards": sorted(standards), "wiring": wiring,
    }


def is_light(manifest: dict) -> bool:
    return manifest["wiring"].get("application", {}).get("session_owner") == "agent"


def runtime_records(manifest: dict):
    """Only validated constants, role names, paths and integer ports enter shell templates."""
    for role in START_ORDER:
        if role not in manifest["components"]:
            continue
        part = manifest["components"][role]
        template = part["template"]
        runtime = contract(template)["runtime"]
        if template in LEGACY_TEMPLATES:
            runtime = runtime[role]
        health = LIGHT_PREFIX + "/health" if role == "agent" and is_light(manifest) else runtime["health_path"]
        if role == "frontend":
            health = manifest["project"]["public_path"].rstrip("/") + health
        if not re.fullmatch(r"/[A-Za-z0-9_./-]*", health):
            raise ValueError(f"{role} 健康检查路径非法")
        yield role, part["dir"], template, part["ports"]["http"], health


def startup_plan(plan, database_type=None, separate=False):
    parts = plan["components"]
    backend = parts.get("backend", {}).get("template")
    storage = {}
    if backend in ("java-backend", "python-backend"):
        if database_type not in (None, "postgresql") and not (database_type == "oracle" and backend == "python-backend"):
            raise ValueError("应用数据库类型不支持")
        storage["backend"] = database_type or "postgresql"
    if "agent" in parts:
        storage["agent"] = "postgresql" if storage else database_type or "postgresql"
        if storage["agent"] != "postgresql" and not (
                storage["agent"] == "sqlite" and set(parts) == {"agent"}):
            raise ValueError("仅独立本地 Agent 可选择 SQLite")
    if database_type is not None and not storage:
        raise ValueError("无库服务不能设置数据库")
    shared = storage == {"backend": "postgresql", "agent": "postgresql"}
    if type(separate) is not bool or (separate and not shared):
        raise ValueError("独立库选项只适用于应用与 Agent 同用 PostgreSQL")
    return {"schema_version": 2, "storage": storage, "separate_agent_db": separate,
            "shared_database": ["backend", "agent"] if shared and not separate else []}


def replan(old: dict, extra=None, port=None, agent_entries=None) -> dict:
    if extra != "agent" and agent_entries is not None:
        raise ValueError("--agent-entry 仅能用于追加 agent")
    if extra != "agent":
        agent_entries = old["wiring"].get("agent_entries")
    p, parts = old["project"], old["components"]
    backend_tpl = parts["backend"]["template"] if "backend" in parts else "none"
    frontend_tpl = parts["frontend"]["template"] if "frontend" in parts else "none"
    legacy_base = backend_tpl if backend_tpl in LEGACY_TEMPLATES else None
    caps = [k for k in CAPABILITIES if k in parts]
    ports = {k: comp["ports"]["http"] for k, comp in parts.items()}
    if extra:
        if p["layout"] == "flat":
            raise ValueError("flat 项目不可追加能力")
        if extra in caps:
            raise ValueError(f"{extra} 已安装")
        caps.append(extra)
        if port is not None:
            ports[extra] = port
    services_dir = SERVICES_DIR
    if p["layout"] == "monorepo" and parts:
        first_role, first_part = next(iter(parts.items()))
        if isinstance(first_part, dict) and first_part.get("dir") == first_role:
            services_dir = ""
    kwargs = {"legacy_base": legacy_base} if legacy_base else {"frontend": frontend_tpl, "backend": backend_tpl}
    plan = project_plan(
        Path("."), p["name"], None, caps, p["id"], p["version"], p["layout"],
        p["public_path"] if "frontend" in parts else None, ports,
        old["sources"]["mode"], services_dir=services_dir, legacy_id=True, agent_entries=agent_entries,
        login_mode=old["wiring"].get("application", {}).get("login_mode", "local"), **kwargs,
    )
    if "startup" in old:
        previous = old["startup"]
        if previous == {"schema_version": 1}:
            plan["startup"] = previous.copy()
        else:
            storage = previous["storage"]
            target = storage.get("backend", storage.get("agent"))
            separate = previous["separate_agent_db"]
            if previous != startup_plan(old, target, separate):
                raise ValueError("不支持的 startup 声明或同库关系")
            plan["startup"] = startup_plan(plan, target, separate)
    # Replanning an existing project must never upgrade its generated assets.
    if "initializer" not in old:
        del plan["initializer"]
    else:
        info = old["initializer"]
        if not isinstance(info, dict) or info.get("current_version") != __version__:
            raise ValueError("不支持的 initializer.current_version")
        if not re.fullmatch(VERSION, info.get("created_version", "")):
            raise ValueError("无效的 initializer.created_version")
        plan["initializer"] = info.copy()
    return plan


def validate_manifest(m: dict) -> None:
    if type(m.get("schema_version")) is not int or m["schema_version"] != 1:
        raise ValueError("不支持的 schema_version")
    expected = replan(m)
    for field in ("project", "standards", "wiring"):
        if m[field] != expected[field]:
            raise ValueError(f"项目清单 {field} 与组件不一致")
    repos = m["sources"]["repos"]
    if not isinstance(repos, dict) or m["components"].keys() != expected["components"].keys():
        raise ValueError("项目来源或组件结构无效")
    if set(repos) != set(required(expected, expected["components"])):
        raise ValueError("项目来源与组件不一致")
    for repo in repos.values():
        if repo["mode"] not in ("local", "git") or not isinstance(repo["ref"], str) or not repo["ref"]:
            raise ValueError("来源模式或 ref 无效")
        if repo["url"] != "" and not public_url(repo["url"]):
            raise ValueError("业务清单禁止包含本地源路径")
        if repo["commit"] is not None and not re.fullmatch(COMMIT_SHA, repo["commit"]):
            raise ValueError("来源提交格式错误")
    for role, spec in expected["components"].items():
        actual = m["components"][role]
        for key in ("template", "dir", "ports", "frontend_dir"):
            if actual.get(key) != spec.get(key):
                raise ValueError(f"组件 {role}.{key} 与布局不一致")
        commit = actual["source_commit"]
        if commit is not None and not re.fullmatch(COMMIT_SHA, commit):
            raise ValueError(f"组件 {role} 来源提交格式错误")
        repo = repos[contract(spec["template"])["source_repo"]]
        if repo["commit"] is None and commit is not None:
            raise ValueError(f"组件 {role} 来源不一致")
