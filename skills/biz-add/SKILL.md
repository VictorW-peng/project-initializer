---
name: biz-add
description: 向已初始化的业务单仓（monorepo）增量追加扩展能力（Agent 智能体、独立 Python 算法服务、MCP 工具服务）。当用户在已有业务项目中想新增 Agent、算法服务或 MCP 服务时使用本 Skill。
---

# 追加业务扩展能力（biz-add）

调用同级 `biz-init` 提供的确定性脚本向现有 `monorepo` 业务仓追加能力（请确保 `biz-add` 与 `biz-init` 安装在同一 skills 目录下）：

```sh
python -B "<skill_dir>/../biz-init/scripts/cli.py" add <agent|algorithm|mcp> --target "<业务仓>" ...
```

## 执行流程

1. **检查现状**：读取目标仓 `project-manifest.json`，确认不是 `flat` 布局且目标能力尚未安装；检查 `git status`，若有未提交改动提醒用户（追加操作默认不自动提交）。
2. **介绍可选能力并用带序号表格确认**（若用户尚未明确指定）：
   - `agent`：AI 智能体服务（搭配 React 前端时自动接入 `/chat/*` 聊天页与代理，默认端口 `15002`）
   - `algorithm`：独立 Python 算法服务（封装算法为独立 HTTP 接口，默认端口 `18080`）
   - `mcp`：MCP 工具服务（把业务查询/操作封装为智能体可调用的工具，默认端口 `18082`）

   | 序号 | 确认项 | 推荐默认 | 说明 |
   | --- | --- | --- | --- |
   | 1 | 要追加的能力 | — | `agent` / `algorithm` / `mcp`（每次追加一项） |
   | 2 | 服务端口（可选） | 默认端口 | 需避开已有端口时指定，如 `agent=15003` |
   | 3 | 模板来源（可选） | 沿用项目清单 | 需覆盖时说明 `--source-mode` 或 `--sources` |

3. **先预览与核对来源，再执行**：
   - 预览前先用 `... sources` 查看实际将拉取的仓库地址或本地路径；若用户在对话中修改了来源方式/地址，由 Agent 写入临时 `--sources` 文件（或经同意更新 `~/.project-initializer/sources.json`），无需用户手动改配置。
   - 运行 `... add <cap> --target "<业务仓>" [--port <cap>=<port>] --dry-run`，展示新增目录、端口、是否涉及前端接线以及实际拉取方式与 Git 地址/本地路径，获得确认后去掉 `--dry-run` 执行。
   - **冲突与同源保护**：
     - 若提示同源 `commit` 与原项目不一致，请用户提供原版本来源或先用 `biz-upgrade` 对齐模板基线，**禁止强行混装**。
     - 若提示受管脚本、部署配置或前端接线挂点存在业务修改冲突，立即停止并列出冲突路径，保留原文件。
4. **收尾汇报**：
   - 列出变更文件数以及被保护未覆盖的团队文档（如 `AGENTS.md`、`README.md`、`docs/README.md`、`docs/STATUS.md`、`standards/README.md`），提示按需手动补充。
   - 追加 `agent` 到 React 宿主时，提示运行前端安装脚本同步 `frontend/package-lock.json`。
   - 调用 `... doctor "<业务仓>" --json` 二次核验，提醒用户审阅 diff 后提交。

## 红线

- 不修改上游模板仓库；不自动安装应用依赖、启动服务或访问数据库；不泄露本机路径或私有凭据。
