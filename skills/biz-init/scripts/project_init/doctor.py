"""Offline project checks. No template script is executed by doctor."""
from dataclasses import dataclass, field
import os
from pathlib import Path
import re

from .common import APP_TEMPLATES, ENVIRONMENTS, LEGACY_TEMPLATES, blocked, check_path, contract, read_json, read_text
from .plan import MANIFEST, validate_manifest
from .root_assets import component_lines
from .source import git
from .standards import LINK
from .wiring import check_wiring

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
    for extension in ("sh", "ps1"):
        require(root, [f"scripts/{cmd}.{extension}" for cmd in ("check", "install")], errors)
        path = root / "scripts" / f"dev.{extension}"
        if not path.is_file():
            continue
        # Check the generated component list without invoking scripts or inspecting private settings.
        body = read_text(path)
        prefix = "register '" if extension == "sh" else "[pscustomobject]@{Role="
        expected = (",\n" if extension == "ps1" else "\n").join(component_lines(manifest, extension))
        if expected not in body or body.count(prefix) != len(manifest["components"]):
            errors.append(f"scripts/{path.name} 的组件、顺序、端口或健康路径与项目清单不一致")
    if manifest["wiring"]["agent"]:
        require(root, ["scripts/sync-agent-lock.cjs"], errors)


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
        key = "FRONTEND_PORT"
    elif role in ("agent", "mcp"):
        entries.extend(["template.json", "application.json", "scripts/template.py", "pyproject.toml", "uv.lock"])
        entries += ["app/business/agent.py", "Dockerfile", "compose.yaml"] if role == "agent" else ["src/app/main.py"]
        key = "SERVER_PORT"
    else:
        entries.extend(["pom.xml"] if template.startswith("java") else ["pyproject.toml", "uv.lock"])
        key = contract(template)["port_key"]
    if template.endswith("-service") or role in ("agent", "mcp", "frontend"):
        if not (dst / "tests").is_dir():
            errors.append(f"{role} 缺少工程测试")
    require(root, [(directory / s).as_posix() for s in entries], errors)

    if has_modern_app_meta:
        _check_app_identity(dst, role, part, m, report)

    if role == "agent":
        report.warnings.append("Agent 正式认证需按业务核验 AccessPolicy")
        if "mcp" in m["components"]:
            report.warnings.append("请核对 Agent 与 MCP 的 MCP_DELEGATION_ISSUER")
    version = None
    if role in ("agent", "mcp"):
        app = read_json(dst / "application.json")
        if app["name"] != m["project"]["id"] + "-" + role or app["version"] != m["project"]["version"]:
            errors.append(f"{role}/application.json 项目身份不符")
        if role == "agent" and (app["backend_dir"] != part["dir"] or app.get("frontend_dir") != part.get("frontend_dir")):
            errors.append("Agent 挂载目录不一致")
        if role == "mcp":
            tpl = read_json(dst / "template.json")
            app_tpl = app.get("template")
            valid_keys = isinstance(app_tpl, dict) and set(app_tpl) in (
                set(tpl), {"name", "version", "repository", "commit"},
            )
            if not valid_keys or any(app_tpl.get(k) != v for k, v in tpl.items()):
                errors.append("MCP application.json 与 template.json 不一致")
            elif "commit" in app_tpl:
                if part.get("source_commit") and app_tpl["commit"] != part["source_commit"]:
                    errors.append("MCP application.json 来源提交与项目清单不一致")
            else:
                report.warnings.append("MCP application.json 缺少模板来源（repository/commit），正式打包前需补齐")
            demo_contract = dst / "tests/contracts/demo-tools.json"
            if demo_contract.is_file():
                version = read_json(demo_contract)["definition_version"]
                if part.get("definition_version") and part["definition_version"] != version:
                    errors.append("MCP 工具定义版本与 demo 契约快照不一致")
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
            if "backend" in m["components"]:
                backend_port = m["components"]["backend"]["ports"]["http"]
                value(path, "API_PROXY_TARGET", f"http://127.0.0.1:{backend_port}", errors)
        if role == "backend" and template in ("java-backend", "java-react"):
            vals = re.findall(r"^PYTHON_SERVICE_ENABLED=(.*)$", read_text(path), re.M)
            if vals and vals != ["false"]:
                report.warnings.append(f"{path.parent.name}/{path.name} 已启用 PYTHON_SERVICE_ENABLED，请核对下游接口与令牌")
        if role == "mcp":
            if version is not None:
                value(path, "APP_SERVICE_VERSION", version, errors)
            else:
                vals = re.findall(r"^APP_SERVICE_VERSION=(.*)$", read_text(path), re.M)
                if len(vals) != 1 or not vals[0].strip():
                    errors.append(f"{path.parent.name}/{path.name} 缺少有效的 APP_SERVICE_VERSION")
    if not (dst / "Dockerfile").is_file():
        report.warnings.append(f"{role} 部署需提供外部镜像 {role.upper()}_IMAGE")


def inspect(root: Path) -> Report:
    report = Report()
    errors = report.errors
    try:
        m = read_manifest(root)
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
        if m["wiring"]["agent"]:
            check_wiring(root, m, errors, report.warnings)
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
        errors.append(f"项目检查失败 {exc}")
    return report
