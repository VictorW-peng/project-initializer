"""Offline project checks. No template script is executed by doctor."""
from dataclasses import dataclass, field
import os
from pathlib import Path, PurePosixPath
import re

from .common import (
    APP_TEMPLATES, ENVIRONMENTS, LEGACY_TEMPLATES, blocked, check_path, contract, python_project_identity,
    read_json, read_text,
)
from . import light, startup, xinjing
from .plan import LIGHT_PREFIX, MANIFEST, is_light, loopback_origins, validate_manifest
from .root_assets import bridge_environment, bridge_script, component_lines
from .source import git
from .standards import LINK, auth_references
from .frontend import read_package
from .wiring import AGENT_TARGET, REGISTRY, check_wiring

ROOT_FILES = (
    "AGENTS.md", "README.md", ".gitignore", ".gitattributes",
    "docs/README.md", "docs/STATUS.md", "scripts/dev.sh", "scripts/dev.ps1",
    "deploy/compose.yaml", "deploy/compose.dev.yaml",
)
DOC_LINK = re.compile(r"\]\((?P<url>[^:/#\s)][^:#\s)]*\.md)(?:#[^)]*)?\)")


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self):
        return {
            "ok": not self.errors,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
        }

    def show(self):
        for kind, messages in (("ERROR", self.errors), ("WARNING", self.warnings)):
            for message in messages:
                print(f"{kind} {message}")
        print(f"INFO 体检完成，{len(self.errors)} 项错误，{len(self.warnings)} 项提示")


def read_manifest(root):
    check_path(root / MANIFEST)
    manifest = read_json(root / MANIFEST)
    try:
        validate_manifest(manifest)
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise ValueError(f"项目清单非法 {exc}") from exc
    return manifest


def files(root, agent_dir, errors):
    """Inspect the index as well as unignored files, without reading private values."""
    if (root / ".git").exists():
        names = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard", binary=True)
        paths = [Path(os.fsdecode(s)) for s in names.split(b"\0") if s]
    else:
        paths = [p.relative_to(root) for p in root.rglob("*") if not p.is_dir()]
    for p in paths:
        agent = agent_dir is not None and p.is_relative_to(agent_dir)
        if any(blocked(part, agent) for part in p.parts if part != ".scratch") or ".scratch" in p.parts[1:]:
            errors.append(f"禁止文件或私有配置进入交付范围 {p.as_posix()}")
    return set(paths)


def require(root, entries, errors):
    for name in entries:
        if not (root / name).is_file():
            errors.append(f"缺少文件 {name}")


def inspect_scripts(root, manifest, errors):
    if "startup" in manifest:
        require(root, ["scripts/startup.py", "scripts/startup_contract.py", "scripts/startup.schema.json",
                       "scripts/setup.sh", "scripts/setup.ps1", "scripts/start.sh", "scripts/start.ps1"], errors)
    for extension in ("sh", "ps1"):
        require(root, [f"scripts/{cmd}.{extension}" for cmd in ("check", "install")], errors)
        path = root / "scripts" / f"dev.{extension}"
        if not path.is_file():
            continue
        # Check the generated component list without invoking scripts or inspecting private settings.
        body = read_text(path)
        prefix = "register '" if extension == "sh" else "[pscustomobject]@{Role="
        expected = (",\n" if extension == "ps1" else "\n").join(component_lines(manifest, extension))
        if "sync-agent-lock.cjs" in body:
            errors.append(f"scripts/{path.name} 不应在安装时刷新聊天依赖锁")
        if bridge_script(manifest, extension) not in body:
            errors.append(f"scripts/{path.name} 正式助手身份、应用地址或 Cookie 绑定不匹配")
        if expected not in body or body.count(prefix) != len(manifest["components"]):
            errors.append(f"scripts/{path.name} 的组件、顺序、端口或健康路径与项目清单不一致")



def value(path, key, expected, errors):
    values = re.findall(rf"^{re.escape(key)}=(.*)$", read_text(path), re.M)
    if values != [str(expected)]:
        errors.append(f"{path.parent.name}/{path.name} 的 {key} 与项目配置不一致")


def _check_app_identity(dst: Path, role: str, part: dict, m: dict, report: Report) -> None:
    app_path = dst / "application.json"
    tpl_path = dst / "template.json"
    if not app_path.is_file() or not tpl_path.is_file():
        return
    app = read_json(app_path)
    tpl = read_json(tpl_path)
    expected_name = f"{m['project']['id']}-{role}"
    if app.get("name") != expected_name or app.get("version") != m["project"]["version"]:
        report.errors.append(f"{role}/application.json 项目身份不符")
    if app.get("project_dir") != part["dir"]:
        report.errors.append(f"{role}/application.json project_dir 与布局不一致")
    base = app.get("baseline")
    if (
        not isinstance(base, dict)
        or app.get("template") != tpl.get("repository")
        or app.get("template_dir") != tpl.get("directory")
        or base.get("version") != tpl.get("version")
    ):
        report.errors.append(f"{role}/application.json 与 template.json 不一致")
    elif part.get("source_commit"):
        if base.get("commit") != part["source_commit"]:
            report.errors.append(f"{role}/application.json 来源提交与项目清单不一致")
    elif not base.get("commit"):
        report.warnings.append(f"{role}/application.json 缺少模板基线 commit，正式发布前需补齐")


def _inspect_vite(text: str, backend_port: int | None, errors: list[str], *, shared=False) -> None:
    # Match the standard generic rule separately from /health and the optional Agent slot.
    if backend_port is not None:
        api_key = re.escape(r"`^${paths.apiBaseUrl}(?:/|\\?|$)`")
        routes = re.findall(rf"\bproxy\s*\[\s*{api_key}\s*\]\s*=\s*\{{([^{{}}]*)\}}", text)
        target = (r"""\bconst\s+apiProxyTarget\s*=\s*values\.API_PROXY_TARGET\s*\?\?\s*['"]"""
                  rf"""http://127\.0\.0\.1:{backend_port}['"]\s*;""")
        rewrite = r"\brewrite\s*:\s*\(url\)\s*=>\s*rewriteApiPath\(url,\s*paths\.base\)\s*,?\s*$"
        if shared:
            target = r"\bconst\s+apiProxyTarget\s*=\s*values\.API_PROXY_TARGET\s*;"
            rewrite = r"\brewrite:\s*\(url\) => url\.slice\(paths\.base\.length - 1\)\s*,?\s*$"
        if (not re.search(target, text) or len(routes) != 1
                or not re.search(r"\btarget\s*:\s*apiProxyTarget\s*,", routes[0])
                or not re.search(rewrite, routes[0])):
            errors.append("vite.config.ts 通用 API 代理应指向后端并按 paths.base 重写路径")

    # Normalize the template's prefix forms only, before checking assigned proxy keys.
    text = text.replace("${paths.base}", "/")
    text = re.sub(r"""\bpaths\.base\s*\+\s*(['"`])""", r"\1/", text)
    key = r"""['"`][^'"`\n]*/mcp(?:/[^'"`\n]*|[($][^'"`\n]*)?['"`]"""
    if (re.search(rf"\bproxy\s*\[\s*{key}\s*\]\s*=", text)
            or re.search(rf"\bproxy\s*:\s*\{{[^;]*?{key}\s*:", text)):
        errors.append("vite.config.ts 禁止向浏览器代理 /mcp")


def _inspect_nginx(text: str, application: bool, errors: list[str]) -> None:
    text = re.sub(r"#.*", "", text)
    # Keep placeholders distinct from literal root paths while scanning location blocks.
    text = re.sub(r"\$\{(\w+)\}", r"@\1@", text)
    targets = {}
    for route, body in re.findall(r"\blocation\s+([^{}\n]+)\{([^{}]*)\}", text):
        key = " ".join(route.split())
        for upstream in re.findall(r"\bproxy_pass\s+([^;]+);", body):
            targets.setdefault(key, []).append(upstream.strip())
            if re.search(r"/mcp(?:/|\s|$)", key.replace("@BASE@", "/") + " " + upstream):
                errors.append("deploy/nginx/site.conf.template 禁止向浏览器代理 /mcp")
    if application and (targets.get("= @BASE@api") != ["@API_PROXY_TARGET@/api"]
                        or targets.get("^~ @BASE@api/") != ["@API_PROXY_TARGET@/api/"]):
        errors.append("deploy/nginx/site.conf.template 应将 BASE 下的 api 和 api/ 代理至后端对应路径")


def inspect_browser(root: Path, front: Path, manifest: dict, errors: list[str]) -> None:
    """Inspect active declarations in the generated layouts, not optional proxy slots."""
    wired = manifest["wiring"]["agent"]
    target = manifest["wiring"].get("application", {}).get("api_target")
    registry = front / REGISTRY
    if not manifest["components"].get("agent", {}).get("frontend_dir"):
        if (front / "src/modules/agent").exists() or (not wired and (root / "services/agent").exists()):
            errors.append("未选 Agent 却存在 Agent 工程或前端模块")
        if registry.is_file():
            code = re.sub(r"(?m)^\s*//.*|/\*[\s\S]*?\*/", "", read_text(registry))
            if (re.search(r"""(?m)^\s*import\b.*['"][^'"]*/modules/agent/""", code)
                    or re.search(r"\bappModules\b[^;]*=\s*[^;]*\[[^\]]*\bagent\b", code)):
                errors.append(f"{REGISTRY} 未选 Agent 却注册了 Agent 模块")

    vite = front / "vite.config.ts"
    if vite.is_file():
        text = re.sub(r"(?m)^\s*//.*|/\*[\s\S]*?\*/", "", read_text(vite))
        port = manifest["components"][target]["ports"]["http"] if target else None
        _inspect_vite(text, port, errors, shared=is_light(manifest))
    nginx = front / "deploy/nginx/site.conf.template"
    if nginx.is_file():
        _inspect_nginx(read_text(nginx), "application" in manifest["wiring"], errors)

    if "application" not in manifest["wiring"]:
        return
    backend = manifest["components"][target]
    port = contract(backend["template"])["docker"]["container_port"]
    for name in ("deploy/compose.yaml", "deploy/compose.dev.yaml"):
        path = root / name
        if not path.is_file():
            continue
        # Generated Compose uses a two-space service key and environment mappings.
        compose = read_text(path)
        service = re.search(r"(?m)^  frontend:\s*\n((?:    .*\n?)*)", compose)
        block = service[1] if service else ""
        targets = re.findall(r"""(?m)^ +API_PROXY_TARGET: *['"]?([^'"\s]+)""", block)
        if targets != [f"http://{target}:{port}"]:
            errors.append(f"{name} 前端 API_PROXY_TARGET 应指向 {target} 容器端口 {port}")
        if is_light(manifest):
            service = re.search(r"(?m)^  agent:\s*\n((?:    .*\n?)*)", compose)
            settings = service[1] if service else ""
            environment = "local" if ".dev." in name else "production"
            if (bridge_environment(manifest, "agent", environment) not in settings
                    or f"http://127.0.0.1:{port}{LIGHT_PREFIX}/health" not in settings
                    or f'127.0.0.1:{backend["ports"]["http"]}:{port}"' not in settings
                    or f"APP_ENV: {environment}\n" not in settings
                    or "AGENT_BRIDGE_TOKEN:" in settings or "AGENT_BRIDGE_BASE_URL:" in settings
                    or re.search(r"(?m)^  backend:", compose)):
                errors.append(f"{name} 轻量应用需同端口、正式认证且禁用远程桥接")
        if backend["template"] == "python-backend":
            service = re.search(r"(?m)^  backend:\s*\n((?:    .*\n?)*)", compose)
            settings = service[1] if service else ""
            environment = "local" if ".dev." in name else "production"
            inspect_python_compose(settings, name, manifest, errors, environment=environment)
        if wired:
            expected = contract("agent")["docker"]["container_port"]
            if re.findall(r'(?m)^ +AGENT_PROXY_TARGET: *"([^"]*)"', block) != [f"http://agent:{expected}"]:
                errors.append(f"{name} AGENT_PROXY_TARGET 应指向助手容器")
        if not wired and re.search(r"""(?m)^ +AGENT_PROXY_TARGET: +['"]?[^'"\s#]""", block):
            errors.append(f"{name} 未选 Agent 却配置了 AGENT_PROXY_TARGET")


def inspect_python_compose(body, name, manifest, errors, *, environment=None):
    """Check the generated backend service, or its component's production Compose."""
    backend = manifest["components"]["backend"]
    internal = contract(backend["template"])["docker"]["container_port"]
    mapping = f"127.0.0.1:{backend['ports']['http']}:{internal}"
    lines = {line.strip() for line in body.splitlines()}
    if f'- "{mapping}"' not in lines or f'SERVER__PORT: "{internal}"' not in lines:
        errors.append(f"{name} Python 端口映射应为 {mapping}")
    expected = environment or "production"
    if f'APP__ENV: {expected}' not in lines:
        errors.append(f"{name} APP__ENV 应为 {expected}")
    if environment and f'AUTH__COOKIE_PATH: "{manifest["project"]["public_path"]}api"' not in lines:
        errors.append(f"{name} AUTH__COOKIE_PATH 与站点路径不符")
    if expected == "production":
        origins = re.findall(r"(?m)^ +AUTH__WEB_ORIGINS: *(.*?) *$", body)
        # The component passes through the deployment variable with an empty YAML key.
        passthrough = environment is None and origins == [""]
        marker = r'"?\$\{AUTH__WEB_ORIGINS(?::\?[^}]*)?\}"?'
        if not passthrough and (len(origins) != 1 or not re.fullmatch(marker, origins[0])):
            errors.append(f"{name} 需从部署环境注入 AUTH__WEB_ORIGINS")


def inspect_python_settings(path, project, env, report):
    value(path, "APP__ENV", env, report.errors)
    value(path, "APP__SERVICE_NAME", project["id"] + "-backend", report.errors)
    value(path, "APP__SERVICE_VERSION", project["version"], report.errors)
    value(path, "APP__API_PREFIX", "/api", report.errors)
    text = read_text(path)
    missing = []
    for key, pattern in (("AUTH__EXPIRE_MINUTES", r"[1-9][0-9]*"), ("AUTH__COOKIE_PERSISTENT", "true|false")):
        configured = re.findall(rf"^{key}=(.*)$", text, re.M)
        if not configured:
            missing.append(key)
        elif len(configured) != 1 or not re.fullmatch(pattern, configured[0], re.I):
            report.errors.append(f"{path.parent.name}/{path.name} 的 {key} 配置无效")
    if missing:
        report.warnings.append(f"{path.parent.name}/{path.name} 未声明 {', '.join(missing)}，请核对 Python 会话配置")


def _copies_development_entry(stage, entry, target):
    # Both application templates inherit WORKDIR /app from base.
    workdir = PurePosixPath("/app")
    for line in stage.splitlines():
        fields = line.split()
        if not fields:
            continue
        instruction = fields[0].upper()
        if instruction == "FROM":
            break
        if instruction == "WORKDIR" and len(fields) == 2:
            workdir /= fields[1]
        if instruction == "COPY" and len(fields) == 3 and fields[1] == entry:
            destination = workdir / fields[2]
            if fields[2].endswith("/"):
                destination /= "container.sh"
            if destination == target:
                return True
    return False


def inspect_development_backend(root, part, report, *, startup=False):
    directory = part["dir"]
    dst = root / directory
    recipe = dst / "Dockerfile"
    if not recipe.is_file():
        return  # Missing Dockerfile is already a component error.
    text = read_text(recipe).replace("\\\n", "")
    stage = re.search(r"(?im)^[ \t]*FROM[ \t]+\S+[ \t]+AS[ \t]+development[ \t]*$", text)
    if not stage:
        report.warnings.append(f"{directory}/Dockerfile 缺少 development 阶段，开发 Compose 不可用。"
                               "可用原生脚本，或换用带该阶段的来源重新生成。")
        return
    entry = "deploy/development/container.sh"
    target = PurePosixPath("/app/container.sh" if part["template"] == "java-backend" else "/app/scripts/container.sh")
    if not _copies_development_entry(text[stage.end():], entry, target):
        report.errors.append(f"{directory}/Dockerfile 的 development 阶段需将 {entry} 复制到 {target}")
    require(root, [f"{directory}/{entry}", f"{directory}/.dockerignore"], report.errors)
    ignore = dst / ".dockerignore"
    if ignore.is_file() and f"!{entry}" not in read_text(ignore).splitlines():
        report.errors.append(f"{directory}/.dockerignore 需允许 development 入口 {entry}")
    path = root / "deploy/compose.dev.yaml"
    if not path.is_file():
        return
    service = re.search(r"(?m)^  backend:\n((?:    .*\n?)*)", read_text(path))
    body = service[1] if service else ""
    context = ".." if directory == "." else f"../{directory}"
    env_files = (f"    env_file:\n      - path: {context}/.env.local\n"
                 f"      - path: {context}/.env.local.local\n        required: false\n")
    if startup:
        env_files = (f"    env_file:\n      - path: {context}/.env.local\n"
                     f"      - path: {context}/.env.local.compose.local\n        required: true\n        format: raw\n")
    if f"    build:\n      context: {context}\n      target: development\n" not in body or env_files not in body:
        report.errors.append("deploy/compose.dev.yaml 后端需使用 development 构建阶段及按序加载本地配置")


def inspect_component(root, role, part, m, visible, report):
    errors = report.errors
    directory = Path(part["dir"])
    dst = root / directory
    template = part["template"]
    check_path(dst)
    if not dst.is_dir():
        errors.append(f"缺少组件目录 {directory}")
        return
    entries = ["AGENTS.md"]
    if (dst / "service.sh").is_file() or (dst / "service.ps1").is_file():
        entries += ["service.sh", "service.ps1"]
    elif (dst / "dev.sh").is_file() or (dst / "dev.ps1").is_file():
        entries += ["dev.sh", "dev.ps1"]
    else:
        entries += ["start.sh", "stop.sh", "windows/start.ps1", "windows/stop.ps1"]
        if "initializer" in m:
            entries += ["install.sh", "windows/install.ps1"]

    has_modern_app_meta = template in APP_TEMPLATES and (
        template in ("react-frontend", "java-backend", "python-backend") or (dst / "template.json").is_file()
    )
    if has_modern_app_meta:
        entries.extend(["template.json", "application.json", "Dockerfile"])

    if role == "frontend":
        entries.extend(["package.json", "package-lock.json", "vite.config.ts", "src/app/App.tsx"])
        if template == "react-frontend":
            entries.extend(["src/app/modules/registry.ts", "deploy/nginx/site.conf.template"])
            entries.extend(f"runtime-config/runtime-config.{env}.json" for env in ENVIRONMENTS)
        key = "FRONTEND_PORT"
    elif role == "agent":
        entries.extend(["template.json", "application.json", "scripts/template.py", "pyproject.toml", "uv.lock"])
        entries += ["app/business/agent.py", "Dockerfile", "compose.yaml"]
        key = "SERVER_PORT"
    else:
        entries.extend(["pom.xml"] if template.startswith("java") else ["pyproject.toml", "uv.lock"])
        key = contract(template)["port_key"]
    if template.endswith("-service") or role in ("agent", "frontend"):
        if not (dst / "tests").is_dir():
            errors.append(f"{role} 缺少工程测试")
    require(root, [(directory / s).as_posix() for s in entries], errors)

    if has_modern_app_meta:
        _check_app_identity(dst, role, part, m, report)
        if template in ("java-backend", "python-backend") and "startup" not in m:
            inspect_development_backend(root, part, report, startup="startup" in m)

    if template == "python-backend" and "application" in m["wiring"]:
        exporter = dst / "scripts/export_openapi.py"
        require(root, [(directory / name).as_posix() for name in (
            "scripts/export_openapi.py", "compose.yaml", "docs/database/README.md",
        )], errors)
        if exporter.is_file() and "--scope" not in read_text(exporter):
            report.warnings.append(f"{directory}/scripts/export_openapi.py 未发现 --scope application，请核对模板后再同步")
        if "startup" not in m and (dst / "compose.yaml").is_file():
            inspect_python_compose(read_text(dst / "compose.yaml"), f"{directory}/compose.yaml", m, errors)
        if python_project_identity(dst) != (f"{m['project']['id']}-backend", m["project"]["version"]):
            errors.append(f"{directory}/pyproject.toml、uv.lock 项目身份不符")

    if template == "react-frontend":
        try:
            package, _ = read_package(dst)
            if (package["name"], package["version"]) != (m["project"]["id"] + "-frontend", m["project"]["version"]):
                errors.append(f"{directory}/package.json 项目身份不符")
        except (OSError, ValueError) as exc:
            errors.append(f"{directory} 前端依赖检查失败 {exc}")
        inspect_browser(root, dst, m, errors)

    if role == "agent":
        if is_light(m):
            light.check_service(dst, errors, startup="startup" in m)
            if "startup" in m:
                report.warnings.append("轻量应用按首次启动清单准备 PostgreSQL 和首管。开发缺模型时可登录但不能发送。")
            else:
                report.warnings.append("轻量应用运行前需部署方提供 AGENT_ID、PostgreSQL、首管、网页来源和模型设置")
        elif not m["wiring"].get("agent_bridge"):
            report.warnings.append("Agent 正式认证需按业务核验 AccessPolicy")
        app = read_json(dst / "application.json")
        if app["name"] != m["project"]["id"] + "-" + role or app["version"] != m["project"]["version"]:
            errors.append(f"{role}/application.json 项目身份不符")
        if app["backend_dir"] != part["dir"] or app.get("frontend_dir") != part.get("frontend_dir"):
            errors.append("Agent 挂载目录不一致")
    if m.get("startup", {}).get("schema_version") == 2:
        if directory / ".env.example" not in visible or directory / "startup.json" not in visible:
            errors.append(f"{role} 声明或样例未进入公开范围")
        return
    for env in (("example",) if role == "agent" else ENVIRONMENTS):
        path = dst / (".env." + env)
        relative = path.relative_to(root)
        if not path.is_file():
            errors.append(f"缺少标准配置 {relative.as_posix()}")
            continue
        if relative not in visible:
            errors.append(f"标准配置被忽略 {relative.as_posix()}")
            continue
        value(path, key, part["ports"]["http"], errors)
        if role == "frontend":
            value(path, "PUBLIC_PATH", m["project"]["public_path"], errors)
            if not m["wiring"]["agent"] and any(v.strip() not in ("", "''", '""') for v in AGENT_TARGET.findall(read_text(path))):
                errors.append(f"{relative.as_posix()} 未选 Agent 却启用了 AGENT_PROXY_TARGET")
            if "backend" in m["components"] or is_light(m):
                backend_port = m["components"]["agent" if is_light(m) else "backend"]["ports"]["http"]
                value(path, "API_PROXY_TARGET", f"http://127.0.0.1:{backend_port}", errors)
        if role == "backend" and "application" in m["wiring"]:
            prefix = "AUTH__" if template == "python-backend" else "AUTH_"
            if template == "python-backend":
                inspect_python_settings(path, m["project"], env, report)
            value(path, prefix + "COOKIE_PATH", m["project"]["public_path"] + "api", errors)
            if env in ("local", "test"):
                web_port = m["components"]["frontend"]["ports"]["http"]
                value(path, prefix + "WEB_ORIGINS", ",".join(loopback_origins(web_port)), errors)
        if role == "backend" and template in ("java-backend", "java-react"):
            vals = re.findall(r"^PYTHON_SERVICE_ENABLED=(.*)$", read_text(path), re.M)
            if vals and vals != ["false"]:
                report.warnings.append(f"{path.parent.name}/{path.name} 已启用 PYTHON_SERVICE_ENABLED，请核对下游接口与令牌")
    if not (dst / "Dockerfile").is_file():
        report.warnings.append(f"{role} 部署需提供外部镜像 {role.upper()}_IMAGE")


def inspect(root: Path) -> Report:
    report = Report()
    errors = report.errors
    try:
        m = read_manifest(root)
        startup.inspect(root, m, report)
        if m.get("startup", {}).get("schema_version") != 2:
            report.warnings.append("旧工程仅检查公开清单，不读取环境文件")
            return report
        parts = m["components"]
        require(root, ROOT_FILES, errors)
        if "initializer" in m:
            inspect_scripts(root, m, errors)
        if "frontend" in parts and parts["frontend"]["template"] in LEGACY_TEMPLATES:
            require(root, ["deploy/nginx/default.conf"], errors)
        if m["standards"]:
            require(root, ["standards/README.md"], errors)
        for group in m["standards"]:
            if not (root / "standards" / group).exists():
                errors.append(f"缺少规范 {group}")
        agent = Path(parts["agent"]["dir"]) if "agent" in parts else None
        visible = files(root, agent, errors)
        if "auth-contract.md" in m["standards"]:
            for name in auth_references(root / "standards"):
                path = Path("standards") / name
                if path not in visible or not (root / path).is_file():
                    errors.append(f"规范引用缺失或被忽略 {path.as_posix()}")
        entries = {Path("README.md"), Path("docs/README.md"), Path("AGENTS.md")}
        for part in parts.values():
            entries.update(Path(part["dir"]) / name for name in ("docs/README.md", "AGENTS.md"))
        for p in visible:
            if p.suffix.lower() != ".md" or not (root / p).is_file():
                continue
            body = read_text(root / p)
            for match in LINK.finditer(body):
                dest = (root / p.parent / match["url"]).resolve()
                if not dest.is_relative_to(root) or not dest.exists():
                    errors.append(f"规范链接无效 {p.as_posix()} → {match['url']}")
            if p in entries:
                for match in DOC_LINK.finditer(body):
                    if LINK.fullmatch(match[0]):
                        continue
                    dest = (root / p.parent / match["url"]).resolve()
                    if not dest.is_relative_to(root) or not dest.is_file():
                        errors.append(f"文档链接无效 {p.as_posix()} → {match['url']}")
        for role, part in parts.items():
            inspect_component(root, role, part, m, visible, report)
        xinjing.inspect(root, m, report)
        if m["wiring"].get("agent_bridge"):
            for name, env in (("compose.yaml", "production"), ("compose.dev.yaml", "local")):
                body = read_text(root / "deploy" / name)
                for role in ("backend", "agent"):
                    service = re.search(rf"(?m)^  {role}:\s*\n((?:    .*\n?)*)", body)
                    if not service or bridge_environment(m, role, env) not in service[1]:
                        errors.append(f"deploy/{name} {role} 桥接环境配置不匹配")
        if "agent" in parts:
            check_wiring(root, m, errors, report.warnings)
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
        errors.append(f"项目检查失败 {exc}")
    return report
