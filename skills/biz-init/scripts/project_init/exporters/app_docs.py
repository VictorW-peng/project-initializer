"""Keep application development contracts without inheriting template-only navigation."""
import os
from pathlib import Path
import re

from ..common import read_text, write_text


def _strip_lines(text: str, pattern: str) -> str:
    return re.sub(pattern, "", text, flags=re.M)


def _replace_title(text: str, title: str) -> str:
    if text.startswith("# "):
        _, sep, rest = text.partition("\n")
        return f"# {title}{sep}{rest}"
    return text


def frontend_docs(root: Path, dest: Path, name: str, display_name: str) -> None:
    readme = dest / "README.md"
    if readme.is_file():
        text = _replace_title(read_text(readme), f"{display_name}（{name}）")
        write_text(readme, text)
    guide = dest / "docs/guide.md"
    if guide.is_file():
        text = _replace_title(read_text(guide), f"{name} 前端使用指南")
        write_text(guide, text)


def java_backend_docs(root: Path, dest: Path, name: str) -> None:
    docs_status = Path(os.path.relpath(root / "docs/STATUS.md", dest / "docs")).as_posix()
    readme = dest / "README.md"
    if readme.is_file():
        text = _replace_title(read_text(readme), name)
        text = text.replace("与[使用与派生指南](docs/project-guide.md)", "")
        text = text.replace("java-backend-template:local", f"{name}:local")
        write_text(readme, text)

    agents = dest / "AGENTS.md"
    if agents.is_file():
        text = read_text(agents)
        text = text.replace("派生项目先阅读[使用与派生指南](docs/project-guide.md)，并按", "按")
        write_text(agents, text)

    index = dest / "docs/README.md"
    if index.is_file():
        text = read_text(index)
        text = _strip_lines(text, r"^\|[^\n]*project-guide\.md[^\n]*\n?")
        text = text.replace("java-backend-template.jar", f"{name}.jar")
        text = text.replace("仓库外层 standards", "项目根目录 standards")
        write_text(index, text)

    selection = dest / "docs/feature-selection.md"
    if selection.is_file():
        text = read_text(selection)
        text = text.replace("按[使用与派生指南](project-guide.md)记录", "按项目文档记录")
        write_text(selection, text)

    cache = dest / "docs/operations/cache.md"
    if cache.is_file():
        write_text(cache, read_text(cache).replace("java-backend-template:<APP_ENV>:", f"{name}:<APP_ENV>:"))

    rel_dir = "" if dest == root else dest.relative_to(root).as_posix() + "/"
    for rel in ("app-business/AGENTS.md", "app-business/README.md"):
        path = dest / rel
        if path.is_file():
            write_text(path, read_text(path).replace("java-backend-template/", rel_dir))
    _ = docs_status


def python_backend_docs(root: Path, dest: Path, name: str) -> None:
    readme = dest / "README.md"
    if readme.is_file():
        text = _replace_title(read_text(readme), name)
        text = re.sub(r"仅维护或派生模板时阅读[^\n]*template-initialization\.md[^\n]*。", "", text)
        text = text.replace("python-backend:local", f"{name}:local")
        write_text(readme, text)

    agents = dest / "AGENTS.md"
    if agents.is_file():
        text = read_text(agents)
        text = re.sub(r"维护或派生模板先读[^\n]*template-initialization\.md[^\n]*；", "", text)
        text = _strip_lines(text, r"^\| `tests-template/`[^\n]*\n?")
        text = text.replace("python-backend-template", name)
        write_text(agents, text)

    index = dest / "docs/README.md"
    if index.is_file():
        text = read_text(index)
        text = text.replace("、[模板初始化](docs/template-initialization.md)", "")
        write_text(index, text)

    nested_index = dest / "docs/docs/README.md"
    if nested_index.is_file():
        text = read_text(nested_index)
        text = _strip_lines(text, r"^\|[^\n]*template-initialization\.md[^\n]*\n?")
        write_text(nested_index, text)

    guide = dest / "docs/guide.md"
    if guide.is_file():
        text = _replace_title(read_text(guide), f"{name} 使用指南")
        write_text(guide, text)


def service_docs(root: Path, dest: Path, spec: dict, name: str) -> None:
    status = Path(os.path.relpath(root / "docs/STATUS.md", dest)).as_posix()
    docs_status = Path(os.path.relpath(root / "docs/STATUS.md", dest / "docs")).as_posix()
    readme = dest / "README.md"
    if readme.is_file():
        text = read_text(readme)
        text = _strip_lines(text, r"^- \[[^\]]*\]\(docs/initialization\.md\)\r?\n?")
        text = text.replace("HTTP 服务模板", "HTTP 服务").replace("项目模板", "项目")
        text = text.replace(spec["source_subdir"], name).replace("(docs/STATUS.md)", f"({status})")
        write_text(readme, _replace_title(text, name))

    agents = dest / "AGENTS.md"
    if agents.is_file():
        text = read_text(agents)
        text = text.replace("；本项目自己的初始化、框架/业务规范和契约测试仍由本项目维护", "")
        text = re.sub(r"^- 初始化项目先读 \[初始化指南\]\(docs/initialization\.md\)，确认", "- 变更服务能力前确认", text, flags=re.M)
        text = text.replace("(docs/STATUS.md)", f"({status})")
        write_text(agents, text)

    index = dest / "docs/README.md"
    if index.is_file():
        text = read_text(index)
        text = text.replace("；本项目自己的初始化、框架/业务规范和契约测试仍由本项目维护", "")
        text = _strip_lines(text, r"^\| \[初始化指南\]\(initialization\.md\)[^\n]*\n?")
        text = text.replace("(STATUS.md)", f"({docs_status})")
        write_text(index, text)

    selection = dest / "docs/feature-selection.md"
    if selection.is_file():
        text = read_text(selection)
        text = text.replace(spec["source_subdir"], name)
        write_text(selection, _replace_title(text, f"{name} 能力选择"))

    guide = dest / "docs/development.md"
    if guide.is_file():
        text = read_text(guide)
        text = text.replace("更新 STATUS 记录", f"更新[项目状态]({docs_status})，记录")
        text = text.replace("模板没有用户表", "当前没有用户表")
        text = text.replace("模板不配置数据库", "当前未配置数据库")
        write_text(guide, text)
