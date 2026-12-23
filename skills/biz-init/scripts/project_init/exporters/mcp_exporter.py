import re
import subprocess
import sys
from pathlib import Path

from ..common import (
    ENVIRONMENTS, contract, copy_tree, read_json, read_text, resource, set_env, write_json, write_text,
)


def _service_overview(dst: Path, flat: bool, port: int) -> None:
    docs = dst / "docs"
    templates = resource("templates/mcp")
    glossary = "mcp-glossary.md" if flat else "../CONTEXT.md"
    win_readme = "../scripts/windows/README.md" if (dst / "scripts/windows/README.md").is_file() else "../windows/README.md"
    docker_lines = []
    if (docs / "docker.md").is_file():
        docker_lines.append("\n- [Docker 本地调试](docker.md)说明容器构建与本机试跑。")
    if (docs / "releases/README.md").is_file():
        docker_lines.append("\n- [Linux 源码与镜像交付](releases/README.md)说明正式打包、部署与回滚。")
    docker_doc = "".join(docker_lines)
    write_text(
        docs / "README.md",
        read_text(templates / "README.md")
        .replace("@GLOSSARY@", glossary)
        .replace("@WINDOWS_README@", win_readme)
        .replace("@DOCKER_DOC@", docker_doc),
    )
    onboarding_text = read_text(templates / "onboarding.md").replace("@WINDOWS_README@", win_readme)
    if (dst / "service.sh").is_file():
        onboarding_text = onboarding_text.replace(
            "`@VERIFY_CMD@`", "`bash ./service.sh verify`（Windows 使用 `.\\service.ps1 verify`）"
        )
    else:
        onboarding_text = onboarding_text.replace("@VERIFY_CMD@", "bash ./verify.sh")
    write_text(docs / "onboarding.md", onboarding_text)

    context = dst / "CONTEXT.md"
    if flat:
        context = context.rename(docs / glossary)
    terms = read_text(context).replace("它同时服务于平台维护者（做模板）和业务同事（派生工程）。", "")
    terms = re.sub(r"(?m)^\*\*(模板|派生工程)\*\*：\n.+\n_Avoid_: .+\n\n", "", terms)
    if flat:
        terms = terms.replace("](docs/observability.md)", "](observability.md)")
    write_text(context, terms)

    readme = read_text(dst / "README.md").replace("# MCP Service Template", "# MCP 工具服务")
    readme = readme.replace("单进程 MCP 服务模板", "单进程 MCP 服务")
    readme = readme.replace("完成[派生初始化](docs/onboarding.md)后，在干净的业务标签上", "在干净的业务标签上")
    readme = readme.replace("模板本身可直接[试跑 Docker](docs/docker.md)。", "本机可直接[试跑 Docker](docs/docker.md)。")
    readme = readme.replace("服务源码与命令都在服务根目录 `backend/` 内：\n\n```bash\ncd backend\n",
                            "在本服务目录执行：\n\n```bash\n")
    readme = readme.replace("](backend/", "](").replace("[backend/", "[")
    readme = readme.replace("backend/src/app/modules/demo/", "src/app/modules/demo/")
    readme = readme.replace("backend/scripts/release.py", "scripts/release.py")
    readme = readme.replace("业务模块直接替换 `src/app/modules/demo/`。",
                            "替换 `src/app/modules/demo/` 时参照[业务接入](docs/onboarding.md)。")
    write_text(dst / "README.md", readme)

    rules = read_text(dst / "AGENTS.md").replace("](../docs/", "](docs/")
    # Upstream places the audit rule after the last skills subsection without a heading.
    rules = re.sub(r"(?m)^## Agent skills\n\n(?:### (?:Issue tracker|Triage labels|Domain docs)\n\n"
                   r".+\]\(docs/agents/[\w-]+\.md\)。\n+){3}",
                   "", rules)
    if "## Agent skills" in rules:
        raise ValueError("MCP 的 AGENTS.md 协作章节已变化，请核对上游文档结构")
    rules = re.sub(r"(?m)^本目录是一个单进程 MCP 服务(?:模板)?.*$",
                   "本目录运行单进程 MCP 服务，示例模块位于 `src/app/modules/demo/`。", rules)
    rules = re.sub(r"(?m)^- 派生工程先读 .*$",
                   "- 以 `application.json` 为工程身份，保留 `template.json` 和锁文件。开发前阅读"
                   "[业务接入](docs/onboarding.md)和[模块与开发边界](docs/structure.md)。", rules)
    rules = re.sub(r"(?m)^跨项目通用要求见 `standards/README.md`.*$",
                   "跨项目通用要求见[公共工程规范](standards/README.md)。", rules)
    rules = rules.replace("随模板提交", "随源码提交").replace("默认端口 18082", f"默认端口 {port}")
    rules = rules.replace(".scratch/、.runtime/", ".runtime/").replace(
        "独立验收入口为 examples/equipment/verify.py", "接入和验证见[设备示例](examples/equipment/README.md)")
    write_text(dst / "AGENTS.md", rules)

    win_doc = dst / "scripts/windows/README.md"
    if win_doc.is_file():
        write_text(win_doc, read_text(win_doc).replace("](../../../docs/", "](../../docs/"))


def _technical_guides(docs: Path, port: int) -> None:
    guide = read_text(docs / "guide.md").replace("](../backend/", "](../").replace("[backend/", "[")
    guide = re.sub(
        r"\A# Python MCP Template\n+(?:本页命令与源码路径[^\n]*\n+)?单进程 MCP 服务模板.*",
        "# MCP 运行与配置\n\n服务使用一个 ASGI 应用和一个 `/mcp` 入口，默认直连，可选 Nacos 注册。",
        guide,
    )
    guide = guide.replace("mcp-service-template/", "./").replace("派生与注册指南", "业务接入")
    guide = guide.replace("在服务根目录 `backend/` 执行：", "在本服务目录执行：")
    guide = guide.replace("backend/.venv/bin/python", ".venv/bin/python")
    guide = guide.replace("127.0.0.1:18082", f"127.0.0.1:{port}").replace(
        "派生后由 `application.json` 提供，原始模板由 `pyproject.toml` 提供", "由 `application.json` 提供")
    guide = re.sub(r"(?m)^在模板开发目录运行 .*\n\n", "", guide)
    guide = re.sub(r"(?m)^设备巡检示例的启用.*$", "四种数据源的配置和验证见[设备示例](../examples/equipment/README.md)。", guide)
    guide = guide.replace("；设备独立验证：`.venv/bin/python examples/equipment/verify.py`", "")
    guide = guide.replace("及 1.2→1.3 迁移", "")
    guide = guide.replace("（MCP-03）", "").replace("（MCP-04）", "").replace("受控执行与外部依赖mcp-03", "受控执行与外部依赖")
    write_text(docs / "guide.md", guide)

    docker_doc = docs / "docker.md"
    if docker_doc.is_file():
        text = read_text(docker_doc).replace("](../backend/", "](../")
        text = text.replace("在服务根目录 `backend/` 执行。", "在本服务目录执行。")
        write_text(docker_doc, text)

    structure = read_text(docs / "structure.md").replace("派生指南", "业务接入")
    structure = structure.replace("`standards/templates/service-feature-design.md`（派生时复制）",
                                  "[服务功能设计](standards/templates/service-feature-design.md)")
    structure = structure.replace("；验证入口为 `backend/.venv/bin/python examples/equipment/verify.py`", "")
    structure = structure.replace("；验证入口为 `python examples/equipment/verify.py`", "")
    structure = structure.replace("和设备 1.3 迁移", "").replace("（MCP-03）", "").replace("（MCP-04）", "")
    write_text(docs / "structure.md", structure)

    access = read_text(docs / "access.md").replace("# MCP-05 委托", "# MCP 委托")
    access = re.sub(r"(?ms)^## 1\.4 跨版本验收记录\n.*?(?=^## |\Z)", "", access)
    write_text(docs / "access.md", access.rstrip() + "\n")
    audit = read_text(docs / "observability.md").replace("Agent 模板锁定 SDK 2.3.0", "Agent 客户端示例使用 SDK 2.3.0")
    write_text(docs / "observability.md", audit)

    results = read_text(docs / "results.md").replace("（MCP-04）", "").replace("默认模板的", "示例模块的")
    results = results.replace("复用 MCP-03 的 ", "使用 ").replace("（MCP-05 及以后的真实身份）", "")
    results = results.replace("模板生成", "服务生成").replace("被模板按", "由服务按").replace("本模板", "本服务")
    results = re.sub(r"(?ms)^## 设备示例 1\.3 历史迁移\n.*?(?=^## |\Z)", "", results)
    results = re.sub(r"(?m)^(?:backend/)?\.venv/bin/python (?:scripts/verify_derivation|examples/equipment/verify)\.py.*\n"
                     r"(?:  --external-client-python .*\n)?", "", results)
    write_text(docs / "results.md", results)


def _equipment_docs(example: Path) -> None:
    # The original verification script runs init in a copy that already contains application.json.
    equipment = read_text(example).replace("（MCP-05）", "").replace("默认模板不会注册", "服务默认不注册")
    equipment = re.sub(r"(?m)^在已经初始化的派生工程根目录.*$", "在仅含 demo 的 MCP 服务目录中执行以下命令。", equipment)
    equipment = equipment.replace("path/to/mcp-service-template/", "").replace("整个模板配置", "整个示例配置")
    equipment = equipment.replace("随后合并 `src/app/modules/application.py` 中的设备模块声明，删除",
                                  "上述命令会替换 `src/app/modules/application.py`。确认设备模块已注册后，移除")
    equipment = equipment.replace("此独立派生工程启用", "仅启用示例时使用").replace("的软件版本仍为 `1.0.0`", "的软件版本保持不变")
    equipment = re.sub(r"(?m)^在模板仓库（本目录所属工程）执行：\n(?:^(?!## ).*\n)*"
                       r"^在已启用示例的派生工程中可分别执行：",
                       "`examples/equipment/verify.py` 只适用于未初始化的模板。当前服务已有 `application.json`，"
                       "重复初始化会失败。启用示例后，直接在服务目录验证工具和快照。", equipment)
    equipment = equipment.replace("复制到派生工程", "复制到").replace("`.scratch/`、", "")
    write_text(example, equipment)


def _mcp_service_root(source: Path) -> Path:
    backend = source / "backend"
    if (backend / "scripts/template.py").is_file() or (backend / "template.json").is_file():
        return backend
    return source


def _metrics_namespace(name: str) -> str:
    return re.sub(r"^(?=\d)|[.-]", "_", name)


def _init_without_provenance(dst: Path, name: str, version: str) -> None:
    """Fallback for air-gapped mirrors / plain dirs where HTTPS repository+commit is unavailable."""
    template = read_json(dst / "template.json")
    write_json(dst / "application.json", {"name": name, "version": version, "template": template})
    updates = {
        "APP_SERVICE_NAME": name,
        "APP_SERVICE_VERSION": version,
        "OBSERVABILITY_METRICS_NAMESPACE": _metrics_namespace(name),
    }
    for env in ENVIRONMENTS:
        set_env(dst / (".env." + env), updates)


def export_mcp(root: Path, source: Path, manifest: dict) -> None:
    part = manifest["components"]["mcp"]
    project = manifest["project"]
    dst = root / part["dir"]
    spec = contract("mcp")
    exclude = tuple(spec.get("exclude", ()))
    service_root = _mcp_service_root(source)
    copy_tree(service_root, dst, spec.get("include"), exclude=exclude)
    if service_root != source:
        shared = [name for name in ("docs", "examples", "CONTEXT.md", "README.md")
                  if (source / name).exists() and not (dst / name).exists()]
        if shared:
            copy_tree(source, dst, shared, exclude=exclude)
    _service_overview(dst, dst == root, part["ports"]["http"])
    _technical_guides(dst / "docs", part["ports"]["http"])
    _equipment_docs(dst / "examples/equipment/README.md")

    def invoke(*args):
        result = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "scripts/template.py", *args],
                                cwd=dst, capture_output=True, encoding="utf-8", errors="replace")
        if result.returncode:
            raise ValueError(f"MCP {args[0]} 失败\n{result.stderr.strip()}")

    service_name = project["id"] + "-mcp"
    template_py = read_text(dst / "scripts/template.py")
    if "--template-repository" in template_py:
        repo_info = manifest["sources"]["repos"].get("mcp", {})
        repo_url = (repo_info.get("url") or "").strip().removesuffix(".git")
        repo_commit = repo_info.get("commit")
        if repo_url.startswith("https://") and repo_commit:
            invoke(
                "init", service_name, project["version"],
                "--template-repository", repo_url,
                "--template-commit", repo_commit,
            )
        else:
            _init_without_provenance(dst, service_name, project["version"])
    else:
        invoke("init", service_name, project["version"])

    demo_contract = dst / "tests/contracts/demo-tools.json"
    if demo_contract.is_file():
        version = read_json(demo_contract)["definition_version"]
        if not isinstance(version, str) or not version or not version.isprintable():
            raise ValueError("无效的 MCP 工具定义版本")
        part["definition_version"] = version
    else:
        version = project["version"]
        part.pop("definition_version", None)
    for env in ENVIRONMENTS:
        set_env(dst / (".env." + env), {"APP_SERVICE_VERSION": version, "SERVER_PORT": part["ports"]["http"]})
    invoke("check")
