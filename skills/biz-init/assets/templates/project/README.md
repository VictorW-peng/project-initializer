# {name}

项目标识 `{id}`，当前版本 `{version}`。组件和来源记录见 [项目清单](project-manifest.json)。

| 组件 | 目录 | 本机 HTTP 端口 |
| --- | --- | --- |
{components}

## 本地开发

打开项目根目录，按下表检查本机环境。按[集成待办](docs/STATUS.md)和[组件指南](docs/README.md)准备工具链、配置和外部依赖。首次运行或依赖变化时执行安装，Windows 和 Linux 各自安装。

| 操作 | Windows PowerShell | Linux / WSL |
| --- | --- | --- |
| 检查本机环境 | `.\scripts\check.ps1` | `bash scripts/check.sh` |
| 安装依赖 | `.\scripts\install.ps1` | `bash scripts/install.sh` |
| 启动 | `.\scripts\dev.ps1 start local` | `bash scripts/dev.sh start local` |
| 查看状态 | `.\scripts\dev.ps1 status` | `bash scripts/dev.sh status` |
| 停止 | `.\scripts\dev.ps1 stop` | `bash scripts/dev.sh stop` |

默认操作全部组件。仅操作指定组件时，在任一命令末尾追加 `-Services {subset}`（PowerShell）或 `--services {subset}`（Bash）。角色名见上表。启动时可将 `local` 替换为 `test`，停止时按启动顺序的逆序调用各组件的原生入口。

检查中 `WARN` 表示待准备，`NOT CHECKED` 表示仍需按组件指南核对。启动中断后查看已完成项，按需停止或重试。状态查询中 `Accessible` 表示本机入口可访问，`Not ready` 表示尚未就绪，`Stopped` 表示组件确认已停止，`Unknown` 表示无法确认。HTTP 响应不能证明进程归属或业务可用。
{entry}
## 修改与验证

修改前阅读[协作约定](AGENTS.md)。按改动选择组件测试，验证命令和运行条件见[开发文档](docs/README.md)中的组件指南。

如需使用 Matt Pocock 工程技能，在已安装这些技能的 Codex 中打开本项目根目录，首次使用前运行一次 `$setup-matt-pocock-skills`。按提示确认配置草稿，全仓共用一套配置。此步骤可选，不影响项目运行。

## 部署

开发环境和生产环境分别使用 [compose.dev.yaml](deploy/compose.dev.yaml) 和 [compose.yaml](deploy/compose.yaml)，两份配置独立使用。请按待办事项准备镜像与运行配置，端口默认只绑定宿主机回环地址。
