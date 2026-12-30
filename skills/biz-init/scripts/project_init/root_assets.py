"""Render the shared project files from the resolved component plan."""
from pathlib import Path

from . import xinjing
from .compose import compose, overrides
from .common import read_text, resource, write_text
from .plan import START_ORDER, is_light, runtime_records


SKILL_HINT = ("如需使用工程技能，请在 Codex 中打开新项目根目录，"
              "首次使用前运行一次 $setup-matt-pocock-skills 并确认配置（可选）。")


def _template(path: str) -> str:
    return read_text(resource(f"templates/{path}"))


def _merge(path: Path, text: str) -> None:
    """Keep native service docs/config when the service is flat."""
    if path.is_file():
        original = read_text(path)
        if path.suffix == ".md":
            text = text.rstrip() + "\n\n---\n\n" + original
        elif path.name == ".gitignore":
            # Negations are order-sensitive. Replaying the complete block protects flat exports.
            text = original.rstrip() + "\n\n" + text
        else:
            existing = set(original.splitlines())
            additions = "".join(line + "\n" for line in text.splitlines() if line not in existing)
            text = original.rstrip() + "\n\n" + additions
    write_text(path, text)


def _git_files(root: Path, components: dict) -> None:
    ignore = _template("project/gitignore")
    ignore += "build.env\n"
    _merge(root / ".gitignore", ignore)
    _merge(root / ".gitattributes", _template("project/gitattributes"))


def _navigation(components: dict, standards: list[str]) -> tuple[str, str, str]:
    """Derive links from the plan so add can render both versions without a checkout."""
    rules, constraints = [], []
    links = ["[项目说明](../README.md)", "[集成待办](STATUS.md)", "[协作约定](../AGENTS.md)"]
    if standards:
        links.append("[公共工程规范](../standards/README.md)")
        constraints.append("- 按所用技术栈查阅[公共工程规范](standards/README.md)，组件规则说明具体适用范围。")
    backend_part = components.get("backend")
    frontend_part = components.get("frontend")
    if backend_part:
        backend_dir = backend_part["dir"]
        backend_tpl = backend_part["template"]
        if backend_tpl == "java-react":
            links.append("[跨组件开发指南](development.md)")
            links.append("[应用能力选择](feature-selection.md)")
            constraints.append(f"- Java 业务代码放在 `{backend_dir}/platform-business/`。修改接口时核对权限码、OpenAPI 快照和前端映射。")
            constraints.append("- 开发前阅读[跨组件开发指南](docs/development.md)。前端沿用宿主的请求和认证机制。")
        elif backend_tpl == "python-react":
            links.append("[跨组件开发指南](development.md)")
            constraints.append(f"- Python 后端的装配入口为 `{backend_dir}/src/app/bootstrap/`。以 FastAPI OpenAPI 为准，同步前端类型。")
            constraints.append("- 开发前阅读[跨组件开发指南](docs/development.md)。前端沿用宿主的请求和认证机制。")
        elif backend_tpl == "java-backend":
            prefix = "" if backend_dir == "." else f"{backend_dir}/"
            constraints.append(f"- Java 业务代码放在 `{prefix}app-business/`。认证端点遵循 `standards/auth-contract.md`，修改接口时同步 OpenAPI。")
        elif backend_tpl == "python-backend":
            prefix = "" if backend_dir == "." else f"{backend_dir}/"
            constraints.append(f"- Python 后端的装配入口为 `{prefix}src/app/bootstrap/`。认证端点遵循 `standards/auth-contract.md`，以 FastAPI OpenAPI 为准。")
    if frontend_part and frontend_part["template"] == "react-frontend":
        front_dir = frontend_part["dir"]
        constraints.append(f"- 前端业务能力以模块契约接入 `{front_dir}/src/modules/` 并在 `{front_dir}/src/app/modules/registry.ts` 注册。")

    for role, part in components.items():
        directory = part["dir"]
        if role == "backend":
            tpl = part["template"]
            if tpl in ("java-backend", "java-react"):
                label = "Java 应用后端"
            elif tpl in ("python-backend", "python-react"):
                label = "Python 应用后端"
            elif tpl == "java-service":
                label = "Java 独立服务"
            else:
                label = "Python 独立服务"
        else:
            label = {"frontend": "React 前端基座", "agent": "AI 智能体服务",
                     "algorithm": "Python 算法服务"}[role]
        if directory == ".":
            rules.append(f"- {label}位于项目根目录，服务技术约定见下文。")
        else:
            rules.append(f"- [`{directory}/`]({directory}/AGENTS.md) · {label}")
        prefix = "" if directory == "." else f"../{directory}/docs/"
        if role == "agent":
            guide = "business-agent.md"
        elif directory == ".":
            if part["template"] == "python-backend":
                guide = "guide.md"
            else:
                guide = "development.md"
        else:
            guide = "README.md"
        links.append(f"[{label}]({prefix}{guide})")
    return "\n".join(rules), "\n".join(constraints), "# 项目文档\n\n" + "".join(f"- {x}\n" for x in links)


def _first_start(components, manifest):
    lines = ["# 首次启动", "", "Windows PowerShell 运行 `.\\scripts\\dev.ps1 start`，Linux 运行 "
             "`bash scripts/dev.sh start`。使用 Python 3.13.x 标准库和 Git，按锁安装选中组件。"
             "各组件按 startup.json 独立补齐 .env.local、.env.test 和 .env.production。"
             "进程优先，显式空值不回退。私有配置、.startup 和 .runtime 不得提交。",
             "从 IDE 按组件运行，工作目录设为组件根，指定 APP_ENV=local。"
             "需要外部文件时只对该进程设置 APP_ENV_FILE。不要跨服务共用一份文件。"
             "容器使用 deploy/compose.dev.yaml。生产 production 仅使用部署指定的配置。"]
    if "postgresql" in manifest["startup"]["storage"].values():
        lines.append("向 Infra 核实当前环境专库、应用账号和所管域权限。使用 DATABASE_HOST、DATABASE_PORT、"
                     "DATABASE_NAME、DATABASE_USERNAME、DATABASE_PASSWORD 和 DATABASE_SSL_MODE，"
                     "验证证书时另配 DATABASE_SSL_ROOT_CERT。内网主机请填写实际地址。同库只填一次。"
                     "逐服务核对实测目标和 .startup/targets 下的批准文件，变更路由或恢复后重新批准。"
                     "本地默认 auto，测试和生产默认 validate，独立变更使用 db-migrate。")
    if manifest["startup"]["storage"].get("agent") == "sqlite":
        lines.append("当前显式选择本机 `local` 单进程 SQLite（数据位于 `.agent-workspace/.storage/agent.sqlite3`），"
                     "无需预先准备 PostgreSQL。`test` 和 `production` 仍使用 PostgreSQL 专库，"
                     "部署前须向 Infra 核实连接参数、目标批准与正式鉴权。")
    template = components.get("backend", {}).get("template")
    if template in ("java-backend", "python-backend"):
        lines.append("生产 AUTH_WEB_ORIGINS 必须提供实际 HTTPS 来源。")
        if template == "java-backend":
            lines.append("首次手输 DATABASE_PASSWORD 前，逐项回车确认或替换公开建议的主机、端口、库名与账号。"
                         "更改写入私有覆盖，已指定的值保持不变。TOKEN_SECRET 本机生成一次。"
                         "新项目本地默认使用数据库缓存。选 Redis 后需补主机、端口、库号和密码。")
        else:
            lines.append("Oracle 仍走 DBA 变更流程。接口改动按组件指南导出 --scope application，设置 OPENAPI_SOURCE 后执行 npm run api:sync 和 npm run api:check。")
    if "agent" in components:
        lines.append(f"助手仅读取自身私有 `{components['agent']['dir']}/.env.local` 与进程项。"
                     "开发与测试可稍后配置模型。模型尚未配置，暂时无法发送。")
        if is_light(manifest):
            lines.append("Agent 负责登录。使用 PostgreSQL 分字段，允许在专库准备 agentscope、agent_app、"
                         "light_app。无需预建业务域，不使用远程桥接。")
        elif manifest["wiring"].get("agent_bridge"):
            lines.append("登录仍由应用后端管理。两个服务共用一次生成的 AGENT_BRIDGE_TOKEN。"
                         "容器桥接要求受信 HTTPS。管理员单独分配助手和业务查询权限。")
        lines.append("AGENT_ID 按项目派生。开发环境可延后配置模型，此时无法发送或重试。"
                     "部署前核验模型、授权和实际对话。")
    if xinjing.owner(manifest):
        lines.append("芯境核验材料只配置在会话服务。仅芯境通道须预关联指定主体，首访不能领取管理权。")
    if "frontend" in components and not is_light(manifest) and "backend" not in components:
        lines.append("纯前端请提供实际 API_PROXY_TARGET。")
    lines.append("运行 `.\\scripts\\dev.ps1 start local` 或 `bash scripts/dev.sh start local`。")
    if template in ("java-backend", "python-backend") or is_light(manifest):
        lines.append("首次由服务确认脱敏目标和项目环境，按策略迁移。指定首管按终端引导开通，中断后重跑。"
                     "已有首管不重置。旧库无归属或历史时停止，联系 DBA 独立核查并备份。"
                     "按根目录入口登录并检查获准页面。登录成功和助手可对话分开验证。")
    lines.append("dev check 离线检查。拉取后可运行 dev update，日常直接 dev start。"
                 "接口维护仅在接口变化时按组件指南执行，首次登录无需同步 OpenAPI。")
    return "\n\n".join(lines) + "\n"


def _documents(root: Path, manifest: dict, components: dict) -> None:
    project = manifest["project"]
    rows = "\n".join(
        f"| {role} | `{item['dir']}` | {item['ports']['http']} |"
        for role, item in components.items()
    )
    entry = ""
    if "frontend" in components:
        port = components["frontend"]["ports"]["http"]
        url = f"http://localhost:{port}{project['public_path']}"
        entry = f"\n本地前端入口为 [{url}]({url})。"
        if "page" in manifest["wiring"].get("agent_entries", []):
            entry += f"登录后可打开[聊天页面]({url}chat/)。"
        entry += "\n"
    rules, constraints, index = _navigation(components, manifest["standards"])
    template = "project/README.md"
    subset = "backend,frontend" if ("frontend" in components and "backend" in components) else next(iter(components))
    if is_light(manifest):
        subset = "agent,frontend"
    readme = _template(template).format(components=rows, entry=entry, subset=subset, **project)
    _merge(root / "README.md", readme)
    _merge(root / "AGENTS.md", _template("project/AGENTS.md").format(
        name=project["name"], rules=rules, constraints=constraints))
    _merge(root / "docs/README.md", index)
    status = _first_start(components, manifest) + xinjing.notes(manifest)
    _merge(root / "docs/STATUS.md", status)


def runtime_plan(manifest):
    components = {k: manifest["components"][k] for k in START_ORDER if k in manifest["components"]}
    return {"project": {k: manifest["project"][k] for k in ("id", "public_path")},
            "components": {k: {"dir": v["dir"], "template": v["template"], "ports": v["ports"]}
                           for k, v in components.items()}, "wiring": manifest["wiring"],
            "startup": manifest["startup"],
            "health": {role: health for role, _, _, _, health in runtime_records(manifest)}}


def _scripts(root, manifest, components):
    plan = runtime_plan(manifest)
    write_text(root / "startup.py", _template("scripts/startup.py").replace("{}  # @PLAN@", repr(plan)))
    for name in ("startup_contract.py", "environment.py"):
        write_text(root / name, read_text(Path(__file__).with_name(name)))
    write_text(root / "startup.schema.json", read_text(resource("startup.schema.json")))
    for ext in ("sh", "ps1"):
        write_text(root / f"dev.{ext}", _template(f"scripts/dev.{ext}"))


def render(root: Path, manifest: dict) -> None:
    if manifest.get("startup", {}).get("schema_version") != 2:
        raise ValueError("仅能生成 v2 项目")
    items = manifest["components"]
    components = {role: items[role] for role in START_ORDER if role in items}
    _git_files(root, components)
    _documents(root, manifest, components)
    _scripts(root / "scripts", manifest, components)
    overrides(root / "deploy", manifest)
    _merge(root / "deploy/README.md", _template("deploy/startup.md"))
    write_text(root / "deploy/compose.yaml", compose(manifest, "production"))
    write_text(root / "deploy/compose.dev.yaml", compose(manifest, "local"))
