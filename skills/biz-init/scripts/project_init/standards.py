"""Select shared standards and relocate links using the final document paths."""
import os
from pathlib import Path
import re

from .common import check_path, copy_tree, read_text, write_text

LINK = re.compile(r"\]\((?P<url>(?:\.\.?/)*standards/[^)\s#]*)(?P<anchor>#[^)]*)?\)")
PURPOSES = {
    "java": "Java 编码和 Spring Boot 开发，模块划分与权限规则见后端文档。",
    "python": "Python 编码、依赖、异步与测试，各服务独立维护运行环境。",
    "database": "数据库设计与 SQL 参考，按项目选用的数据库和交付方式执行。",
    "auth-contract.md": "前后端统一认证接口契约（登录、会话与授权）。",
    "frontend": "前端技术选型、交互与 AI 功能开发，路由和认证遵循宿主约定。",
    "ui": "视觉与样式参考，按项目约定选择适用版本。",
    "templates/frontend": "设计页面时使用的 UI 简报模板。",
    "templates/service-feature-design.md": "设计服务功能时记录接口、依赖与验收方式的模板。",
}


def index(groups):
    return "# 公共工程规范\n\n" + "".join(f"- [{g}]({g}) · {PURPOSES[g]}\n" for g in groups)


def relative(path: Path, doc: Path):
    return Path(os.path.relpath(path, doc.parent)).as_posix()


def auth_references(directory: Path):
    """Follow only the public, same-directory links owned by the auth contract."""
    for name, target in (("auth-contract.md", "agent-access-v1.md"),
                         ("agent-access-v1.md", "agent-access-v1.json")):
        path = directory / name
        check_path(path)
        if not path.is_file() or not re.search(rf"\]\((?:\./)?{re.escape(target)}(?:#[^)]*)?\)", read_text(path)):
            break
        yield target


def merge(root, source, manifest, old_groups=()):
    groups = manifest["standards"]
    if not groups or set(groups) == set(old_groups):
        return
    dst = root / "standards"
    selected = set(groups) - set(old_groups)
    if "auth-contract.md" in selected:
        selected.update(auth_references(source / "standards"))
    copy_tree(source / "standards", dst, sorted(selected))
    write_text(dst / "README.md", index(groups))
    # Some standards link back to both source templates. Keep links to the selected host only.
    front = manifest["components"].get("frontend", {}).get("template")
    for doc in dst.rglob("*.md"):
        text = read_text(doc)

        def host_link(m):
            if m[2] != front:
                return m[1] + "（上游参考）"
            rel_target = m[3]
            for role in ("frontend", "backend"):
                if rel_target.startswith(role + "/") and role in manifest["components"]:
                    rel_target = manifest["components"][role]["dir"] + rel_target[len(role):]
                    break
            return f"[{m[1]}]({relative(root / rel_target, doc)})"

        result = re.sub(r"\[([^\]]+)\]\(\.\./\.\./(java-react|python-react)-template/([^)]+)\)",
                        host_link, text)
        if result != text:
            write_text(doc, result)


def relocate(root, dirs):
    for directory in dirs:
        for doc in directory.rglob("*.md"):
            text = read_text(doc)

            def replace(m):
                url = m["url"]
                resolved = (doc.parent / url).resolve()
                if resolved.is_relative_to(root) and resolved.exists():
                    return m[0]
                shared = root / url[url.index("standards/"):]
                return "](" + relative(shared, doc) + (m["anchor"] or "") + ")"

            updated = LINK.sub(replace, text)
            if "跨项目通用要求见 `standards/README.md`" in updated:
                link = relative(root / "standards/README.md", doc)
                updated = re.sub(r"跨项目通用要求见 `standards/README.md`（[^）]*）",
                                 f"跨项目通用要求见[公共工程规范]({link})", updated)
            if doc.name == "AGENTS.md" and doc.parent != root:
                updated = updated.rstrip() + f"\n\n协作流程见[项目根规则]({relative(root / 'AGENTS.md', doc)})。\n"
            if text != updated:
                write_text(doc, updated)
