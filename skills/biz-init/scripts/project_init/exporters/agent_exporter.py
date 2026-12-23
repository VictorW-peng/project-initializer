"""Copy only the two selected trees. No tag or upgrade baseline is implied."""
import os
from pathlib import Path

from ..common import contract, copy_tree, read_text, resource, set_env, write_json, write_text


def export_agent(root: Path, source: Path, manifest: dict) -> None:
    part = manifest["components"]["agent"]
    spec, project = contract("agent"), manifest["project"]
    dst = root / part["dir"]
    copy_tree(
        source / spec["source_subdir"], dst, spec.get("include"),
        agent=True, exclude=tuple(spec.get("exclude", ())),
    )
    renderer = ""
    if "frontend_dir" in part:
        copy_tree(source / spec["frontend"], root / part["frontend_dir"], agent=True)
        renderer_path = Path(os.path.relpath(
            root / part["frontend_dir"] / "renderers/index.ts",
            dst / "docs",
        )).as_posix()
        renderer = (f"| 定制工具结果展示 | 在[前端渲染器]({renderer_path})"
                    "注册展示函数，核对可见字段和默认展示。 |")
    guide = read_text(resource("templates/project/business-agent.md"))
    write_text(dst / "docs/business-agent.md", guide.format(renderer=renderer))
    rules = dst / "AGENTS.md"
    write_text(rules, read_text(rules).rstrip() + "\n\n业务扩展见[智能体开发指南](docs/business-agent.md)。\n")
    set_env(dst / ".env.example", {"SERVER_PORT": part["ports"]["http"]})
    write_json(dst / "application.json", {
        "name": project["id"] + "-agent", "version": project["version"],
        "backend_dir": part["dir"], "frontend_dir": part.get("frontend_dir"),
        "source": manifest["sources"]["repos"]["agent"], "mode": "copy",
    })
