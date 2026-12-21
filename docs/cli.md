# 命令行使用说明

在本仓根目录可直接执行下列命令。第一条只预览，第二条才创建目录。替换示例目标和项目名即可使用。

```powershell
python -B project-init.py new ../orders --name 订单助手 --base java-react --capabilities agent --public-path /tools/ --dry-run
python -B project-init.py new ../orders --name 订单助手 --base java-react --capabilities agent --public-path /tools/
python -B project-init.py doctor ../orders
python -B project-init.py add algorithm --target ../orders --port algorithm=18090
python -B project-init.py add mcp --target ../orders
```

使用 `python -B project-init.py new --interactive` 启动向导。也可在自己的 Python 环境中用 `python -m pip install -e .` 注册 `project-init` 命令。工具安装与业务项目初始化相互独立。源码及可编辑安装使用本仓的资源和相邻模板目录，安装 wheel 后用 `--sources` 指定本机映射或显式选择 Git 模式。

## 组合与参数

| 选项 | 用法 |
| --- | --- |
| `--base` | `java-react`、`python-react`、`java-service`、`python-service`、`none`。选择 `none` 至少需一项附加能力。 |
| `--capabilities` | `agent algorithm mcp`，可空格或逗号分隔。只在 React 宿主同时选择 Agent 时接入聊天页面。 |
| `--layout` | 默认 `monorepo`。单独的 Java 服务、Python 服务、Agent 或 MCP 可用 `flat`，平铺项目不支持追加。 |
| `--name`、`--project-id`、`--version` | 显示名可为中文，自动从 ASCII 名称或目录推导小写连字符标识。无法推导时指定 `--project-id`。默认版本 `0.1.0`。 |
| `--public-path` | 仅适用于 Web，例如 `/tools/`。默认 `/`，聊天页面位于该路径下的 `chat/`。 |
| `--port` | 可重复指定 `角色=端口`。前端 8001，Java 后端 8080，Python 后端 8000，Agent 15002，算法 18080，MCP 18082。 |
| `--no-commit` | `new` 仍初始化 Git，跳过初始提交。缺少 Git 提交身份时也会保留已生成项目并提示。 |
| `--dry-run` | 在 `new`、`add` 预览计划，不检出远端仓库，不写目标。实际执行才验证模板改写位置和文件冲突。 |

`new` 支持 `--config project.json`。显式命令行参数优先，`ports` 按角色覆盖。`target_dir` 相对于执行目录，配置中的 `sources` 相对于该配置文件。

```json
{
  "target_dir": "../inspection",
  "name": "质检助手",
  "project_id": "inspection",
  "version": "0.1.0",
  "base": "python-react",
  "capabilities": ["agent", "mcp"],
  "layout": "monorepo",
  "public_path": "/tools/",
  "ports": {"backend": 8100, "agent": 15003},
  "source_mode": "local",
  "no_commit": true
}
```

## 模板来源

源码目录和可编辑安装使用根目录的 [sources.json](../sources.json)。其中 `source_mode` 只控制双击向导，默认值为 `git`。命令行 `new` 默认使用 `local`，可用 `--source-mode git` 切换。`add` 默认沿用原项目的取源模式。

默认本地目录为工具仓同级的 `app-service-platform` 和 `ai-agent-platform`，后者下有独立的 `agent-service-template`、`mcp-service-template`。纯 Agent 无需 app 源，MCP 要从 app 取得公共规范。

仓库地址、分支和目录按字段合并，优先级从高到低为 `--sources` 指定的文件、根目录的 `sources.json`、内置默认值。相对路径以填写该路径的配置文件所在目录为准。以下示例可保存为 `sources.local.json` 并通过 `--sources sources.local.json` 仅覆盖 app 的本地位置。

```json
{
  "app": {"local_path": "../my-app-templates"}
}
```

- 默认 `local` 从本地 Git 仓库导出已提交的 HEAD，忽略未提交文件并提示。普通目录按白名单复制，记录空提交。仅使用可信且已清理私有配置的模板源，特别是 MCP 初始化会执行所选模板的原生 Python 脚本。
- `--source-mode git` 按对应 `url`、`ref` 浅克隆，默认 `main`，只在取源阶段需要访问仓库。请通过 Git 自身配置凭据，不在 URL 写账号或令牌。可以使用本地 Git 镜像做离线验证。
- 每个项目记录实际使用的来源和组件目录。`add` 默认沿用原取源模式。若使用过自定义来源，追加时再次传入 `--sources`。已有同源提交发生变化时需提供原版本，避免混装。

## 交付和检查

`new` 只接受空目录或不存在的路径，在同一文件系统暂存并检查，交付后初始化 Git，默认创建初始提交。`doctor` 只读检查项目清单、工程入口、端口和环境、规范链接、私有文件及前端接线。`ERROR` 导致非零退出，`WARNING` 提示待办。

`add` 默认操作当前目录，也支持 `--target`。仅面向本工具生成的单仓。重复追加、同名目录、冲突的代码挂点，以及需要重写但已被业务修改的脚本或部署配置会阻止追加。先用 `--dry-run` 查看计划，成功后自行审查并提交。首版不支持存量工程纳管、原生 Agent 升级或崩溃恢复。

`new` 生成项目与组件的技术说明。使用工程技能时，在业务仓根目录单独调用 `$setup-matt-pocock-skills`。未配置技能也能运行 `doctor` 和 `add`。追加时，工具保留业务组已修改的根协作规则、项目说明、文档索引、集成待办和公共规范索引，提示需要手动补充的文件。已有工单和技能配置保持原样。

## 业务仓本地运行与版本兼容

v0.2.0 新项目的 `project-manifest.json` 记录 `initializer.created_version` 和 `initializer.current_version`。`--version` 仍指定业务应用版本。缺少 `initializer` 的首版项目保留原有脚本和操作方式。`doctor` 和 `add` 均不会升级工程版本。

生成后按[项目运行步骤](../README.md#运行新项目)在业务仓操作。`check` 本地检查工具、配置准备和已有依赖。`doctor` 只检查工程文件。`install` 调用组件安装入口，Windows 和 Linux 各自安装。`dev` 支持 `start [local|test]`、`stop` 和 `status`。Bash 脚本需要 Bash 4+，HTTP 状态查询使用 curl。

所有入口默认操作全部角色。按需追加 `-Services backend,frontend`（PowerShell）或 `--services backend,frontend`（Bash），只填写项目已有角色。启动中断后已启动的服务继续运行，按提示停止或重试。`status` 只报告本机探测结果，无法确认时显示 `Unknown`。

在 v0.2.0 项目中，接入 Agent 时若由工具新增 `react-markdown`，首次显式安装前端会先在隔离目录同步锁文件，再交给原生脚本安装。成功后请审阅并提交 `frontend/package-lock.json`。已有未提交的锁文件改动或无关依赖冲突会阻止同步。使用 `--no-commit` 且尚无首次提交时，无法通过 Git 区分原始锁与手工编辑，请在首次安装前核对锁文件。已匹配的锁不会重复同步。

Agent 采用直接复制，未生成发布基线。仍需按业务仓 `docs/STATUS.md` 配置模型、正式认证、外部镜像和业务协议。
