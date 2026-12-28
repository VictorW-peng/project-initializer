# 命令行说明

所有命令均通过 `biz-init` Skill 目录的 [skills/biz-init/scripts/cli.py](../skills/biz-init/scripts/cli.py) 直接运行，使用 Python 3.13.x 和 Git，无需 `pip install`：

```powershell
python -B "<skills_dir>\biz-init\scripts\cli.py" new ../orders --name 订单管理 --frontend react-frontend --backend java-backend --public-path /tools/ --dry-run
python -B "<skills_dir>\biz-init\scripts\cli.py" new ../orders --name 订单管理 --frontend react-frontend --backend java-backend --public-path /tools/
python -B "<skills_dir>\biz-init\scripts\cli.py" doctor ../orders --json
python -B "<skills_dir>\biz-init\scripts\cli.py" add algorithm --target ../orders --port algorithm=15025
python -B "<skills_dir>\biz-init\scripts\cli.py" template-diff frontend --target ../orders --ref main
python -B "<skills_dir>\biz-init\scripts\cli.py" template-sync frontend --target ../orders --from-commit <old_sha> --to <target_sha> --dry-run
python -B "<skills_dir>\biz-init\scripts\cli.py" template-finalize frontend --target ../orders --commit <target_sha>
```

以上新建示例只需 `app` 来源，等价底座为 `--base java-react`。若需要智能体，在预览和新建时显式传 `--capabilities agent`，或在项目建好后用 `add agent`。交互模式直接回车不选额外能力。

React 搭配 Java 或 Python 时，`wiring.application` 标明所选后端负责会话和通用 API，首屏沿用业务入口。子路径 `/tools/` 下浏览器请求 `/tools/api/**`，后端收到 `/api/**`，Cookie 路径为 `/tools/api`。本地和测试环境按前端端口配置两个回环来源，生产环境由部署方提供精确网页来源。代理须保留原始 Origin、自定义请求头与 Cookie。

初始化器在改写身份前核对包、锁顶层与锁根的名称和版本，以及直接依赖分组。体检另查生成后的身份、代理目标及未选 Agent 时的意外挂载。聊天组合须有匹配的标准声明与完整锁，安装脚本不刷新锁。静态检查不能证明依赖可安装或认证已通过运行验收。

## 模板来源与覆盖优先级

配置按字段逐层合并，优先级从高到低为：

1. 命令行 `--sources <path>`
2. 环境变量 `PROJECT_INIT_SOURCES`
3. 用户级配置 `~/.project-initializer/sources.json`
4. 内置默认 [skills/biz-init/assets/sources.json](../skills/biz-init/assets/sources.json)（默认 `source_mode: "git"`）

相对 `local_path` 以定义它的配置文件所在目录为准（支持 `~` 展开）。`new`、`add`、`template-diff`、`template-sync` 未显式传 `--source-mode` 时统一沿用当前机器合并后的 `source_mode`，与 `cli.py sources` 展示一致。

```json
{
  "source_mode": "local",
  "app": { "local_path": "../my-app-templates" }
}
```

- `local` 模式新建时从本地 Git 仓库导出已提交的 `HEAD`，忽略未提交文件并提示。普通目录仅使用确认过的公开副本。
- `git` 模式按配置的 `url`、`ref` 浅克隆/拉取到临时目录（部分 Git 服务不支持按 commit 浅拉取时自动回退全量 fetch）。请通过 Git 自身配置凭据，不在 URL 写账号或令牌。
- 业务仓清单及升级输出 JSON 均禁止写入本机绝对路径、`file://` URL 或凭据。

## 子命令

### `new` — 新建业务项目

| 选项 | 用法 |
| --- | --- |
| `--frontend` | `react-frontend` 或 `none`。仅选独立对话页时注册 `/chat` 与 `/chat/*`。 |
| `--backend` | `java-backend`、`python-backend`、`java-service`、`python-service` 或 `none`。 |
| `--base` | 兼容快捷底座（`java-react`、`python-react`、`java-backend`、`python-backend`、`react-frontend`、`java-service`、`python-service`、`none`，与 `--frontend`/`--backend` 互斥）。 |
| `--capabilities` | `agent algorithm`，可空格或逗号分隔（传 `none` 表示无）。普通业务应用默认无附加能力。 |
| `--agent-entry` | 选中 `agent` 后可重复指定 `drawer`、`page`、`panel`、`widget`，或单独选 `api`。配置文件字段为字符串数组 `agent_entries`。 |
| `--login-mode` | `local`（默认）或 `xinjing`。配置文件用 `login_mode`。只在新建时选择。 |
| `--layout` | 默认 `monorepo`（组件统一置于 `services/<role>/` 下，仍兼容存量顶层 `<role>/` 项目）。单一无前端服务（`java-backend`/`python-backend`/`java-service`/`python-service`/`agent`）可用 `flat`，平铺项目不支持追加。 |
| `--name`、`--project-id`、`--version` | 显示名可为中文，新建项目的标识须以小写字母开头（`^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$`，对齐 `scripts/release.py`）。默认版本 `0.1.0`。 |
| `--public-path` | 仅适用于含前端基座的组合，例如 `/tools/`。默认 `/`，选择独立页后，对话页位于该路径下的 `chat/`。 |
| `--port` | 可重复指定 `角色=端口`。默认连续端口：前端 `15010`、Java 后端 `15011`、Python 后端 `15012`、Java 服务 `15013`、Python 服务 `15014`、算法 `15015`、Agent `15016`。 |
| `--no-commit` | 仍初始化 Git，跳过初始提交。缺少 Git 提交身份时也会保留文件并提示。 |
| `--dry-run` | 预览装配计划 JSON，不拉取远端仓库、不写目标目录。 |
| `--interactive` | 命令行简易交互补录缺失参数。日常推荐在 Coding Agent 中通过 `SKILL.md` 对话触发。 |
| `--config <json>` | 读取项目配置 JSON，显式 CLI 参数优先。 |

React + Java 本机开发使用项目根目录的 `scripts/check`、`scripts/install`、`scripts/dev` 对应平台脚本。Java 需要 `TOKEN_SECRET`。前端端口决定 local/test 两个回环网页来源，HTTP 80 省略端口。`--public-path /tools/` 对外提供 `/tools/api`，Java 接收 `/api`。Linux 前端检查 `flock`、`curl` 和原生安装回执 `node_modules/.linux-dependencies`。

`--port` 调整本机端口和宿主映射，React 与 Java 镜像内部保持 15010 和 15011。开发编排用 `development` 阶段启动 `APP_ENV=local`。生产部署需 HTTPS、实际网页来源 `AUTH_WEB_ORIGINS`、可达的数据库及所选缓存。请在运行时注入凭据，不将本机配置写入镜像。

### 按应用选用芯境

```powershell
python -B "<skills_dir>\biz-init\scripts\cli.py" new ../orders --name orders --base java-react --login-mode xinjing --public-path /tools/ --dry-run
```

确认预览后移除 `--dry-run` 执行。`java-react`、`python-react` 可带或不带独立 Agent，登录和首跳始终归 `backend`。`--base react-frontend --capabilities agent` 使用轻量服务的应用路由。纯前端或无网页的服务不能选择芯境。显式接入才在 `wiring.application` 写入 `login_mode=xinjing`。后续追加继承选择。需要包含对应登录、成员管理和契约的公开来源，预览不等于实现已核验。

- 根目录的首跳为 `/api/xinjing/entry`。子路径示例为 `/tools/api/xinjing/entry`，直接转给唯一的 `session_owner`。禁止在日志、网页配置、助手或模型中传递首跳参数。
- 使用项目根 `scripts/dev` 或 `deploy/compose*.yaml`。部署给会话服务注入 `XJ_PUBLIC_KEY_FILE`、`XJ_KID`、`XJ_AUDIENCE`、`XJ_RESOURCE_CODE`。容器通过 Compose 覆盖文件只读挂载验签公钥，变量使用容器内路径。轻量服务保留关闭的 `.env.example`，直接单独运行服务时需另行注入完整应用配置。
- 根原生脚本在本地登录模式下从组件进程移除继承的 `AUTH_LOGIN_MODE` 和 `XJ_*`。显式接入后仅会话服务保留这些部署输入，独立助手和网页仍隔离。
- 接入芯境时，`deploy/compose.dev.yaml` 将 `deploy/runtime-config.dev.json` 只读挂载到网页容器的 `/app/dist/runtime-config.json`。它沿用生产构建、空默认权限及原有代理，只为 local 会话服务显示本地登录入口。关闭首跳仍可走本地登录，服务端权限不变。正式编排不挂载该文件。Java、Python 生产镜像的启动限制不变。
- `AUTH_LOGIN_MODE=xinjing` 固定。`XJ_ENTRY_ENABLED` 默认 `true`，缺核验配置应拒绝启动。显式 `false` 只关首跳。`XJ_FIRST_VISIT` 默认 `pending`，待授权后由成员管理员核实主体，开通或关联再进入。可显式指定 `prelinked`，或 `base_role` 加 `XJ_BASE_ROLE_KEY`，限有效非管理角色。
- 上线前确认首管通道。local 环境保留本地账号。test 和 production 的 `XJ_LOCAL_MEMBER_IDS` 默认空。需本地首管时指定有本地口令的成员，在部署副本同步设置 `auth.localLoginEnabled=true`，否则先预关联首管。网页只接收展示开关，服务端仍校验网页和 Bearer 登录。不要把名单写回公开文件。
- `doctor` 检查生成基线，包含基础应用与选配管理契约的分离、服务归属、代理和三环境声明。`check` 与 `dev start` 只提示未设置的进程变量名和首管待核验事项。私有输入和真实准入由部署方另验。保留基础 `OPENAPI_SOURCE`，选配导出用 Java 的 `xinjing.json` 或 Python、轻量脚本 `--scope xinjing`。单独设置 `XINJING_OPENAPI_SOURCE` 后在前端执行 `npm run api:check -- --xinjing`。

### `add` — 追加扩展能力

在已初始化的 `monorepo` 单仓中追加尚未安装的 `agent` 或 `algorithm`。支持 `--target`（默认当前目录）、`--port`、`--source-mode`、`--sources`、`--dry-run`。同一来源前进到新提交时，保留清单中原有的 `sources.repos` 提交和已有组件的 `source_commit`，新组件单独记录本次来源提交。先用 `--dry-run` 核对各组件版本。受管脚本或部署配置被业务修改时拒绝写入。保留团队已修改的根 Markdown 文档并给出提示。

### 助手入口与运行绑定

普通业务应用不选 Agent。显式选择服务时，带应用后端的 React 台账默认用右侧栏 `drawer`，纯对话前端默认用独立页 `page`，无前端默认用 `api`。入口按原型选择，内嵌用 `panel`，悬浮用 `widget`。仅 `page` 提供路由和导航。`api` 保留同源代理及已选应用后端的身份复核，不带聊天模块或额外前端依赖。

```powershell
python -B "<skills_dir>\biz-init\scripts\cli.py" new ../ledger --name Ledger --base java-react --capabilities agent --dry-run
python -B "<skills_dir>\biz-init\scripts\cli.py" add agent --target ../orders --agent-entry drawer --agent-entry page --dry-run
python -B "<skills_dir>\biz-init\scripts\cli.py" add agent --target ../orders --agent-entry api --dry-run
```

后两条是可选方案，确认一条后移除 `--dry-run`。聊天组合从同版应用来源读取 `combinations/react-agent/{package.json,package-lock.json}`，另核对同版 Agent 来源的 `test-host/package.json`，不导出测试宿主。追加沿用宿主原 Git 基线。已有模块、入口冲突、依赖或锁定制、组合缺件时暂停，人工核对差异。预览不执行追加或安装。锁与声明要成对保留。

带独立 Java 或 Python 应用后端时，应用和助手在同一环境运行。根入口从项目标识派生 `AGENT_ID` 与应用的 `AGENT_BRIDGE_APP_ID`。开发者选中两端运行 setup，一次配置 `AGENT_BRIDGE_TOKEN`，两端按角色隔离。已有值有冲突时停止，不覆盖。助手使用 `required`、实际后端回环地址及 `app_session_<项目标识>-backend_<环境>`。部署时注入内网 HTTPS 的 `AGENT_BRIDGE_BASE_URL`。Agent 的示例文件保留开发默认值，不应跳过根入口直接按示例启动。核对应用数据库权限种子或增量，按角色分别授予助手和台账读权。轻量组合使用下节的进程内身份策略。

使用远程桥接时，根 `scripts/check` 只读核对声明与所选服务的桥接配置，提示只列缺项及修复办法。Python 应用需提供内部访问接口、路由注册与三环境桥接配置。新建或追加时缺项会停止，先核对来源版本。

独立页保留首次直达的会话路径。身份失效或换人时会关闭原对话并清除当前地址中的会话编号。确认登录后，点击“重新打开助手”再进入，避免反复自动请求。

独立服务组合的网页经 `<站点前缀>api/agent/` 到独立 Agent 的 `/api/`，其余 `api/` 走应用后端。两端都要使用支持内部路径和服务头隔离的代理版本。体检仅确认公开配置，不校验真实密钥、角色、生产网关或 SSE 连通性。

### 轻量应用

单选 React 只创建前端。明确选择 React、无业务后端和 Agent 时，Agent 在同一端口提供登录、成员、角色、示例业务和助手。可先预览下列任一组合。

```powershell
python -B "<skills_dir>\biz-init\scripts\cli.py" new ../chat --name Chat --base react-frontend --capabilities agent --dry-run
python -B "<skills_dir>\biz-init\scripts\cli.py" new ../desk --name Desk --frontend react-frontend --backend none --capabilities agent --agent-entry drawer --public-path /tools/ --port agent=15216 --dry-run
python -B "<skills_dir>\biz-init\scripts\cli.py" add agent --target ../web --agent-entry api --dry-run
```

默认或单选 `page` 的 `/app` 在宿主顶栏下显示对话。未获助手权时仍能打开用户菜单、按权进入管理和退出。独立 `/chat` 保留权限守卫和返回入口。含侧栏、内嵌或悬浮时保留业务首屏，`api` 不安装聊天模块与依赖。已有定制业务首页应选业务入口。原代理目标已定制时先核对转发策略，追加不会强制重置。

按派生 `docs/STATUS.md` 与 `services/agent/app/business/light/README.md` 准备独立数据库、`light_app` 和首管。项目派生 `AGENT_ID`，服务私有配置提供 `POSTGRESQL_DATABASE_URL`。开发可延后配置模型，未配置无法发送或重试。从根 `scripts/dev` 启动，使用 `AGENT_LIGHT_ENABLED=true`、`AGENT_AUTH_MODE=required`、`AGENT_BRIDGE_ENABLED=false` 和 `AGENT_API_PREFIX=/api/agent`，禁止同时开远程桥接。生产提供可信 HTTPS 来源 `AUTH__WEB_ORIGINS`，部署工具单独注入模型配置。体检不验证凭据和服务连通性。

第二条示例的两个网页代理目标都是 `http://127.0.0.1:15216`，根 Compose 内均为 `http://agent:8000`。`/tools/api/auth/me` 到 `/api/auth/me`，`/tools/api/agent/health` 到 `/api/agent/health`。Cookie 路径为 `/tools/api`。服务端导出前设置相同的 `AGENT_ID` 和 `APP_ENV`，按锁安装后在助手目录用项目 Python 执行 `python scripts/export_application.py --output "<临时绝对路径>"`。前端显式设置 `OPENAPI_SOURCE` 指向该文件，再用 `npm run api:sync` 和 `npm run api:check` 同步 13 个固定身份操作和已选业务扩展。初始化器只装配，不执行导出、同步、安装或启动。

### python-react

`--base python-react` 等价于 `--frontend react-frontend --backend python-backend`。使用 `python-backend` 时项目标识最多 120 个字符，加上 `-backend` 后的 `APP__SERVICE_NAME` 最多 128 个字符。默认前端 15010、后端 15012。指定 `--public-path /tools/ --port frontend=15210 --port backend=15212` 时，本机代理指向 `http://127.0.0.1:15212`，镜像仍用 15010 和 15012。Python 的 `APP__API_PREFIX` 保持 `/api`，`AUTH__COOKIE_PATH` 为 `/tools/api`。支持认证的模板按 `app_session_<APP__SERVICE_NAME>_<APP__ENV>` 区分 Cookie。

本机先按后端指南准备数据库，通过进程环境或 `services/backend/.env.local.local` 提供 `DATABASE__URL`，再运行根 setup。local/test 的 `AUTH__WEB_ORIGINS` 为前端端口的两个 HTTP 回环来源。生产须从部署环境注入精确的 HTTPS 网页来源。开发 Compose 使用 `development` 阶段与 `APP__ENV=local`。

按锁安装后，在派生 `services/backend` 执行 `.\.venv-windows\Scripts\python.exe scripts/export_openapi.py --scope application --output "<临时绝对路径>"`。Linux 使用 `.venv/bin/python`。在派生 `services/frontend` 将 `OPENAPI_SOURCE` 显式设为该文件绝对路径，再依次运行 `npm run api:sync`、`npm run api:check` 和原生验证、构建脚本。缺少认证配置或应用范围导出时先核对模板版本，不导入全量接口。初始化器不会执行这些步骤。

### `doctor` — 离线静态检查

检查 `project-manifest.json`、工程入口、端口和环境配置、规范链接、私有文件排除与前端接线。标准 React 需要 local、test 和 production 三份 runtime-config。搭配 Java 或 Python 时核对 Vite 通用代理的目标与路径重写、Nginx 两条通用 API 映射及本机网页来源。认证规范引用的同目录 Agent 协议和 JSON 样例按需检查，不启用 Agent。Python 还检查 `uv.lock` 根身份与三环境设置，提示缺失的会话配置和导出选项。服务可用性和生产部署需单独验证。支持 `--json` 输出结构化结果（`ok`、`errors`、`warnings`），有 `ERROR` 时退出码为 `1`。

### `sources` — 查看生效的模板来源

只读输出当前合并后的模板来源 JSON（`source_mode`、`user_config_path`、`user_config_exists` 及 `app`/`agent` 各自的 `url`、`ref`、`local_path`、`local_exists`），支持 `--sources <path>` 预览覆盖效果，方便在拉取前与用户核对 Git 地址或本地路径。

### `template-diff` — 模板变更与影响面扫描

对已安装组件（如 `agent`、`backend`、`algorithm`）按“旧基线 commit / 目标 ref / 业务现状”执行黑名单全量扫描与 SHA-256 三方比对，输出精简 JSON：

- 分类统计与清单：`unchanged`、`safe_sync`、`conflicts`、`framework_overrides`（含上游未改但业务改过的框架文件与重叠改动，带 `adopt_action`）、`merge_files`、`protected_business`；
- `impact_signals`：自动汇总客观影响维度（`framework_changed_files`、`framework_areas`、`framework_overrides_count`、`dependencies_changed`、`config_changed`、`migrations_added`、`entry_or_deploy_changed`、`frontend_changed`、`business_reference_changed`），供升级评估做风险评级和定向回归；
- `warnings`：业务侧框架改动沉淀提醒、外层入口脚本增删、新增迁移文件及前端模块变更提示。

| 选项 | 用法 |
| --- | --- |
| `role` | 必填，业务仓已安装的组件角色（`frontend`、`backend`、`algorithm`、`agent`；旧版耦合 `java-react`/`python-react` 清单暂不支持）。 |
| `--target` | 业务仓路径，默认当前目录。 |
| `--ref` | 目标分支、tag 或 commit（默认取来源配置中的 `ref`）。 |
| `--from-commit` | 旧基线 commit（仅在清单缺少 `source_commit` 时兜底使用）。 |
| `--source-mode` / `--sources` | 覆盖取源模式与配置。 |

分区规则默认取 `skills/biz-init/assets/manifests/<template>.json` 中的可选 `upgrade` 段，并在目标模板 `template.json` 声明了可选 `upgrade` 字段时自动叠加。

### `template-sync` — 同步框架文件 / 按模板权威对齐

使用与 `template-diff` 相同的三方校验逻辑，在写入前实时重算硬盘哈希，失败时完整回滚。默认保守模式**仅同步 `safe_sync` 中无冲突的框架文件**；加上 `--adopt-template` 后则**以新版模板为准对齐全部框架层**（将 `framework_overrides` 中的改动按 `adopt_action` 覆盖/恢复/清理，并在输出 `adopted_overrides` 中逐项列出）。

| 选项 | 用法 |
| --- | --- |
| `role` | 必填，组件角色。 |
| `--target` | 业务仓路径，默认当前目录。 |
| `--to` | 必填，目标分支、tag 或 commit。 |
| `--from-commit` | 旧基线 commit（清单缺失时兜底）。 |
| `--dry-run` | 仅输出 `planned`、`adopted_overrides` 与 `remaining`，不修改任何文件。 |
| `--adopt-template` | 模板权威模式：以新版模板为准对齐全部框架层，覆盖/清理业务侧框架改动（含上游未改但业务改过的框架文件）。仅在阶段 1 评估并经用户确认后使用。 |
| `--source-mode` / `--sources` | 覆盖取源模式与配置。 |

无论是否开启 `--adopt-template`，`template-sync` **严禁修改**业务保护区（`protected_business`）、合并区（`merge_files`）、业务无关自建文件、私有 `.env.*` 和 `project-manifest.json`。所有适用验证通过后，再调用 `template-finalize` 原子更新来源元数据。

### `template-finalize` — 升级验收后更新来源元数据

在阶段 2 全部验证通过且完成整版对齐后，原子更新 `project-manifest.json`、组件 `application.json`（含 Agent 的 `source`），并自动运行 `doctor` 复核；若体检不通过则自动回滚。

| 选项 | 用法 |
| --- | --- |
| `role` | 必填，组件角色（如 `agent`）。 |
| `--target` | 业务仓路径，默认当前目录。 |
| `--commit` | 必填，已对齐的目标模板完整 40 或 64 位 commit SHA。 |
| `--ref` | 可选，同步更新来源分支/tag 名称。 |
| `--dry-run` | 仅预览将更新的文件与来源记录，不写盘。 |

## 新项目的首次启动

新建时先采用显式 `--project-id`，其次是有效目标目录名，再由显示名推导。已有项目保留原标识。检查预览中的会话服务、页面、工具和外部依赖。旧项目的数据库归属或迁移记录未知时，先备份并独立评估接管，禁止初始化器替库补历史。

开发者在派生项目根目录运行 `.\scripts\setup.ps1 local` 或 `bash scripts/setup.sh local`。它按服务补缺、安装锁定依赖并执行离线检查，已有私有值不重置。可分开执行 install 与 check。进程优先，应用后端依次读取 `.env.<环境>.local`、`.env.private` 和公开配置，助手只读私有 `.env.<环境>`，占位或显式空值不会静默回退。检查报告阻塞、可延后和未验证项。

独立测试专库运行 setup test 时可交互确认启用 auto。未确认或无终端时默认 validate，已明确指定的模式保留。此选择只决定迁移方式，实际目标须由服务在 prepare 核准。

日常运行 `.\scripts\dev.ps1 start local` 或 `bash scripts/dev.sh start local`。全部选中服务检查通过后，按序在前台交给有库服务 prepare。核对脱敏目标，按服务提示开通首管，全部准备成功后才启动。失败先按提示处理，再重跑同一命令。不要把首管口令或迁移材料写入普通配置。根动作返回 0 表示完成，1 表示阻塞或执行失败，2 表示参数或协议错误。stop 和 status 保留原语义。详见[公开声明与受控动作](startup.md)。

## 开发容器的运行配置

在派生项目根运行 `.\scripts\setup.ps1 -Target compose` 或 `bash scripts/setup.sh --target compose`，按 `deploy/README.md` 准备容器配置。从项目根使用 `deploy/compose.dev.yaml`，目标挂载、前台单次准备、芯境公钥与可选 PostgreSQL 覆盖见派生 `deploy/README.md`。新版项目需支持 `env_file` 的 required 和 format: raw。Java、Python 应用后端只构建 `development` 阶段，分别监听 `0.0.0.0:15011`、`0.0.0.0:15012`。`--port` 只改宿主回环映射和对应本机配置。后端继承各镜像的就绪探针。若 `doctor` 提示来源缺少该阶段，请用原生脚本或更换来源重新生成。生产继续用默认 `runtime` 镜像与原有校验。

- 后端从组件目录的 `.env.local` 读取公开配置，再由容器专用私有 `.env.local.compose.local` 覆盖。Java 需提供 `DATABASE_URL`、`DATABASE_USERNAME`、`DATABASE_PASSWORD`、`TOKEN_SECRET` 及所选缓存参数，Python 需 `DATABASE__URL`。填写容器可达的地址，容器内的回环地址指向容器自身。不要把私有参数放入构建上下文或提交到 Git。
- 助手从组件的容器专用私有 `.env.local.compose.local` 加载数据库与模型配置。开发编排固定容器端口 8000。轻量组合由助手管理登录，探活 `/api/agent/health`，关闭远程桥接。独立助手探活 `/api/health`。配置远程桥接时登录仍由应用后端管理。
- 服务级 `env_file` 仅向该容器供参。编排中 `${…}` 引用的变量需通过启动 Compose 的进程环境或受控 `--env-file` 提供。新项目的轻量应用与独立助手使用派生的 `AGENT_ID`。远程桥接另需同一应用同一环境的 `AGENT_BRIDGE_TOKEN` 与容器可达、证书链受信的 HTTPS `AGENT_BRIDGE_BASE_URL`。开发编排不提供该 TLS 端点。选配芯境时由会话服务的容器私有文件提供相关变量，并用部署覆盖文件把验签公钥只读挂到登录服务。
- React 镜像保留 production 构建和监听 15010。芯境开发覆盖仅挂载公开网页配置，探针仍检查站点路径下的 `runtime-config.json`、生产构建标识和空默认权限。开发配置不进入生产编排。

## 业务仓本地运行与版本兼容

v0.2.0 生成的项目在 `project-manifest.json` 记录 `initializer.created_version` 和 `initializer.current_version`。缺少 `initializer` 的首版项目保留原有脚本和操作方式。`doctor`、`add`、`template-diff`、`template-sync` 均不会自动提升 `initializer.current_version`。

Agent 采用直接复制，未生成上游发布基线。升级完成后仍需按业务仓 `docs/STATUS.md` 和改造方案核对模型、正式认证、依赖锁、数据库迁移与业务协议。
