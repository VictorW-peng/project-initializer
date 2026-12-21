# {name}

项目标识 `{id}`，当前版本 `{version}`。组件和来源记录见 [项目清单](project-manifest.json)。

| 组件 | 目录 | 本机 HTTP 端口 |
| --- | --- | --- |
{components}

## 本地开发

1. 先看[集成待办](docs/STATUS.md)和[开发文档](docs/README.md)，按组件说明准备工具链、配置和外部依赖。项目生成时尚未安装依赖或启动服务。
2. 在各组件目录使用 `.\windows\install.ps1` 或 `bash install.sh` 安装依赖。若集成待办要求先更新依赖锁，请先完成该项。
3. 回到项目根目录，按下表启动或停止服务。

| 操作 | Windows PowerShell | Linux / WSL |
| --- | --- | --- |
| 启动 | `.\scripts\dev.ps1 start local` | `bash scripts/dev.sh start local` |
| 停止 | `.\scripts\dev.ps1 stop` | `bash scripts/dev.sh stop` |

启动时可将 `local` 替换为 `test`。停止时脚本会按启动顺序的逆序调用各组件的原生入口。
{entry}
## 修改与验证

修改前阅读[协作约定](AGENTS.md)。按改动选择组件测试，验证命令和运行条件见[开发文档](docs/README.md)中的组件指南。

如需使用 Matt Pocock 工程技能，在已安装这些技能的 Codex 中打开本项目根目录，首次使用前运行一次 `$setup-matt-pocock-skills`。按提示确认配置草稿，全仓共用一套配置。此步骤可选，不影响项目运行。

## 部署

开发环境和生产环境分别使用 [compose.dev.yaml](deploy/compose.dev.yaml) 和 [compose.yaml](deploy/compose.yaml)，两份配置独立使用。请按待办事项准备镜像与运行配置，端口默认只绑定宿主机回环地址。
