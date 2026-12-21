# 业务项目初始化工具

Windows 用户双击 **[start.bat](start.bat)**，按中文提示选择项目类型和扩展能力。电脑需要 Python 3.11 或更高版本和 Git。

1. 填写项目名称、存放目录和英文标识。例如 `D:\Projects` 和 `quality-system` 会生成 `D:\Projects\quality-system`。
2. 按编号选择项目类型和扩展能力，多选可输入 `1,2`。普通应用暂时不需要扩展时选 `0`。
3. 核对清单，按 `1` 创建、`2` 返回修改或 `0` 取消。创建成功后从新项目的 `README.md` 开始，按 `docs/STATUS.md` 完成配置。组件开发指南见 `docs/README.md`。

给同事使用时，将 `start.bat`、`sources.json` 和完整的 `src/` 放在同一目录。详细示例见[使用说明](docs/quickstart.txt)。

## 运行新项目

v0.2.0 生成的项目可以脱离初始化工具运行。在**生成的业务项目根目录**按顺序执行下表中的命令。先按检查结果和项目内的 `docs/STATUS.md` 准备工具、私有配置和外部依赖，首次使用或依赖变更后再安装。

| 操作 | Windows PowerShell | Linux / WSL |
| --- | --- | --- |
| 检查本机环境 | `.\scripts\check.ps1` | `bash scripts/check.sh` |
| 安装项目依赖 | `.\scripts\install.ps1` | `bash scripts/install.sh` |
| 本地启动 | `.\scripts\dev.ps1 start local` | `bash scripts/dev.sh start local` |
| 查看状态 | `.\scripts\dev.ps1 status` | `bash scripts/dev.sh status` |
| 停止 | `.\scripts\dev.ps1 stop` | `bash scripts/dev.sh stop` |

例如，暂时只开发 Web 前后端时，在每条命令末尾加 `-Services backend,frontend` 或 `--services backend,frontend`。未选择的 Agent 不需要先配置模型。项目实际入口地址见生成的 `README.md`。旧项目仍按原有脚本操作，详见[版本兼容说明](docs/cli.md#业务仓本地运行与版本兼容)。

## 首次使用工程技能（可选）

新项目自带基础 `AGENTS.md` 和各组件的技术约定。初始化器不预设工单系统、标签或领域文档布局，也不会自动运行技能。

如需使用 SDD 工程技能，在已安装技能的 Codex 中打开**新业务项目根目录**，首次使用前运行一次 `$setup-matt-pocock-skills`。根据实际业务仓选择工单管理方式，确认配置草稿后再写入。所有组件共用这份配置，无需逐个初始化。未使用技能的团队可直接开发。

## 切换模板来源

编辑根目录的 [sources.json](sources.json)，保存后重新双击 `start.bat`。确认页会显示当前模板来源。

| `source_mode` | 取源方式 |
| --- | --- |
| `"git"`（默认） | 按各仓库的 `url` 和 `ref` 拉取模板，需要仓库读取权限。 |
| `"local"` | 直接读取各仓库的 `local_path`，不联网拉取。若目录是 Git 仓库，只使用本地已提交的 HEAD。 |

`app` 提供应用、算法和公共规范，`agent` 提供智能体，`mcp` 提供工具服务。路径可以写成 `D:/Templates/app-service-platform`，也可以使用相对于 `sources.json` 的路径，例如 `../app-service-platform`。

省略配置文件或 `source_mode` 时，双击向导使用 Git。命令行新建项目仍默认使用本地模式。

## 项目目录

| 位置 | 用途 |
| --- | --- |
| [project-init.py](project-init.py) | 命令行入口，支持 `new`、`doctor`、`add`，默认读取本机模板。详见[命令行说明](docs/cli.md) |
| [src/project_init/](src/project_init/) | 中文向导、命令行及项目生成逻辑 |
| [src/project_init/data/](src/project_init/data/) | 内置默认值、六份模板清单和渲染模板，日常修改请使用根目录的 [sources.json](sources.json) |
| [docs/](docs/) | 使用说明、命令行参数和[设计文档](docs/design.md) |
| [tests/](tests/) | 自动化测试 |
| [scripts/](scripts/) | 可选的维护脚本，运行工具和测试时无需执行 |
| [.scratch/mvp/](.scratch/mvp/) | 首版验收和评审记录 |

## 验证

在工具仓根目录运行标准库测试。集成测试需要三套实际上游目录，缺少时会跳过对应测试。浅克隆用例使用本地 Git 镜像，不会向远端推送。脚本测试按当前系统执行 PowerShell 或 Bash，状态测试仅使用本机临时 HTTP 测试端点。前端锁测试使用 Node.js、Git 和 npm 替身，不下载应用依赖。

```powershell
$env:PYTHONPATH = "$PWD/src"
python -B -m unittest discover -s tests -v
```

```sh
PYTHONPATH=src python3 -B -m unittest discover -s tests -v
```

首版验证范围和限制见[验收记录](.scratch/mvp/spec.md)。
