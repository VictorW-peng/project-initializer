# {name}

项目标识 `{id}`，当前版本 `{version}`。组件和来源记录见 [项目清单](project-manifest.json)。

| 组件 | 目录 | 本机 HTTP 端口 |
| --- | --- | --- |
{components}

## 本地开发

安装 Git、Python 3.13.x 和[组件工具链](docs/README.md)。首次克隆和日常开发使用同一入口。先核对[首次启动清单](docs/STATUS.md)，在当前终端按提示补齐外部信息。Windows 和 Linux 各自按锁安装依赖。

| 操作 | Windows PowerShell | Linux / WSL |
| --- | --- | --- |
| 启动 | `.\scripts\dev.ps1 start` | `bash scripts/dev.sh start` |
| 查看状态 | `.\scripts\dev.ps1 status` | `bash scripts/dev.sh status` |
| 停止 | `.\scripts\dev.ps1 stop` | `bash scripts/dev.sh stop` |
| 重启 | `.\scripts\dev.ps1 restart` | `bash scripts/dev.sh restart` |
| 查看日志 | `.\scripts\dev.ps1 logs` | `bash scripts/dev.sh logs` |
| 离线检查 | `.\scripts\dev.ps1 check` | `bash scripts/dev.sh check` |
| 同步本机配置及依赖 | `.\scripts\dev.ps1 update` | `bash scripts/dev.sh update` |
| 帮助 | `.\scripts\dev.ps1 help` | `bash scripts/dev.sh help` |

默认 local。测试时显式传 `start test`，预先提供测试配置。按需追加 `-services {subset}` 或 `--services {subset}`。启动会检查必要依赖。短动作可加 `-json` 或 `--json`，交互启动请省略。日志按 Ctrl+C 退出，不会停止服务。IDE 实例需要项目、环境和模板身份均匹配才可复用，请在原 IDE 中停止。

每个组件以 `startup.json` 和 `.env.example` 说明配置。只在本机填写私有文件，不要贴到对话中。更新会保留手工值，冲突时先在本机核实再重试。登录、权限、模型配置和实际对话应分别验证。代码同步后可直接启动，或用 `update` 单独补齐配置及锁定依赖。已经运行的服务若需刷新，请按提示重启。
{entry}
## 修改与验证

修改前阅读[协作约定](AGENTS.md)。按改动选择组件测试，验证命令和运行条件见[开发文档](docs/README.md)中的组件指南。

如需使用 Matt Pocock 工程技能，在已安装这些技能的 Codex 中打开本项目根目录，首次使用前运行一次 `$setup-matt-pocock-skills`。按提示确认配置草稿，全仓共用一套配置。此步骤可选，不影响项目运行。

## 部署

本机开发使用上面的原生脚本。请阅读[部署指南](deploy/README.md)，核对[集成待办](docs/STATUS.md)中的镜像限制和运行配置。[开发编排](deploy/compose.dev.yaml)与[生产编排](deploy/compose.yaml)分别提供，端口默认只绑定宿主机回环地址。
