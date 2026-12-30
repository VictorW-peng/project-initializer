"""Copy only the two selected trees. No tag or upgrade baseline is implied."""
import os
from pathlib import Path

from ..plan import is_light
from ..common import contract, copy_tree, read_text, resource, write_json, write_text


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
    if is_light(manifest):
        startup = ("本服务负责登录、成员管理和助手。按[首次部署](../app/business/light/README.md)完成数据库与首管准备，"
                   "注入 AGENT_ID 并从项目根脚本启动，保留 /api/agent/ 路径，检查 GET /api/agent/health。"
                   "应用接口由 scripts/export_application.py 单独导出。")
    elif manifest["wiring"].get("agent_bridge"):
        startup = ("按根目录 `docs/STATUS.md` 通过部署环境提供 `AGENT_ID` 和 `AGENT_BRIDGE_TOKEN`，"
                   "由根 `scripts/dev` 入口启动。示例文件保留开发默认值，单独启动服务不会注入正式绑定。"
                   "应用和助手必须处于同一环境，通过正式访问策略核验每次登录。")
    else:
        if "startup" in manifest:
            if manifest["startup"].get("storage", {}).get("agent") == "sqlite":
                startup = ("从项目根目录运行 `dev start` 安装依赖并启动本地环境（当前显式选择 `local` 单进程 SQLite，"
                           "`test` 与 `production` 仍使用 PostgreSQL）。访问服务的 `GET /api/app` 核对名称、欢迎语与可用工具。"
                           "开发认证只用于本地，测试和生产须在业务入口接入 `AccessPolicy`。")
            else:
                startup = ("从项目根目录运行 `dev start` 准备配置、安装依赖并启动本地环境（当前配置使用 PostgreSQL）。"
                           "访问服务的 `GET /api/app` 核对名称、欢迎语与可用工具。"
                           "开发认证只用于本地，测试和生产须在业务入口接入 `AccessPolicy`。")
        else:
            startup = ("使用服务脚本安装依赖并启动本地环境。访问服务的 `GET /api/app` 核对名称、欢迎语与可用工具。"
                       "开发认证只用于本地，测试和生产须在业务入口接入 `AccessPolicy`。")
    if "startup" in manifest:
        startup = startup.replace("注入 AGENT_ID 并从项目根脚本启动", "由根脚本派生 AGENT_ID，运行 dev start")
        startup = startup.replace("通过部署环境提供 `AGENT_ID` 和 `AGENT_BRIDGE_TOKEN`",
                                  "运行 dev start 一次配置两端 `AGENT_BRIDGE_TOKEN`，根脚本派生 `AGENT_ID`")
    write_text(dst / "docs/business-agent.md", guide.format(renderer=renderer, startup=startup))
    rules = dst / "AGENTS.md"
    write_text(rules, read_text(rules).rstrip() + "\n\n业务扩展见[智能体开发指南](docs/business-agent.md)。\n")
    write_json(dst / "application.json", {
        "name": project["id"] + "-agent", "version": project["version"],
        "backend_dir": part["dir"], "frontend_dir": part.get("frontend_dir"),
        "source": manifest["sources"]["repos"]["agent"], "mode": "copy",
    })
