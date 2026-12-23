"""Keep application development contracts without inheriting template decisions."""
import os
from pathlib import Path

from ..common import read_text, write_text


def _section(text: str, start: str, end: str | None = None) -> str:
    """Select a known range. Missing boundaries must not leak adjacent template instructions."""
    first = text.find(start)
    last = text.find(end, first) if end else len(text)
    if first < 0 or last < 0:
        raise ValueError(f"模板文档缺少标记 {start if first < 0 else end!r}")
    return text[first:last]


def _java_docs(root: Path, name: str, backend_dir: str, frontend_dir: str) -> None:
    guide = root / "docs/development.md"
    text = read_text(guide)
    # The derivation guide and its release history belong to the upstream repository.
    intro = _section(text, "## 读取顺序", "## 使用前的能力选择")
    intro = intro.replace("../../standards/", "../standards/").replace("](../backend/", f"](../{backend_dir}/")
    facts = (_section(text, "## 项目事实")
             .replace("](../backend/", f"](../{backend_dir}/")
             .replace("frontend/src/modules/", f"{frontend_dir}/src/modules/")
             .replace("backend/docs/database/", f"{backend_dir}/docs/database/"))
    write_text(guide, "# 业务开发指南\n\n" + intro +
               "调整平台能力前查阅[能力选配](feature-selection.md)，复用已确认的决定，"
               "只补问新增或冲突项。配置默认值不能代替业务决定。\n\n" + facts)

    selection = root / "docs/feature-selection.md"
    text = read_text(selection)
    options = _section(text, "## 项目使用方式", "确认项目使用方式后").rstrip()
    # The independent MCP project is not part of the Java application's feature set.
    options = "\n".join(line for line in options.splitlines() if not line.startswith("| 独立 Excel/PDF MCP |"))
    options = options.replace("；与 MCP Excel 工具分别选择", "").replace("## 需要提示用户的选项", "## 平台能力")
    write_text(selection, "# 项目能力选配\n\n"
               "变更能力时记录决定、日期、实现位置和实际验证结果。未决定的选项保持待定。\n\n"
               + options + "\n\n## 保留的约束\n\n"
               "- 保留认证、会话、权限、参数校验、统一错误、审计、请求追踪、健康检查和事务。\n"
               "- 分别记录配置关闭、构建排除和源码裁剪。隐藏菜单不能代替接口鉴权。\n"
               f"- 数据库变更交 DBA。切换缓存前验证并发、多实例和容量，详见[缓存说明](../{backend_dir}/docs/operations/cache.md)。\n")

    for file in (f"{backend_dir}/AGENTS.md", f"{backend_dir}/docs/development.md",
                 f"{backend_dir}/platform-business/AGENTS.md", f"{backend_dir}/platform-business/README.md",
                 f"{frontend_dir}/AGENTS.md", f"{frontend_dir}/docs/templates/business-module-blueprint.md"):
        path = root / file
        write_text(path, read_text(path)
                   .replace("java-react-template/backend/", f"{backend_dir}/")
                   .replace("java-react-template/frontend/", f"{frontend_dir}/")
                   .replace("java-react-template/", "")
                   .replace("派生项目必须使用唯一 ID", "应用 ID 必须唯一"))
    index = root / backend_dir / "docs/README.md"
    docs_status = Path(os.path.relpath(root / "docs/STATUS.md", index.parent)).as_posix()
    write_text(index, read_text(index).replace("java-react-template-backend.jar", f"{name}.jar")
               .replace("](../../docs/STATUS.md)", f"]({docs_status})")
               .replace("仓库外层 standards", "项目根目录 standards"))
    cache = root / backend_dir / "docs/operations/cache.md"
    write_text(cache, read_text(cache).replace("app-service-platform-java:<APP_ENV>:", f"{name}:<APP_ENV>:"))


def _python_docs(root: Path, name: str, backend_dir: str, frontend_dir: str) -> None:
    guide = root / "docs/development.md"
    text = read_text(guide)
    # Keep the project tools and acceptance criteria, omit reusable prompt examples.
    tools = (_section(text, "## 1. 开始工作的读取顺序", "## 3. 通用主提示词")
             .replace("不得连接 134、", "不得连接远程服务器、")
             .replace("frontend/src/modules/", f"{frontend_dir}/src/modules/")
             .replace("frontend/src/generated/api/", f"{frontend_dir}/src/generated/api/")
             .replace("backend/docs/database/", f"{backend_dir}/docs/database/")
             .replace("\ncd frontend\n", f"\ncd {frontend_dir}\n"))
    checks = (_section(text, "## 5. 需求最小信息")
              .replace("## 5.", "## 3.").replace("## 6.", "## 4.")
              .replace("frontend/src/modules/", f"{frontend_dir}/src/modules/")
              .replace("frontend/src/generated/api/", f"{frontend_dir}/src/generated/api/")
              .replace("backend/docs/database/", f"{backend_dir}/docs/database/"))
    write_text(guide, "# 业务开发指南\n\n"
               "先确认接口、权限、数据和验收条件，为行为变化补测试。后端沿用 "
               "`API → AppState → Repository/Service → Database` 分层，"
               f"`{backend_dir}/src/app/bootstrap/` 是唯一装配入口。兼顾 PostgreSQL 与 Oracle，"
               f"遵循[双数据库兼容标准](../{backend_dir}/docs/standards/database-compatibility-standard.md)。\n\n"
               f"以 FastAPI OpenAPI 为准，同步生成类型后再开发 `{frontend_dir}/src/modules/<feature>/`。"
               "前端通过 runtime hook 使用 `apiClient`，联动检查 `PUBLIC_PATH`、"
               "`api.baseUrl`、`APP__API_PREFIX` 和代理路径。\n\n"
               + tools + checks)
    backend = root / backend_dir / "docs/guide.md"
    write_text(backend, read_text(backend).replace("# Python React Template 后端", f"# {name} 后端")
               .replace("企业应用脚手架源码", "企业应用源码")
               .replace("两栈整合后的交付（2026-10-18）", "独立构建与交付")
               .replace("保留原 publish.sh", "使用 publish.sh").replace("仍沿用原版 Linux", "面向 Linux"))
    for agents_dir in (backend_dir, frontend_dir):
        agents_file = root / agents_dir / "AGENTS.md"
        root_agents = Path(os.path.relpath(root / "AGENTS.md", agents_file.parent)).as_posix()
        write_text(agents_file, read_text(agents_file).replace("](../AGENTS.md)", f"]({root_agents})"))


def web_docs(root: Path, template: str, project_id: str, backend_dir: str = "backend", frontend_dir: str = "frontend") -> None:
    java = template == "java-react"
    front = root / frontend_dir
    guide = front / "docs/guide.md"
    text = read_text(guide)
    if java:
        _java_docs(root, f"{project_id}-backend", backend_dir, frontend_dir)
        text = text.replace("旧模板的 `/embed` 与 `/app/integrations` 不再注册", "`/embed` 与 `/app/integrations` 不注册")
        text = text.replace("原 publish.sh 已移除。", "").replace("或此次升级存储规则", "")
        text = text.replace("APP_ENV（local/production）", "APP_ENV（local/test/production）")
    else:
        _python_docs(root, f"{project_id}-backend", backend_dir, frontend_dir)
        text = text.replace("应用子路径与独立交付（2026-10-18）", "应用子路径与独立交付")
        text = text.replace("；Java 前端另用 8001。两个真实部署目录需分别设置应用根与后端端口。代码整合不改变原版界面与权限模型。", "。")
        text = text.replace("保留原 publish.sh", "使用 publish.sh").replace("企业应用脚手架源码", "企业应用源码")
        text = text.replace("`local`、`production` 两套构建配置源", "`local`、`test`、`production` 三套构建配置源")
    title = "Java React Template" if java else "Python React Template"
    write_text(guide, text.replace(f"# {title} 前端", f"# {project_id}-frontend 前端")
               .replace("测试文件保留在源码模板中", "测试文件保留在源码中"))
    windows = front / "windows/README.md"
    config = "前端使用构建时配置。" if java else "前端使用 runtime-config.json。"
    write_text(windows, read_text(windows).replace("Python 前端保留 runtime-config.json，Java 前端保持构建时配置。", config))


def service_docs(root: Path, dest: Path, spec: dict, name: str) -> None:
    status = Path(os.path.relpath(root / "docs/STATUS.md", dest)).as_posix()
    docs_status = Path(os.path.relpath(root / "docs/STATUS.md", dest / "docs")).as_posix()
    readme = dest / "README.md"
    text = read_text(readme)
    text = text.replace("- [初始化新项目](docs/initialization.md)\n", "")
    text = text.replace("HTTP 服务模板", "HTTP 服务").replace("项目模板", "项目")
    text = text.replace(spec["source_subdir"], name).replace("(docs/STATUS.md)", f"({status})")
    write_text(readme, f"# {name}\n" + text.split("\n", 1)[1])

    for file in ("AGENTS.md", "docs/README.md"):
        path = dest / file
        text = read_text(path).replace("；本项目自己的初始化、框架/业务规范和契约测试仍由本项目维护", "")
        if file == "AGENTS.md":
            scope = ""
            if spec["id"] == "java-service":
                scope = "本工程是独立 Spring Boot 服务，不继承完整 Java Web 的若依模块规则。\n\n"
            text = text.replace(_section(text, "维护仓库内", "\n\n") + "\n\n", scope)
            text = text.replace("- 初始化项目先读 [初始化指南](docs/initialization.md)，确认", "- 变更服务能力前确认")
            text = text.replace("使用根 install.sh", "使用本服务目录的 install.sh")
            text = text.replace("(docs/STATUS.md)", f"({status})")
        else:
            text = text.replace(_section(text, "| [初始化指南]", "| [能力选择]"), "")
            text = text.replace("(STATUS.md)", f"({docs_status})")
        write_text(path, text)

    selection = dest / "docs/feature-selection.md"
    rows = _section(read_text(selection), "| 运行方式 |", "初始化时集中确认")
    write_text(selection, f"# {name} 能力选择\n\n"
               "确认服务用途及本次变更涉及的能力，复用已有决定。代码默认值不能代替业务决定。\n\n"
               "| 项目 | 当前实现 | 业务决定 |\n| --- | --- | --- |\n"
               + rows + "逐项记录决定及日期、实现位置、自动化验证和真实环境验收。"
               "未决定事项保持待定，增加依赖前先完成相应设计。\n")
    guide = dest / "docs/development.md"
    write_text(guide, read_text(guide).replace("更新 STATUS 记录", f"更新[项目状态]({docs_status})，记录")
               .replace("模板没有用户表", "当前没有用户表")
               .replace("模板不配置数据库", "当前未配置数据库"))
