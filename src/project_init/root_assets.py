"""Render the shared project files from the resolved component plan."""
from pathlib import Path

from .common import ENVIRONMENTS, contract, read_text, resource, write_text


# Dependencies first. This order also keeps new and add output identical.
START_ORDER = ("mcp", "algorithm", "backend", "agent", "frontend")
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


def _status(components: dict, base: str) -> str:
    tasks = []
    if "frontend" in components and "agent" in components:
        tasks.extend([
            "在 `frontend/` 执行一次 `npm install`，同步并提交含 `react-markdown` 的 `package-lock.json`。",
            "正式认证接入后补齐跨标签页登录态变更通知，并验证聊天身份重置。",
            "若生产构建触发 `check-bundle-budget.mjs` 告警，检查分包并评估体积预算。",
        ])
    if "agent" in components:
        directory = components["agent"]["dir"]
        tasks.append(f"在 `{directory}` 将 `.env.example` 复制为私有 `.env.local`，配置模型。"
                     "测试和生产环境须为 Agent 接入正式认证与 `AccessPolicy`。")
        if "mcp" in components:
            tasks.append("联调 Agent 和 MCP 前核对 `MCP_DELEGATION_ISSUER` 与委托身份。")
    if "mcp" in components:
        tasks.append("MCP 容器监听非回环地址，部署前按服务文档注入 `SECURITY_BEARER_TOKEN` 等凭据。")
    if components.get("backend", {}).get("template") == "java-react":
        tasks.append("旧版 `PythonServiceClient` 保持关闭，启用前确认目标服务、接口和认证方式并完成联调。")
    for role in components:
        if role != "agent":
            tasks.append(f"`{role}` 缺少 Dockerfile，部署前提供外部镜像变量 `{role.upper()}_IMAGE`。")
    if "frontend" in components:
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
    if "frontend" in components:
        links.append("[跨组件开发指南](development.md)")
        if components["backend"]["template"] == "java-react":
            links.append("[应用能力选择](feature-selection.md)")
            constraints.append("- Java 业务代码放在 `backend/platform-business/`。修改接口时核对权限码、OpenAPI 快照和前端映射。")
        else:
            constraints.append("- Python 后端的装配入口为 `backend/src/app/bootstrap/`。以 FastAPI OpenAPI 为准，同步前端类型。")
        constraints.append("- 开发前阅读[跨组件开发指南](docs/development.md)。前端沿用宿主的请求和认证机制。")

    for role, part in components.items():
        directory = part["dir"]
        if role == "backend":
            label = "Java 业务后端" if part["template"].startswith("java") else "Python 业务后端"
        else:
            label = {"frontend": "React 前端", "agent": "AI 智能体服务",
                     "algorithm": "Python 算法服务", "mcp": "MCP 工具服务"}[role]
        if directory == ".":
            rules.append(f"- {label}位于项目根目录，服务技术约定见下文。")
        else:
            rules.append(f"- [`{directory}/`]({directory}/AGENTS.md) · {label}")
        prefix = "" if directory == "." else f"../{directory}/docs/"
        if role == "agent":
            guide = "business-agent.md"
        elif directory == ".":
            # Flat services already have their native index appended to this page.
            guide = "onboarding.md" if role == "mcp" else "development.md"
        else:
            guide = "README.md"
        links.append(f"[{label}]({prefix}{guide})")
    return "\n".join(rules), "\n".join(constraints), "# 项目文档\n\n" + "".join(f"- {x}\n" for x in links)


def _documents(root: Path, project: dict, components: dict, standards: list[str]) -> None:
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
    rules, constraints, index = _navigation(components, standards)
    _merge(root / "README.md", _template("project/README.md").format(components=rows, entry=entry, **project))
    _merge(root / "AGENTS.md", _template("project/AGENTS.md").format(
        name=project["name"], rules=rules, constraints=constraints))
    _merge(root / "docs/README.md", index)
    _merge(root / "docs/STATUS.md", _status(components, project["public_path"]))


def _compose(components: dict, environment: str) -> str:
    services = ["services:\n"]
    for role, item in components.items():
        port = item["ports"]["http"]
        context = ".." if item["dir"] == "." else f"../{item['dir']}"
        if role == "agent":
            services.append(_template("deploy/agent.yaml").format(
                port=port, context=context, environment=environment,
            ))
            continue
        services.append(_template("deploy/external.yaml").format(
            role=role, image=role.upper() + "_IMAGE", port=port,
            internal=80 if role == "frontend" else port,
        ))
        if role == "frontend":
            services.append("    volumes:\n      - ./nginx/default.conf:/etc/nginx/conf.d/default.conf:ro\n"
                            "    depends_on:\n      - backend\n")
            if "agent" in components:
                services.append("      - agent\n")
        else:
            services.append(f"    env_file:\n      - {context}/.env.{environment}\n    environment:\n")
            template = item["template"]
            port_key = "SERVER_PORT" if role == "mcp" else contract(template)["port_key"]
            if template != "java-react":
                host_key = port_key.removesuffix("PORT") + "HOST"
                services.append(f'      {host_key}: "0.0.0.0"\n')
            services.append(f'      {port_key}: "{port}"\n')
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


def render(root: Path, manifest: dict) -> None:
    project = manifest["project"]
    items = manifest["components"]
    components = {role: items[role] for role in START_ORDER if role in items}
    _git_files(root, components)
    _documents(root, project, components, manifest["standards"])
    for script, separator in (("dev.ps1", ", "), ("dev.sh", " ")):
        directories = separator.join(f"'{item['dir']}'" for item in components.values())
        write_text(root / "scripts" / script, _template(f"scripts/{script}").replace("@SERVICES@", directories))
    write_text(root / "deploy/compose.yaml", _compose(components, "production"))
    write_text(root / "deploy/compose.dev.yaml", _compose(components, "local"))
    if "frontend" in components:
        write_text(root / "deploy/nginx/default.conf", _nginx(components, project["public_path"]))
