"""Render the shared project files from the resolved component plan."""
from pathlib import Path

from .common import ENVIRONMENTS, LEGACY_TEMPLATES, contract, read_text, resource, write_text
from .plan import START_ORDER, runtime_records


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


def _status(components: dict, base: str, legacy: bool) -> str:
    tasks = []
    backend_part = components.get("backend", {})
    backend = backend_part.get("template")
    backend_dir = backend_part.get("dir", "backend")
    if not legacy:
        if backend in ("java-backend", "java-react"):
            tasks.append("准备 PostgreSQL 和所选缓存（默认 Redis）。请由 DBA 按 "
                         f"[数据库说明](../{backend_dir}/docs/database/README.md) 初始化新库。"
                         f"本机连接和令牌覆盖放在 `{backend_dir}/.env.local.local`。")
        elif backend in ("python-backend", "python-react"):
            tasks.append(f"按[后端指南](../{backend_dir}/docs/guide.md)配置数据库和认证，由 DBA 准备所需表结构。")
    if "frontend" in components and "backend" not in components:
        front_dir = components["frontend"]["dir"]
        tasks.append(f"当前组合未包含本地业务后端，请按实际后端在 `{front_dir}/.env.*` 中配置 `API_PROXY_TARGET`。")
    if "frontend" in components and "agent" in components:
        front_dir = components["frontend"]["dir"]
        tasks.extend([
            (f"在 `{front_dir}/` 执行一次 `npm install`，同步并提交含 `react-markdown` 的 `package-lock.json`。"
             if legacy else "首次运行 `.\\scripts\\install.ps1 -Services frontend` 或 "
             f"`bash scripts/install.sh --services frontend` 后，审阅并提交 `{front_dir}/package-lock.json` 的 "
             "`react-markdown` 依赖变更。"),
            "正式认证接入后核验登录态变更事件与聊天身份重置。",
            "若生产构建触发 `check-bundle-budget.mjs` 告警，检查分包并评估体积预算。",
        ])
    if "agent" in components:
        directory = components["agent"]["dir"]
        if not legacy:
            tasks.append("在 Agent 私有配置中核对 `OPENAI_BASE_URL`、`OPENAI_MODEL` 和 `OPENAI_API_KEY`。"
                         "模型地址应指向模型服务，避免沿用与前端冲突的示例端口。")
        tasks.append(f"在 `{directory}` 将 `.env.example` 复制为私有 `.env.local`，配置模型。"
                     "测试和生产环境须为 Agent 接入正式认证与 `AccessPolicy`。")
        if "mcp" in components:
            tasks.append("联调 Agent 和 MCP 前核对 `MCP_DELEGATION_ISSUER` 与委托身份。")
    if "mcp" in components:
        tasks.append("MCP 容器监听非回环地址，部署前按服务文档注入 `SECURITY_BEARER_TOKEN` 等凭据。")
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
                     "algorithm": "Python 算法服务", "mcp": "MCP 工具服务"}[role]
        if directory == ".":
            rules.append(f"- {label}位于项目根目录，服务技术约定见下文。")
        else:
            rules.append(f"- [`{directory}/`]({directory}/AGENTS.md) · {label}")
        prefix = "" if directory == "." else f"../{directory}/docs/"
        if role == "agent":
            guide = "business-agent.md"
        elif directory == ".":
            if role == "mcp":
                guide = "onboarding.md"
            elif part["template"] == "python-backend":
                guide = "guide.md"
            else:
                guide = "development.md"
        else:
            guide = "README.md"
        links.append(f"[{label}]({prefix}{guide})")
    return "\n".join(rules), "\n".join(constraints), "# 项目文档\n\n" + "".join(f"- {x}\n" for x in links)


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
        if "agent" in components:
            entry += f"登录后可打开[聊天页面]({url}chat/)。"
        entry += "\n"
    rules, constraints, index = _navigation(components, manifest["standards"])
    template = "legacy/README.md" if legacy else "project/README.md"
    subset = "backend,frontend" if ("frontend" in components and "backend" in components) else next(iter(components))
    _merge(root / "README.md", _template(template).format(components=rows, entry=entry, subset=subset, **project))
    _merge(root / "AGENTS.md", _template("project/AGENTS.md").format(
        name=project["name"], rules=rules, constraints=constraints))
    _merge(root / "docs/README.md", index)
    _merge(root / "docs/STATUS.md", _status(components, project["public_path"], legacy))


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


def _compose(components: dict, environment: str, public_path: str = "/") -> str:
    services = ["services:\n"]
    dev = environment == "local"
    for role, item in components.items():
        template = item["template"]
        spec = contract(template)
        docker = spec.get("docker")
        port = item["ports"]["http"]
        context = ".." if item["dir"] == "." else f"../{item['dir']}"

        if role == "agent" and (dev or any(contract(c["template"]).get("docker") is None for c in components.values())):
            services.append(_template("deploy/agent.yaml").format(
                port=port, context=context, environment=environment,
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

        if role == "agent":
            if dev:
                block.append(f"    env_file:\n      - path: {context}/.env.{environment}\n        required: false\n")
            block.append(
                f"    environment:\n"
                f"      APP_ENV: {environment}\n"
                f"      AGENT_WORKSPACE_DIR: /service/workspace\n"
            )
            if dev:
                block.append(f'    volumes:\n      - "{context}/.agent-workspace:/service/workspace"\n')
            else:
                block.append("    volumes:\n      - agent_workspace:/service/workspace\n")
            block.append(f'    ports:\n      - "127.0.0.1:{port}:{internal}"\n')
        elif template == "react-frontend":
            backend_item = components.get("backend")
            api_target = (
                f"http://backend:{_container_port(backend_item)}"
                if backend_item
                else "${API_PROXY_TARGET:-http://host.docker.internal:15011}"
            )
            block.append(
                f"    environment:\n"
                f"      APP_ENV: production\n"
                f'      FRONTEND_HOST: "0.0.0.0"\n'
                f'      FRONTEND_PORT: "{internal}"\n'
                f'      API_PROXY_TARGET: "{api_target}"\n'
            )
            if "agent" in components:
                block.append(f'      AGENT_PROXY_TARGET: "http://agent:{_container_port(components["agent"])}"\n')
            deps = [dep for dep in ("backend", "agent") if dep in components]
            if deps:
                block.append("    depends_on:\n" + "".join(f"      - {dep}\n" for dep in deps))
            block.append(f'    ports:\n      - "127.0.0.1:{port}:{internal}"\n')
        else:
            if dev:
                block.append(f"    env_file:\n      - {context}/.env.{environment}\n")
            port_key = spec.get("port_key", "SERVER_PORT")
            host_key = _host_env_key(template, port_key)
            block.append("    environment:\n")
            if template in ("java-backend", "mcp"):
                block.append(f"      APP_ENV: {environment}\n")
            elif template == "python-backend":
                block.append(f"      APP__ENV: {environment}\n")
            elif template in ("java-service", "python-service"):
                block.append(f"      SERVICE_ENV: {environment}\n")
            if host_key:
                block.append(f'      {host_key}: "0.0.0.0"\n')
            block.append(f'      {port_key}: "{internal}"\n')
            block.append(f'    ports:\n      - "127.0.0.1:{port}:{internal}"\n')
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


def _scripts(root: Path, manifest: dict, components: dict) -> None:
    if "initializer" not in manifest:
        for script, separator in (("dev.ps1", ", "), ("dev.sh", " ")):
            directories = separator.join(f"'{item['dir']}'" for item in components.values())
            write_text(root / script, _template(f"legacy/{script}").replace("@SERVICES@", directories))
        return
    for extension, separator in (("ps1", ",\n"), ("sh", "\n")):
        records = separator.join(component_lines(manifest, extension))
        for action in ("check", "install", "dev"):
            name = f"{action}.{extension}"
            text = _template(f"scripts/{name}").replace("@COMPONENTS@", records)
            write_text(root / name, text)
    if manifest["wiring"]["agent"]:
        write_text(root / "sync-agent-lock.cjs", _template("scripts/sync-agent-lock.cjs"))


def render(root: Path, manifest: dict) -> None:
    project = manifest["project"]
    items = manifest["components"]
    components = {role: items[role] for role in START_ORDER if role in items}
    _git_files(root, components)
    _documents(root, manifest, components)
    _scripts(root / "scripts", manifest, components)
    write_text(root / "deploy/compose.yaml", _compose(components, "production", project["public_path"]))
    write_text(root / "deploy/compose.dev.yaml", _compose(components, "local", project["public_path"]))
    if "frontend" in components and components["frontend"]["template"] in LEGACY_TEMPLATES:
        write_text(root / "deploy/nginx/default.conf", _nginx(components, project["public_path"]))
