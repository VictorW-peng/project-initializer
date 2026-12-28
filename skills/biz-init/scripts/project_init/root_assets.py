"""Render the shared project files from the resolved component plan."""
from pathlib import Path

from . import xinjing
from .common import ENVIRONMENTS, LEGACY_TEMPLATES, contract, read_text, resource, write_text
from .plan import LIGHT_PREFIX, START_ORDER, is_light, loopback_origins, runtime_records


LOCAL_HINT = ("请先阅读 README.md 和 docs/STATUS.md，在项目根目录运行 "
              ".\\scripts\\check.ps1 或 bash scripts/check.sh 检查本地环境。")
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
        else:
            existing = set(original.splitlines())
            additions = "".join(line + "\n" for line in text.splitlines() if line not in existing)
            text = original.rstrip() + "\n\n" + additions
    write_text(path, text)


def _git_files(root: Path, components: dict) -> None:
    ignore = _template("project/gitignore")
    for role, item in components.items():
        directory = "" if item["dir"] == "." else item["dir"] + "/"
        if role == "agent":
            ignore += f"/{directory}build.env\n"
        else:
            ignore += "".join(f"!/{directory}.env.{env}\n" for env in ENVIRONMENTS)
    _merge(root / ".gitignore", ignore)
    _merge(root / ".gitattributes", _template("project/gitattributes"))


def _status(components: dict, base: str, legacy: bool, light=False) -> str:
    tasks = []
    backend_part = components.get("backend", {})
    backend = backend_part.get("template")
    backend_dir = backend_part.get("dir", "backend")
    if not legacy:
        if backend in ("java-backend", "java-react"):
            tasks.append("准备 PostgreSQL 和所选缓存（默认 Redis）。请由 DBA 按 "
                         f"[数据库说明](../{backend_dir}/docs/database/README.md) 初始化新库。"
                         f"本机连接和令牌覆盖放在 `{backend_dir}/.env.local.local`。")
            if backend == "java-backend" and "frontend" in components:
                tasks.append("Java 负责本地登录、成员和授权。本机使用根目录原生脚本，私下配置 `TOKEN_SECRET`。"
                             "开发容器使用 `APP_ENV=local`。生产部署需 HTTPS、真实网页来源 `AUTH_WEB_ORIGINS`、"
                             "数据库与缓存配置。核对同源 API 与 Cookie 路径，在运行时注入凭据。")
        elif backend in ("python-backend", "python-react"):
            tasks.append(f"按[后端指南](../{backend_dir}/docs/guide.md)配置数据库和认证，由 DBA 准备所需表结构。")
            if backend == "python-backend" and "frontend" in components:
                tasks.append("Python 负责登录、成员和授权。将 `DATABASE__URL` 注入进程或私有 "
                             f"`{backend_dir}/.env.local.local`。开发容器使用 `APP__ENV=local`。"
                             "生产须注入精确的 HTTPS 网页来源 "
                             "`AUTH__WEB_ORIGINS`，禁止使用回环地址。")
                tasks.append(f"按锁安装后，在 `{backend_dir}` 用该项目 Python 执行 "
                             r"`.\.venv-windows\Scripts\python.exe scripts/export_openapi.py --scope application "
                             r'--output "<临时绝对路径>"`（Linux 使用 `.venv/bin/python`）。'
                             f"在 `{components['frontend']['dir']}` 将 `OPENAPI_SOURCE` 显式设为该文件绝对路径，"
                             "依次执行 `npm run api:sync`、`npm run api:check`，再验证与构建。"
                             "若后端尚不支持该范围，请核对模板版本，不要导入全量路由。")
    if backend in ("java-backend", "python-backend"):
        tasks.append("`deploy/compose.dev.yaml` 使用 Compose 2.24+，需要后端 Dockerfile 的 `development` 阶段。"
                     "缺少该阶段时请用原生脚本。开发容器先加载 "
                     f"`{backend_dir}/.env.local`，再加载可选私有 `{backend_dir}/.env.local.local`。"
                     "运行时提供容器可达的数据库及所选缓存配置。不要把宿主回环当作容器内的宿主地址。"
                     "生产镜像保留 `runtime` 阶段和 production 限制。")
    if "frontend" in components and "backend" not in components and not light:
        front_dir = components["frontend"]["dir"]
        tasks.append(f"当前组合未包含本地业务后端，请按实际后端在 `{front_dir}/.env.*` 中配置 `API_PROXY_TARGET`。")
    if components.get("agent", {}).get("frontend_dir"):
        tasks.append("聊天组件已按宿主组合锁装配。按锁安装，核对构建预算和登录变化后的身份清理。")
    if "agent" in components:
        directory = components["agent"]["dir"]
        if not legacy:
            tasks.append(f"开发容器从私有 `{directory}/.env.local` 加载模型和数据库参数。"
                         "在 Agent 私有配置中核对 `OPENAI_BASE_URL`、`OPENAI_MODEL` 和 `OPENAI_API_KEY`。"
                         "模型地址应指向模型服务，避免沿用与前端冲突的示例端口。")
        if backend in ("java-backend", "python-backend"):
            tasks.append("在部署环境显式设置 `AGENT_ID`。同一应用同一环境的后端和助手独立注入相同 "
                         "`AGENT_BRIDGE_TOKEN`，不写进仓库。使用根 `scripts/dev` 启动，应用端 "
                         "`AGENT_BRIDGE_APP_ID` 取同一个编号。助手按 required 复核登录，"
                         "保留 `.env.example` 开发示例，不用示例身份运行。开发和生产编排都要通过 Compose 插值"
                         "提供上述编号、鉴别值和 `AGENT_BRIDGE_BASE_URL`。使用助手容器可达且证书链受信的 "
                         "HTTPS 地址，指向同一应用和环境。不要直接使用开发编排上线。")
            tasks.append("由 DBA 按应用后端 docs/database/ 指南核对新建种子或追加权限增量。"
                         "管理员单独授予 `business:agent:use` 与台账读权，生成时不授权。")
        elif light:
            tasks.append(f"轻量应用由同一 Agent 处理登录、管理与助手。按[首次部署](../{directory}/app/business/light/README.md)"
                         "请 DBA 预建 `light_app`，核对迁移和首管授权。注入 `POSTGRESQL_DATABASE_URL` 和显式的 "
                         "`AGENT_ID`，使用根启动脚本，禁用远程桥接。部署时提供实际 HTTPS 来源 `AUTH__WEB_ORIGINS`。")
            tasks.append(f"代理在 `{base}api/agent/` 和 `{base}api/` 只去站点前缀，助手探活为 `/api/agent/health`。"
                         f"按锁安装后，用 `{directory}` 的 Python 运行 `python scripts/export_application.py --output <临时绝对路径>`，"
                         "带上同一应用编号和环境。只同步 /api 下 14 项应用操作。前端显式设置 `OPENAPI_SOURCE` 指向该文件，"
                         "再运行 `npm run api:sync` 和 `npm run api:check`。")
        else:
            tasks.append(f"在 `{directory}` 核对私有环境设置。正式服务须另接可信 AccessPolicy。")
    if backend in ("java-backend", "java-react"):
        tasks.append("`PYTHON_SERVICE_ENABLED` 默认关闭，如需调用外部 Python 服务先确认接口与令牌并完成联调。")
    missing_docker = [role for role, item in components.items() if not contract(item["template"]).get("docker")]
    built_docker = [role for role, item in components.items() if contract(item["template"]).get("docker")]
    for role in missing_docker:
        tasks.append(f"`{role}` 缺少 Dockerfile，部署前提供外部镜像变量 `{role.upper()}_IMAGE`。")
    if built_docker:
        images = "、".join(f"`{role.upper()}_IMAGE`" for role in built_docker)
        tasks.append(f"生产部署使用 `deploy/compose.yaml` 前，按各服务 `scripts/release.py` 或 `Dockerfile` 构建镜像并注入 {images}。")
    if "frontend" in components and components["frontend"]["template"] in LEGACY_TEMPLATES:
        tasks.append(f"以 `PUBLIC_PATH={base}` 构建前端，镜像内使用 Nginx 监听 80 端口，"
                     f"将静态产物放在 `/usr/share/nginx/html{base}`。")
    return "# 集成待办\n\n" + "".join(f"- [ ] {task}\n" for task in tasks)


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
    lines = ["# 首次启动", "", "Windows PowerShell 运行 `.\\scripts\\setup.ps1 local`，Linux 运行 "
             "`bash scripts/setup.sh local`。根向导和检查使用 Python 3.13.x 标准库。",
             "向导只补缺项、按锁安装、只读复查。没有交互终端时按下列位置注入，再运行 check。"
             "必填项缺失会阻止启动。进程优先，空值不会回退。私有配置不得提交。"]
    template = components.get("backend", {}).get("template")
    if template in ("java-backend", "python-backend"):
        directory = components["backend"]["dir"]
        lines.append(f"应用后端在 `{directory}/.env.local.local` 覆盖 `.env.private` 与公开 `.env.local`。"
                     "由环境提供方分配 PostgreSQL 专库、账号及所管域建表和必要的建 schema 权限。")
        if template == "java-backend":
            lines.append("首次手输 DATABASE_PASSWORD 前，逐项回车确认或替换公开建议的主机、端口、库名与账号。"
                         "更改写入私有覆盖，已指定的值保持不变。TOKEN_SECRET 本机生成一次。"
                         "新项目本地默认使用数据库缓存。选 Redis 后需补主机、端口、库号和密码。")
        else:
            lines.append("由向导生成 DATABASE__URL。Oracle 仍走 DBA 变更流程。")
    if "agent" in components:
        lines.append(f"助手仅读取自身私有 `{components['agent']['dir']}/.env.local` 与进程项。"
                     "开发与测试可稍后配置模型。模型尚未配置，暂时无法发送。")
        if is_light(manifest):
            lines.append("Agent 负责登录。提供 POSTGRESQL_DATABASE_URL，允许在专库准备 agentscope、agent_app、"
                         "light_app。无需预建业务域，不使用远程桥接。")
        elif manifest["wiring"].get("agent_bridge"):
            lines.append("登录仍由应用后端管理。两个服务共用一次生成的 AGENT_BRIDGE_TOKEN。"
                         "无业务表的本机单进程助手可使用 SQLite。管理员单独分配助手和业务查询权限。")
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
    lines.append("检查不连接外部资源。依赖变化后重跑 setup，日常直接 dev start。"
                 "接口维护仅在接口变化时按组件指南执行，首次登录无需同步 OpenAPI。")
    return "\n\n".join(lines) + "\n"


def _documents(root: Path, manifest: dict, components: dict) -> None:
    project = manifest["project"]
    legacy = "initializer" not in manifest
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
    template = "legacy/README.md" if legacy else "project/README.md"
    subset = "backend,frontend" if ("frontend" in components and "backend" in components) else next(iter(components))
    if is_light(manifest):
        subset = "agent,frontend"
    readme = _template(template).format(components=rows, entry=entry, subset=subset, **project)
    if "startup" in manifest:
        readme = readme.replace("打开项目根目录，按下表检查本机环境。",
                                "使用 Python 3.13.x。首次先运行 setup，按提示完成后执行 dev start local。")
        readme = readme.replace("| 检查本机环境", "| 配置与安装 | `.\\scripts\\setup.ps1` | "
                                "`bash scripts/setup.sh` |\n| 检查本机环境")
        readme = readme.replace("集成待办", "首次启动清单")
        readme = readme.replace("首次运行或依赖变化时执行安装", "setup 包含安装，依赖变化后重跑")
        readme = readme.replace("部署前请先核对", "先阅读[容器开发与正式交付](deploy/README.md)。部署前请核对")
        readme = readme.replace("检查中 `WARN` 表示待准备，`NOT CHECKED` 表示仍需按组件指南核对。",
                                "检查中 `FAIL` 阻止启动，`deferred` 表示可延后，`unverified` 表示未在线验证。")
    _merge(root / "README.md", readme)
    _merge(root / "AGENTS.md", _template("project/AGENTS.md").format(
        name=project["name"], rules=rules, constraints=constraints))
    _merge(root / "docs/README.md", index)
    status = (_first_start(components, manifest) if "startup" in manifest else
              _status(components, project["public_path"], legacy, is_light(manifest)) + xinjing.notes(manifest))
    _merge(root / "docs/STATUS.md", status)


def _container_port(item: dict) -> int:
    docker = contract(item["template"]).get("docker")
    if docker and "container_port" in docker:
        return docker["container_port"]
    return 80 if item["template"] in LEGACY_TEMPLATES else item["ports"]["http"]


def _host_env_key(template: str, port_key: str) -> str | None:
    if template == "java-backend":
        return "SERVER_ADDRESS"
    if template == "java-react":
        return None
    return port_key.removesuffix("PORT") + "HOST"


def light_environment(manifest, production=False):
    origins = ",".join(loopback_origins(manifest["components"]["frontend"]["ports"]["http"]))
    return {
        "AGENT_LIGHT_ENABLED": "true", "AGENT_AUTH_MODE": "required", "AGENT_BRIDGE_ENABLED": "false",
        "AGENT_API_PREFIX": LIGHT_PREFIX, "AUTH__COOKIE_PATH": manifest["project"]["public_path"] + "api",
        "AUTH__WEB_ORIGINS": "${AUTH__WEB_ORIGINS:?Set HTTPS origins}" if production else origins,
    }


def bridge_script(manifest, extension):
    if is_light(manifest):
        values = light_environment(manifest)
        values["SERVER_PORT"] = manifest["components"]["agent"]["ports"]["http"]
        settings = "\n".join(f"                        $overrides.{key} = '{value}'" if extension == "ps1"
                             else f"                export {key}='{value}'" for key, value in values.items())
        return _template(f"scripts/light.{extension}").rstrip().replace("@SETTINGS@", settings)
    if not manifest["wiring"].get("agent_bridge"):
        return ""
    backend = manifest["components"]["backend"]
    return (_template(f"scripts/bridge.{extension}").rstrip()
            .replace("@PORT@", str(backend["ports"]["http"]))
            .replace("@APPLICATION@", manifest["project"]["id"] + "-backend"))


def bridge_environment(manifest, role, environment):
    if is_light(manifest) and role == "agent":
        values = light_environment(manifest, production=environment == "production")
        values.update(AGENT_ID="${AGENT_ID:?Set AGENT_ID}", SERVER_PORT=contract("agent")["docker"]["container_port"])
        if environment == "production":
            values["POSTGRESQL_DATABASE_URL"] = "${POSTGRESQL_DATABASE_URL:?Set POSTGRESQL_DATABASE_URL}"
        if "startup" in manifest:
            values["AGENT_ID"] = manifest["project"]["id"] + "-agent"
            values.pop("POSTGRESQL_DATABASE_URL", None)
        return "".join(f'      {key}: "{value}"\n' for key, value in values.items())
    if "startup" in manifest and role == "agent" and not manifest["wiring"].get("agent_bridge"):
        mode = "development" if environment == "local" else "required"
        return (f'      AGENT_ID: "{manifest["project"]["id"]}-agent"\n'
                f'      AGENT_AUTH_MODE: "{mode}"\n      AGENT_BRIDGE_ENABLED: "false"\n'
                + ('' if environment == "local" else '      AGENT_LIGHT_ENABLED: "false"\n      AGENT_API_PREFIX: "/api"\n'))
    if not manifest["wiring"].get("agent_bridge") or role not in ("agent", "backend"):
        return ""
    values = {"AGENT_BRIDGE_ENABLED": "true", "AGENT_BRIDGE_TOKEN": "${AGENT_BRIDGE_TOKEN:?Set AGENT_BRIDGE_TOKEN}"}
    binding = "${AGENT_ID:?Set AGENT_ID}"
    if "startup" in manifest:
        binding = manifest["project"]["id"] + "-agent"
        values.pop("AGENT_BRIDGE_TOKEN")
    if role == "agent":
        values.update(
            AGENT_ID=binding, AGENT_AUTH_MODE="required",
            AGENT_BRIDGE_BASE_URL="${AGENT_BRIDGE_BASE_URL:?Set trusted backend origin}",
            AGENT_BRIDGE_COOKIE_NAME=f"app_session_{manifest['project']['id']}-backend_{environment}",
        )
    else:
        values["AGENT_BRIDGE_APP_ID"] = binding
    if "startup" in manifest:
        values.pop("AGENT_BRIDGE_BASE_URL", None)
    return "".join(f'      {key}: "{value}"\n' for key, value in values.items())


def _binding(item):
    folder = ".startup" if item["template"] == "agent" else ".runtime/targets"
    mount = "/service/backend" if item["template"] == "agent" else "/app"
    context = ".." if item["dir"] == "." else "../" + item["dir"]
    return f"{context}/{folder}:{mount}/{folder}"


def _dev_overrides(deploy, manifest):
    commands = {"agent": '[".venv/bin/python", "-m", "app.startup", "prepare", "local"]',
                "python-backend": '["sh", "scripts/container.sh", "/app/.venv", "prepare"]',
                "java-backend": '["prepare"]'}
    prepare = []
    for role, item in manifest["components"].items():
        if item["template"] not in commands:
            continue
        mount = _binding(item)
        prepare.append(f'  {role}:\n    command: {commands[item["template"]]}\n    volumes:\n      - "{mount}:rw"\n')
        if role == "agent" and not is_light(manifest):
            write_text(deploy / "compose.agent-postgres.yaml", f'services:\n  agent:\n    volumes:\n      - "{mount}:ro"\n')
    if prepare:
        write_text(deploy / "compose.prepare.yaml", "services:\n" + "".join(prepare))
    owner = xinjing.owner(manifest)
    if owner:
        write_text(deploy / "compose.xinjing.yaml", f"services:\n  {owner}:\n    volumes:\n"
                   '      - type: bind\n        source: "${XJ_PUBLIC_KEY_HOST_FILE:?Set public key file}"\n'
                   '        target: /run/keys/xinjing.pem\n        read_only: true\n'
                   '        bind:\n          create_host_path: false\n')


def _compose(manifest: dict, environment: str, public_path: str = "/") -> str:
    components = manifest["components"]
    services = ["services:\n"]
    dev = environment == "local"
    for role, item in components.items():
        template = item["template"]
        spec = contract(template)
        docker = spec.get("docker")
        port = item["ports"]["http"]
        context = ".." if item["dir"] == "." else f"../{item['dir']}"

        if "startup" not in manifest and role == "agent" and not is_light(manifest) and (
                (dev and not manifest["wiring"].get("agent_bridge"))
                or any(contract(c["template"]).get("docker") is None for c in components.values())):
            services.append(_template("deploy/agent.yaml").format(
                port=port, context=context, environment=environment, bridge=bridge_environment(manifest, role, environment),
            ))
            continue

        if docker is None:
            # Legacy template without Dockerfile (java-react / python-react).
            internal = 80 if role == "frontend" else port
            services.append(_template("deploy/external.yaml").format(
                role=role, image=role.upper() + "_IMAGE", port=port, internal=internal,
            ))
            if role == "frontend":
                services.append("    volumes:\n      - ./nginx/default.conf:/etc/nginx/conf.d/default.conf:ro\n"
                                "    depends_on:\n      - backend\n")
                if "agent" in components:
                    services.append("      - agent\n")
            else:
                services.append(f"    env_file:\n      - {context}/.env.{environment}\n    environment:\n")
                port_key = spec["port_key"]
                host_key = _host_env_key(template, port_key)
                if host_key:
                    services.append(f'      {host_key}: "0.0.0.0"\n')
                services.append(f'      {port_key}: "{port}"\n')
            continue

        internal = docker["container_port"]
        image_var = role.upper() + "_IMAGE"
        block = [f"  {role}:\n"]
        if dev:
            block.append(f"    build:\n      context: {context}\n")
            if docker.get("target"):
                block.append(f"      target: {docker['target']}\n")
            if template == "react-frontend":
                block.append(f'      args:\n        PUBLIC_PATH: "{public_path}"\n')
            elif role == "agent":
                block.append("      args:\n        - PIP_INDEX_URL\n")
        else:
            block.append(f'    image: "${{{image_var}}}"\n')

        startup = "startup" in manifest and template in ("java-backend", "python-backend", "agent")
        if startup:
            path = f"{context}/.env.local.compose.local" if dev else f"./.env.{role}.production"
            block.append("    env_file:\n")
            if dev and role != "agent":
                block.append(f"      - path: {context}/.env.local\n")
            block.append(f"      - path: {path}\n        required: true\n        format: raw\n")
        if role == "agent":
            if dev and not startup:
                block.append(f"    env_file:\n      - path: {context}/.env.{environment}\n        required: false\n")
            block.append(
                f"    environment:\n"
                f"      APP_ENV: {environment}\n"
                f"      AGENT_WORKSPACE_DIR: /service/workspace\n"
            )
            if dev:
                block.append('      SERVER_HOST: "0.0.0.0"\n')
                if not is_light(manifest):
                    block.append(f'      SERVER_PORT: "{internal}"\n'
                                 '      AGENT_LIGHT_ENABLED: "false"\n      AGENT_API_PREFIX: "/api"\n')
            block.append(bridge_environment(manifest, role, environment))
            block.append(xinjing.compose(manifest, role, root=True))
            if is_light(manifest) or dev:
                probe = LIGHT_PREFIX + "/health" if is_light(manifest) else spec["runtime"]["health_path"]
                block.append("    healthcheck:\n"
                             '      test: ["CMD", ".venv/bin/python", "-c", "from urllib.request import urlopen; '
                             f"urlopen('http://127.0.0.1:{internal}{probe}', timeout=3).close()\"]\n"
                             "      interval: 10s\n      timeout: 5s\n      retries: 5\n")
            if dev:
                block.append("      start_period: 30s\n")
                block.append(f'    volumes:\n      - "{context}/.agent-workspace:/service/workspace"\n')
                if startup and is_light(manifest):
                    block.append(f'      - "{_binding(item)}:ro"\n')
            else:
                block.append("    volumes:\n      - agent_workspace:/service/workspace\n")
            block.append(f'    ports:\n      - "127.0.0.1:{port}:{internal}"\n')
        elif template == "react-frontend":
            backend_item = components.get("backend")
            if is_light(manifest):
                api_target = f"http://agent:{_container_port(components['agent'])}"
            elif backend_item:
                api_target = f"http://backend:{_container_port(backend_item)}"
            else:
                api_target = "${API_PROXY_TARGET:-http://host.docker.internal:15011}"
                if "startup" in manifest:
                    if dev:
                        block.append(f"    env_file:\n      - path: {context}/.env.local.compose.local\n"
                                     "        required: true\n        format: raw\n")
                        api_target = None
                    else:
                        api_target = "${API_PROXY_TARGET:?Set API_PROXY_TARGET}"
            block.append(
                f"    environment:\n"
                f"      APP_ENV: production\n"
                f'      FRONTEND_HOST: "0.0.0.0"\n'
                f'      FRONTEND_PORT: "{internal}"\n'
            )
            if api_target:
                block.append(f'      API_PROXY_TARGET: "{api_target}"\n')
            if "agent" in components:
                block.append(f'      AGENT_PROXY_TARGET: "http://agent:{_container_port(components["agent"])}"\n')
            if dev and xinjing.owner(manifest):
                block.append(f'    volumes:\n      - "{xinjing.DEV_MOUNT}"\n')
            deps = [dep for dep in ("backend", "agent") if dep in components]
            if deps:
                block.append("    depends_on:\n" + "".join(f"      - {dep}\n" for dep in deps))
            block.append(f'    ports:\n      - "127.0.0.1:{port}:{internal}"\n')
        else:
            if dev and not startup and template in ("java-backend", "python-backend"):
                block.append(f"    env_file:\n      - path: {context}/.env.local\n"
                             f"      - path: {context}/.env.local.local\n        required: false\n")
            elif dev and not startup:
                block.append(f"    env_file:\n      - {context}/.env.{environment}\n")
            port_key = spec.get("port_key", "SERVER_PORT")
            host_key = _host_env_key(template, port_key)
            block.append("    environment:\n")
            if template == "java-backend":
                block.append(f"      APP_ENV: {environment}\n")
                if "frontend" in components:
                    block.append(f'      AUTH_COOKIE_PATH: "{public_path}api"\n')
                    if not dev:
                        block.append('      AUTH_WEB_ORIGINS: "${AUTH_WEB_ORIGINS}"\n')
            elif template == "python-backend":
                block.append(f"      APP__ENV: {environment}\n")
                if "frontend" in components:
                    block.append(f'      AUTH__COOKIE_PATH: "{public_path}api"\n')
                    if not dev:
                        block.append('      AUTH__WEB_ORIGINS: "${AUTH__WEB_ORIGINS:?Set AUTH__WEB_ORIGINS}"\n')
            elif template in ("java-service", "python-service"):
                block.append(f"      SERVICE_ENV: {environment}\n")
            block.append(bridge_environment(manifest, role, environment))
            block.append(xinjing.compose(manifest, role, root=True))
            if host_key:
                block.append(f'      {host_key}: "0.0.0.0"\n')
            block.append(f'      {port_key}: "{internal}"\n')
            block.append(f'    ports:\n      - "127.0.0.1:{port}:{internal}"\n')
        if startup:
            if dev and role == "backend":
                block.append(f'    volumes:\n      - "{_binding(item)}:ro"\n')
            identity = f'      PROJECT_ID: "{manifest["project"]["id"]}"\n'
            if not dev:
                identity += '      DATABASE_MIGRATION_MODE: "validate"\n'
            block = [line.replace("    environment:\n", "    environment:\n" + identity) for line in block]
        services.append("".join(block))

    if not dev and "agent" in components and not any(contract(c["template"]).get("docker") is None for c in components.values()):
        services.append("\nvolumes:\n  agent_workspace:\n")
    return "".join(services)


def _nginx(components: dict, base: str) -> str:
    backend = components["backend"]
    target = f"http://backend:{backend['ports']['http']}"
    routes = []
    if "agent" in components:
        routes.append(("api/agent", "http://agent:8000/api",
                       "        proxy_http_version 1.1;\n"
                       '        proxy_set_header Connection "";\n'
                       "        proxy_buffering off;\n        proxy_cache off;\n"
                       "        proxy_read_timeout 60s;\n"))
    if backend["template"] == "python-react":
        routes.append(("api/health", target + "/health", ""))
    routes.append(("api", target + "/api", ""))
    blocks = []
    for path, upstream, options in routes:
        # Exact and slash-prefix locations handle query strings without matching api/agentx.
        for modifier, suffix in (("=", ""), ("^~", "/")):
            blocks.append(f"    location {modifier} {base}{path}{suffix} {{\n"
                          f"        proxy_pass {upstream}{suffix};\n{options}    }}\n")
    return _template("deploy/nginx.conf").replace("@BASE@", base).replace("@PROXIES@", "\n".join(blocks))


def component_lines(manifest: dict, extension: str) -> list[str]:
    lines = []
    for role, directory, template, port, health in runtime_records(manifest):
        if extension == "sh":
            lines.append(f"register '{role}' '{directory}' '{template}' '{port}' '{health}'")
        else:
            lines.append(f"[pscustomobject]@{{Role='{role}'; Dir='{directory}'; Template='{template}'; "
                         f"Port={port}; Health='{health}'}}")
    return lines


def _runner(root, manifest, components):
    plan = {"project": {"id": manifest["project"]["id"], "public_path": manifest["project"]["public_path"]},
            "components": {k: {"dir": v["dir"], "template": v["template"], "ports": v["ports"],
                               "container_port": _container_port(v)}
                           for k, v in components.items()}, "wiring": manifest["wiring"]}
    write_text(root / "startup.py", _template("scripts/startup.py").replace("{}  # @PLAN@", repr(plan)))
    write_text(root / "startup_contract.py", read_text(Path(__file__).with_name("startup_contract.py")))
    write_text(root / "startup.schema.json", read_text(resource("startup.schema.json")))
    for ext in ("sh", "ps1"):
        for action in ("check", "install", "setup", "start"):
            launcher = _template(f"scripts/startup.{ext}").replace("@ACTION@", action)
            write_text(root / f"{action}.{ext}", launcher)


def _scripts(root: Path, manifest: dict, components: dict) -> None:
    if "initializer" not in manifest:
        for script, separator in (("dev.ps1", ", "), ("dev.sh", " ")):
            directories = separator.join(f"'{item['dir']}'" for item in components.values())
            write_text(root / script, _template(f"legacy/{script}").replace("@SERVICES@", directories))
        return
    if "startup" in manifest:
        _runner(root, manifest, components)
    for extension, separator in (("ps1", ",\n"), ("sh", "\n")):
        records = separator.join(component_lines(manifest, extension))
        for action in (("dev",) if "startup" in manifest else ("check", "install", "dev")):
            name = f"{action}.{extension}"
            text = _template(f"scripts/{name}").replace("@COMPONENTS@", records)
            enabled = "true" if manifest["wiring"].get("agent_bridge") else "false"
            if is_light(manifest) and action == "dev":
                enabled = "true"
                text = text.replace("'AGENT_ID', 'AGENT_BRIDGE_TOKEN'", "'AGENT_ID', 'POSTGRESQL_DATABASE_URL'")
                text = text.replace("AGENT_ID AGENT_BRIDGE_TOKEN", "AGENT_ID POSTGRESQL_DATABASE_URL")
            text = text.replace("@BRIDGE_ENABLED@", ("$" if extension == "ps1" else "") + enabled)
            if action == "dev":
                text = text.replace("@LOGIN_OWNER@", xinjing.owner(manifest) or "")
                for section in ("check", "start"):
                    text = text.replace(f"@LOGIN_{section.upper()}@\n", xinjing.script(manifest, section, extension))
            if "startup" in manifest:
                if extension == "ps1":
                    text = text.replace("if ($Action -ne 'start'", """if ($Action -in @('check','install','start')) {
    $options = @{ Environment = $Environment }
    if ($PSBoundParameters.ContainsKey('Services')) { $options.Services = $Services }
    & (Join-Path $PSScriptRoot "$Action.ps1") @options
    exit $LASTEXITCODE
}
if ($Action -ne 'start'""")
                else:
                    text = text.replace("action=${1-}", """action=${1-}
case "$action" in check|install|start) shift; exec bash "$root/scripts/$action.sh" "$@" ;; esac""")
            write_text(root / name, text.replace("@BRIDGE@", bridge_script(manifest, extension)))


def render(root: Path, manifest: dict) -> None:
    project = manifest["project"]
    items = manifest["components"]
    components = {role: items[role] for role in START_ORDER if role in items}
    _git_files(root, components)
    _documents(root, manifest, components)
    _scripts(root / "scripts", manifest, components)
    if "startup" in manifest:
        _dev_overrides(root / "deploy", manifest)
        _merge(root / "deploy/README.md", _template("deploy/startup.md"))
    write_text(root / "deploy/compose.yaml", _compose(manifest, "production", project["public_path"]))
    write_text(root / "deploy/compose.dev.yaml", _compose(manifest, "local", project["public_path"]))
    if "frontend" in components and components["frontend"]["template"] in LEGACY_TEMPLATES:
        write_text(root / "deploy/nginx/default.conf", _nginx(components, project["public_path"]))
