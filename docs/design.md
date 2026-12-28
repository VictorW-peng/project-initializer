# `project-initializer` 设计与版本规划

> [!NOTE]
> **架构演进说明**：自重构为纯 Agent Skills 套件并迁移至新仓库 `app-project-templates` 后，本仓在 `skills/` 下提供 4 个 `biz-*` 独立 Skill（`biz-init` 承载共享 `scripts/` 与 `assets/`，`biz-add`、`biz-upgrade`、`biz-doctor` 复用同级脚本），面向 6 套完全独立且自带 `Dockerfile` / `service.{sh,ps1}` / `template.json` / `application.json` 的现代模板（`react-frontend`、`java-backend`、`python-backend`、`java-service`、`python-service`、`agent`，默认顺延端口 `15010–15016`，保留对存量旧全栈清单与顶层目录项目的兼容）。当前实际用法见[README](../README.md)与[命令行说明](cli.md)；下方第 1–12 节保留 v0.1.0–v0.3.0 的历史背景，第 13 节记录当前纯 Skill 与通用升级引擎架构。

初始化器从本地目录或 Git 分支装配项目，保持上游仓库不变。业务仓交付后应能独立开发、构建和部署，无需保留初始化工具或上游检出目录。

| 初始化工具版本 | 状态 | 范围 | 章节 |
| --- | --- | --- | --- |
| v0.1.0 | 已交付 | 新建、追加、离线体检、源码启停和部署骨架 | 第 1–8 节 |
| v0.2.0 | 已实现 | 本地环境检查、统一安装、按组件启停、状态查询和工程版本记录 | 第 9、10、12 节 |
| v0.3.0 | 设计阶段，按上游能力分批接入 | 镜像构建、联调与部署，为已有 v0.2.0 项目补齐 Docker 能力 | 第 9、11、12 节 |

**第 11 节及其他章节中的 v0.3.0 内容仍为规划。** 当前操作见[使用说明](../README.md)和[命令行说明](cli.md)。工具版本与业务项目的 `--version`、上游模板版本、MCP 工具定义版本分别管理。

---

## 1. 目标与边界

### 1.1 首版目标
业务团队提供项目名、目标目录、应用类型和扩展能力。工具生成独立的业务仓库，包含所选源码、技术规范、开发指南、脚本、部署骨架和 `project-manifest.json`，支持离线检查（`doctor`）和追加能力（`add`）。交付文档回答三个问题：如何配置并启动、在哪里扩展业务、如何验证改动。上游的历史决定与验收记录不作为业务项目的结论。

项目创建和工程技能配置分开进行。初始化器不依赖 Codex，不探测或调用技能。团队可先完成本地开发环境配置，再在业务仓首次使用工程技能前执行一次 `$setup-matt-pocock-skills`，详见第 6.3 节。

### 1.2 执行环境与边界
- **运行环境**：Python 3.13.x 标准库 + Git CLI，**无第三方 Python 依赖**。初始化过程不依赖 Node.js、uv、Maven、Docker 或 Bash。
- **执行边界**：
  - 命令行新建项目默认使用 `--source-mode local`。双击向导默认使用 Git，可在根 `sources.json` 中切换。
  - 可选 `--source-mode git`，从配置的远端仓库 `main` 分支（或指定 `ref`）浅克隆到临时目录后执行相同的离线装配；
  - 初始化阶段只做文件处理、定点文本/JSON 改写、必要的 `git init` / 初始提交，以及 MCP 原生 `scripts/template.py init` / `check`；
  - **禁止**在初始化阶段执行 `npm install`、`uv sync`、`mvn`、启动服务、连接数据库/注册中心或构建 Docker 镜像。

### 1.3 首版范围之外
- **不要求上游打 Git tag，不改动上游仓库**（`app-service-platform`、`mcp-service-template`、`agent-service-template` 首版均保持现状零改动）。
- Agent 采用直拷模式。原生 `template.py init`、模板升级和子树三方合并另行评估，不作为 v0.2.0 或 v0.3.0 的前提。
- **不做 `adopt`**（存量老项目自动纳管）。
- **不做预制 `package-lock.json` 离线二进制补丁**（首版挂载 Agent 前端模块时只向 `frontend/package.json` 写入 `"react-markdown": "10.1.0"`，并在终端和 `docs/STATUS.md` 提示用户在 `frontend/` 执行一次 `npm install` 更新锁文件）。
- **不做复杂的崩溃事务日志与回滚状态机**（`new` 要求目标目录不存在或为空，先在临时目录组装校验，成功后再移入目标；`add` 遇冲突直接停止并报错，不强改业务文件）。
- **不裁剪模板内部深层业务代码**（如若依的菜单/部门/字典模块），不自动实现正式认证或业务联调协议，不为缺少 `Dockerfile` 的模板编造镜像构建上下文。

---

## 2. 模板来源（直接基于本地目录 / `main`）

三个上游模板仓库配置于根目录的 [sources.json](../sources.json)。双击 `start.bat` 时读取其中的 `source_mode`，默认使用 `git`，选择 `local` 时按配置文件所在目录解析相对路径。命令行新建默认使用 `local`，可用 `--source-mode` 选择模式，用 `--sources <path>` 覆盖仓库配置。

| 来源键 | 默认本地位置（以工具仓根目录为起点） | 默认分支 | 取用内容 |
| --- | --- | --- | --- |
| `app` | `../app-service-platform` | `main` | `java-react-template/`、`python-react-template/`、`java-service-template/`、`python-service-template/`、`standards/` |
| `agent` | `../ai-agent-platform/agent-service-template` | `main` | `backend/`、`frontend-module/`（排除 `test-host/`） |
| `mcp` | `../ai-agent-platform/mcp-service-template` | `main` | 服务根目录（含 `src/`、`scripts/template.py`、`tests/`） |

**取源规则**：
1. 仅解析本次所选组件实际需要的来源（纯 MCP 仍需 `app` 提供 `standards/`；纯 Agent 不依赖 `app`）。
2. `--source-mode local`（默认）：校验本地目录及所需子目录存在。若该目录是 Git 仓库，优先读取 `HEAD` 提交树（如 `git archive`）或在白名单复制时严格排除未提交私有文件/构建产物并记录当前 `HEAD` commit；若存在未提交修改仅给出提示，不报错阻断。
3. `--source-mode git`：使用 `git clone --depth 1 --branch <ref>`（默认 `main`）拉取到临时目录后，再复用同一套本地导出流程。
4. `project-manifest.json` 仅记录共享字段（来源标识、权威 URL、分支/ref、解析到的 commit、装配模式），**不写入**本机绝对路径、用户名、密码或令牌。

---

## 3. CLI 命令、输入与项目布局

### 3.1 命令集

| 命令 | 首期阶段 | 行为 |
| --- | --- | --- |
| `project-init new <target_dir>` | 核心（阶段 1–3） | 初始化全新业务仓。支持交互式向导、CLI 参数或 `--config <json>`；支持 `--dry-run` 仅打印装配计划不写盘；默认执行 `git init` 并在 `doctor` 通过后做初始提交（`--no-commit` 可跳过提交）。 |
| `project-init doctor [target_dir]` | 核心（阶段 1–3） | 离线只读检查（默认当前目录）：校验清单、禁止文件、私密文件未入库、端口无冲突、规范链接有效、前端与 Agent 接线一致。 |
| `project-init add <capability>` | 增强（阶段 4） | 读取已初始化单仓的 `project-manifest.json`，追加尚未安装的 `agent`、`algorithm` 或 `mcp`，增量更新规范、接线、脚本、部署骨架与清单（默认不自动提交）。 |

### 3.2 输入与自动推导
- **参数优先级**：显式 CLI 参数 > `--config` 配置文件 > 默认推导值。
- **项目标识**：
  - `--name`：项目显示名（支持中文）。
  - `--project-id`：小写 `kebab-case`（`^[a-z0-9]+(?:-[a-z0-9]+)*$`）；省略时从 ASCII 显示名或目标目录名推导，无法推导时交互补录或非交互模式报错。
  - `--version`：默认 `0.1.0`（`X.Y.Z` 语义化版本）。
  - 子组件名推导：`<id>-frontend`、`<id>-backend`、`<id>-agent`、`<id>-algorithm`、`<id>-mcp`；指标命名空间把 `-` 替换为 `_`（数字开头按合法前缀处理或报错）。
- **其他选项**：
  - `--base`：`java-react` | `python-react` | `java-service` | `python-service` | `none`。
  - `--capabilities`：可多选 `agent`、`algorithm`、`mcp`；`--base none` 时至少选一项。允许 Python 业务后端与 `algorithm` 共存。
  - `--layout`：`monorepo`（默认）或 `flat`（仅允许单个无前端服务：`java-service`、`python-service`、`agent`、`mcp`）。
  - `--public-path`：默认 `/`，规范为首尾带 `/`（无前端时禁止传入）。
  - `--port <role>=<port>`：按组件覆盖端口（1–65535 整数，同机端口不得冲突）。

### 3.3 默认无冲突端口表

| 角色 | 环境变量键 | 模板原默认 | 产品默认 |
| --- | --- | ---: | ---: |
| `frontend`（Java React） | `FRONTEND_PORT` | 8001 | **8001** |
| `frontend`（Python React） | `FRONTEND_PORT` | 8002 | **8001** |
| `backend`（Java Web） | `SERVER_PORT` | 8080 | **8080** |
| `backend`（Python Web） | `SERVER__PORT` | 8000 | **8000** |
| `backend`（Java 独立服务） | `SERVICE_PORT` | 18084 | **8080** |
| `backend`（Python 独立服务） | `SERVICE_PORT` | 18083 | **8000** |
| `agent` | `SERVER_PORT` | 15002 | **15002** |
| `algorithm` | `SERVICE_PORT` | 18083 | **18080** |
| `mcp` | `SERVER_PORT` | 18082 | **18082** |

### 3.4 单仓交付目录（默认 `monorepo`）
仅生成实际选中的组件目录，不建空目录：

```text
<project>/
├── frontend/                     # 唯一产品前端（React 19 + Ant Design 6 + Vite 8）
│   └── src/modules/
│       ├── AgentRoute.tsx        # [选 agent 时生成] 宿主维护的 /chat/* 页面桥接
│       └── agent/                # [选 agent 时复制] Agent 前端白盒模块（core/、components/、renderers/）
├── backend/                      # Java 或 Python 业务后端
├── agent/                        # Agent 后端（保留 framework/ 可修改权与 .env.example）
├── algorithm/                    # 独立 Python 算法服务
├── mcp/                          # 项目专用 MCP 服务
├── standards/                    # 按需去重合并的公共工程规范 + standards/README.md
├── deploy/                       # compose.yaml、compose.dev.yaml 及按需生成的 nginx/default.conf
├── scripts/                      # dev.ps1、dev.sh
├── docs/                         # README.md、STATUS.md，Web 项目另有 development.md
├── AGENTS.md
├── README.md
├── .gitignore
├── .gitattributes
└── project-manifest.json
```

> **`flat` 布局**：将单一无前端服务直接平铺到目标根目录 `.`，保留原生脚本、配置和目录结构，补充或合并根 `README.md`、`AGENTS.md`、`.gitignore`、`docs/`、`project-manifest.json`，不覆盖服务原生入口脚本。

---

## 4. 六套模板导出与改写契约

所有模板契约先集中维护在工具仓 `src/project_init/data/manifests/*.json` 中。`algorithm` 复用 `python-service.json`，仅覆盖角色名、落点（`algorithm/`）和默认端口（`18080`）。

### 4.1 公共排除黑名单（全模板适用）
导出时一律排除：`.git/`、上游 `.scratch/`、`node_modules/`、`.venv/`、`target/`、`dist/`、`coverage/`、`playwright-report/`、`test-results/`、`__pycache__/`、`.pytest_cache/`、`.ruff_cache/`、`.runtime/`、`.agent-workspace/`、`.idea/`、`.codex-temp/`、`.env.*.local`、以及 Agent 的私有 `.env` / `.env.local` / `.env.test` / `.env.production`。

> **注意**：`java-react`、`python-react`、`java-service`、`python-service`、`mcp` 的三环境标准配置 `.env.local` / `.env.test` / `.env.production` 是**受管占位配置，必须保留提交**，不可一刀切排除 `.env.*`。

### 4.2 各模板导出、改写与测试保留规则

| 模板 | 单仓落点 | 导出与定点改写重点 | 工程测试保留规则 | 所需 `standards/`（相对 `app-service-platform/standards/`） |
| --- | --- | --- | --- | --- |
| `java-react` | `frontend/`、`backend/` | 改写 `frontend/project.json`、`package.json` 及 `package-lock.json` 根项目名、三环境 `.env.*`（`PUBLIC_PATH`/`FRONTEND_PORT`/`API_PROXY_TARGET`）；后端改写 Maven `artifactId`/`name`/`finalName`（同步构建脚本与 Windows 产物名）及三环境 `SERVER_PORT`。后端旧 `PythonServiceClient` 保持关闭状态并在 `docs/STATUS.md` 说明。覆盖端口时同步更新 `frontend/docs/guide.md`、`tests/readme.test.mjs`、`tests/tool-config.test.mjs` 中的端口引用。 | 保留 `frontend/tests/` 与 `backend/` 测试；排除模板初始化指南。 | `java`、`database`、`frontend`、`ui`、`templates/frontend` |
| `python-react` | `frontend/`、`backend/` | 改写 `frontend/package.json` 及 `package-lock.json` 根项目名、三环境 `.env.*`（默认端口从 `8002` 改为 `8001`，同步 `vite.config.ts`、`docs/guide.md`、`tests/readme.test.mjs`、`tests/tool-config.test.mjs`）；后端改写 `pyproject.toml` 及 `uv.lock` 根项目名、API 标题、指标名与三环境 `SERVER__PORT`。 | 排除模板根 `tests/` 和 `docs/template-initialization.md`；保留 `frontend/tests/` 与 `backend/tests/`。 | `python`、`database`、`frontend`、`ui`、`templates/frontend` |
| `java-service` | `backend/`（平铺为 `.`） | 定点修改 `pom.xml` 的 `artifactId`/`name`/`finalName`、Spring `application.name`、双平台脚本中的 JAR 名及三环境 `SERVICE_PORT`（单仓默认 `8080`）。保留默认 Java 包路径。 | **必须保留根 `tests/`**（`verify.sh` 直接执行其中脚本）。 | `java`、`templates/service-feature-design.md` |
| `python-service` | `backend/` 或 `algorithm/`（平铺为 `.`） | 修改 `pyproject.toml` 与 `uv.lock` 根项目名、API 标题、打包脚本产物名及三环境 `SERVICE_PORT`（`backend` 默认 `8000`，`algorithm` 默认 `18080`）。保留 `service_app` 导入路径。 | **必须保留根 `tests/`**（`verify.sh` 校验该目录）。 | `python`、`templates/service-feature-design.md` |
| `agent`（首版直拷） | `agent/`（平铺为 `.`）；有前端时另拷 `frontend/src/modules/agent/` | 直接从 `agent-service-template` 复制 `backend/`（排除私有环境文件与运行产物，保留 `.env.example`、`app/`、`tests/`、`scripts/`、`windows/`、`pyproject.toml`、`uv.lock`、`Dockerfile`、`compose.yaml`、`template.json`）；有前端时复制 `frontend-module/` 到 `frontend/src/modules/agent/`（排除 `test-host/`）。写入 `agent/application.json`（记录 `name`、`version`、`backend_dir`、`frontend_dir` 及直拷来源信息，不伪造 tag 基线）。端口覆盖同步写入 `agent/.env.example`。 | 保留 `agent/tests/` 与 `agent/scripts/tests/`。 | 无硬依赖 |
| `mcp` | `mcp/`（平铺为 `.`） | 按白名单复制后，在 `mcp/` 根目录调用原生 `python scripts/template.py init <id>-mcp <version>`；随后核对 `tests/contracts/demo-tools.json` 中的 `definition_version`（当前 `0.2.0`），将其写回三环境 `APP_SERVICE_VERSION` 以免默认应用版本 `0.1.0` 打挂契约快照测试，并显式写入三环境 `SERVER_PORT`；最后运行 `python scripts/template.py check`。保留 `template.json`、`pyproject.toml`、`uv.lock` 与 `MCP_DELEGATION_ISSUER` 默认值。 | **必须保留根 `tests/`**（含契约快照测试）。 | `python`、`templates/service-feature-design.md` |

> **改写安全约束**：全部替换规则只做定点字段/结构改写（JSON 解析写回、正则限定键名或上下文），保留 UTF-8 编码与原换行风格，禁止整仓无差别字符串替换框架名或第三方包版本。

### 4.3 文档取舍

保留维护当前工程需要的约束、示例与验证步骤。上游的独立建仓指南、历史工单、设计评审、历史架构决策记录和模板发版流程不进入业务协作规则。保留有效技术结论，修正项目身份、路径及受影响的文档链接。各组件自己的技术规范与测试随代码交付。

| 模板 | 业务项目中的开发入口及处理方式 |
| --- | --- |
| Java + React | 根 `docs/development.md` 保留开发顺序、权限、跨层契约和验证要求。`docs/feature-selection.md` 说明可选能力和变更约束，移除模板团队的历史决定。根协作规则指明 `backend/platform-business/`。 |
| Python + React | 根 `docs/development.md` 保留分层、双数据库兼容、开发工具和验收清单。根协作规则明确 `backend/src/app/bootstrap/` 与 OpenAPI 契约。排除派生指南和模板提示词示例。 |
| Java Service、Python Service、算法 | 保留服务内的开发、选配、运维指南和技术规则。移除初始化操作入口，继续要求确认用途、认证归属、API 路径和外部依赖。算法沿用 Python 服务规则。 |
| Agent | 服务内新增 `docs/business-agent.md`，从模型配置、提示词和工具注册引导到业务测试。仅搭配 React 时提供前端渲染器入口。沿用后端局部规则，不引入模板仓工作流、发布记录和历史 ADR。 |
| MCP | 保留运行、结构、结果、访问控制、调用审计与设备示例。重建服务文档索引和 `docs/onboarding.md`，排除初始化指南、历史 ADR、模板的 `docs/agents/` 和技能配置段。组件技术术语在单仓中保留于 `mcp/CONTEXT.md`，平铺时移至 `docs/mcp-glossary.md`，避免把模板术语当成业务仓根领域配置。 |

---

## 5. 前端与 Agent 最小自动接线（仅当同时存在 `frontend/` 和 `agent/` 时执行）

严格保持 `frontend/src/modules/agent/` 内部源码纯净，所有宿主桥接代码放在该目录之外：

1. **依赖声明**：检查 `frontend/package.json` 的 `dependencies`，若缺少 `react-markdown`，添加 `"react-markdown": "10.1.0"`。首版不运行 `npm install`，在初始化摘要和 `docs/STATUS.md` 明确提示用户执行一次 `npm install` 以同步 `package-lock.json`。
2. **环境与代理**：
   - 在 `frontend/.env.{local,test,production}` 写入 `AGENT_PROXY_TARGET=http://127.0.0.1:<agent_port>`（默认 `15002`）。
   - 在 `frontend/vite.config.ts` 的 `server.proxy` 中，**在通用 `/api` 规则之前**插入 Agent 代理规则（兼容 `PUBLIC_PATH`，将 `<base>api/agent/...` 重写为 `/api/...`，不误匹配 `/api/agentx`，且不套用 Python 前端的 `/api/health` 重写）。
3. **页面桥接与受保护路由**：
   - 在 `frontend/src/modules/AgentRoute.tsx`（子树之外）生成桥接组件：使用宿主的 `AuthGuard`、`useAppRuntime()` 和 `deploymentPaths(import.meta.env.BASE_URL)`，挂载 `ChatProvider`（`baseUrl={paths.apiBaseUrl + "/agent"}`、`getAuthHeaders`、`credentials="same-origin"`、`renderers={businessToolRenderers}`）与 `ChatPage`（`home={paths.base + "chat"}`）。
   - 在 `frontend/src/app/routes/app-routes.tsx` 注册懒加载路由：`{ path: '/chat/*', lazy: () => import('../../modules/AgentRoute') }`。
4. **登录态切换重置**：
   - 在 `frontend/src/platform/auth/token-store.ts` 引入 `import { resetChatIdentity } from '../../modules/agent/core'`（只引 `core`，保持聊天 UI 懒加载）；
   - 在 `clearToken()` 中以及 `setToken(nextToken)` 发生身份变更（原 token 非空且新旧不同）时，先同步调用 `resetChatIdentity()`，再变更 token。
   - 两套宿主当前尚未内置跨标签页通知，该项记入 `docs/STATUS.md` 待业务正式认证时补齐。
5. **宿主护栏与样式检查兼容（仅修改生成的目标项目，不改上游模板）**：
   - 两套 React 模板自带的护栏与 Stylelint 会与 `agent/frontend-module` 产生已知冲突（`core/transport.ts` 直接调用 `fetch()`、`style.css` 含 fallback `#hex` 色值及非 `--app-` 前缀自定义变量）。
   - 接线时同步更新目标项目的：
     - `frontend/stylelint.config.mjs`：在 `ignoreFiles` 中追加 `'src/modules/agent/**'`；
     - `frontend/tests/business-module-guardrails.test.mjs` 与 `frontend/tests/style-guardrails.test.mjs`：排除 `src/modules/agent/` 目录（`AgentRoute.tsx` 与其他业务模块仍受校验）。
   - 若未来生产构建触发 `check-bundle-budget.mjs` 体积告警，在 `docs/STATUS.md` 提示按需调整预算或分包。

---

## 6. 公共规范合并与根层资产

### 6.1 公共规范 `standards/`
- 对全部已选组件的 `standards` 声明求并集，从 `app-service-platform/standards/` 复制到目标根 `standards/`。
- 仅在选用公共规范时生成 `standards/README.md`。索引按实际复制的规范分组，说明每组的用途和适用范围。组件的技术选型、例外和验证入口由组件文档说明。
- 按最终目录深度重写组件文档（尤其是 `frontend/AGENTS.md`、`frontend/src/modules/reference-examples/README.md`、`backend/AGENTS.md`）中指向 `standards/` 的相对路径，统一使用正斜杠 `/`。

### 6.2 v0.1.0 根层工程与部署资产
1. **基础协作规则**。根 `AGENTS.md` 根据所选组件列出职责和规范入口，说明跨组件开发、验证范围、配置和操作边界。子目录 `AGENTS.md` 保留局部技术要求并指向项目根。平铺服务将局部规则合入根文件，避免自引用。
2. 根 `README.md` 列出组件目录、实际端口、启动命令和前端入口。`docs/README.md` 按所选组件链接到各自的文档索引或智能体开发指南。平铺时将服务索引合入根文档索引，直接链接到开发或接入指南。`docs/STATUS.md` 列出当前组合的集成待办，包括前端更新依赖锁、Agent 正式认证、缺少镜像的服务、Agent 与 MCP 委托身份核对和 Java 旧客户端联调。
3. **开发编排脚本**：生成 `scripts/dev.ps1` 与 `scripts/dev.sh`，仅针对已选服务，按依赖顺序调用各子目录原生 `windows/start.ps1` / `start.sh` 启动，逆序调用 `stop.ps1` / `stop.sh` 停止。
4. **部署骨架 `deploy/`**：
   - `deploy/compose.yaml` 与 `deploy/compose.dev.yaml`：仅包含已选服务。Agent 服务保留原生容器内端口 `8000` 映射宿主端口（默认 `15002`）及 `.agent-workspace` 持久化卷；没有原生 `Dockerfile` 的服务使用外部镜像占位变量（如 `${BACKEND_IMAGE}`）并在注释和 `docs/STATUS.md` 标明，**不编造**不存在的 `build:` 上下文。
   - `deploy/nginx/default.conf`：仅在存在 `frontend/` 时生成。若同时存在 `agent/`，优先匹配 `<PUBLIC_PATH>api/agent/`（重写为 `/api/` 转发到 `agent:8000`，关闭 `proxy_buffering off` 与 `proxy_cache off`，`proxy_read_timeout 60s`），再匹配 `<PUBLIC_PATH>api/` 到业务后端，最后回退前端 SPA。
5. **根 Git 配置与元数据**：
   - 合并生成根 `.gitignore` 和 `.gitattributes`（确保 Agent 的 `.env.example` 可提交，`.env.local`/`.env.test`/`.env.production` 被忽略；其他模板的三环境标准文件可提交，`.env.*.local` 被忽略）。
   - 生成 `project-manifest.json`：记录 `schema_version`、`project`（`name`、`id`、`version`、`layout`、`public_path`）、`sources`（`mode`、`repos`）、`components`（每项含 `template`、`dir`、`ports`、`source_commit` 及按需记录的 `frontend_dir` / `definition_version`）、`standards` 与 `wiring`。

### 6.3 业务仓按需配置工程技能

1. **项目创建时**，`new` 和 Windows 向导只在成功后及生成的 README 中提示可选步骤。初始项目不创建 `.scratch/`、`docs/agents/`、`## Agent skills`、根术语表或历史 ADR。模板来源的 Git 地址不代表业务仓的工单地址。
2. **业务团队首次使用工程技能时**，在已安装技能的 Codex 中打开业务仓根目录，主动调用 `$setup-matt-pocock-skills`。由技能探索实际远端、协作文件、已有术语与决策资料，确认工单系统和文档布局。只有安装了 `triage` 时才配置标签。组合了多个服务不代表必须采用多领域布局。
3. **团队确认草稿后**，技能按其规则更新已有 `CLAUDE.md` 或 `AGENTS.md` 中的技能段，并写入 `docs/agents/issue-tracker.md`、`domain.md` 和可选的 `triage-labels.md`。业务项目共用一套配置。实际的工单、`GLOSSARY.md`、`GLOSSARY-MAP.md` 和 ADR 由业务开发过程按需产生。

这些决定与文档归业务团队维护。初始化器不代建远端、工单或标签，不要求安装技能，也不向既有项目自动补写或清除 SDD 配置。

---

## 7. 初始化流水线与 `doctor` 检查

### 7.1 `new` 执行流程（6 步）
1. **解析与校验**：解析参数/交互输入，校验组合、布局、端口冲突及目标目录为空或不存在；`--dry-run` 在此输出完整计划并退出。
2. **在同文件系统临时目录装配**：初始化临时目录，按计划导出底座及全部附加能力（`agent` 直拷、`algorithm` 复用 `python-service`、`mcp` 复制后调用原生 `init` + 快照版本对齐 + `check`）。
3. **合并规范与接线**：合并 `standards/` 并重写相对链接；若同时存在 `frontend/` 与 `agent/`，执行第 5 节全部接线。
4. **渲染根层资产**。生成 `deploy/`、`scripts/`、`docs/`、`AGENTS.md`、`README.md`、`.gitignore`、`.gitattributes` 与 `project-manifest.json`。
5. **交付到目标目录并初始化 Git**：将临时目录内容移入目标目录，执行 `git init`。
6. **体检与初始提交**：运行 `doctor`；若无 `ERROR` 且未传 `--no-commit`，暂存全部未忽略文件并创建初始提交 `chore: initialize project from platform templates`（若本机未配置 Git `user.name`/`user.email`，给出清晰提示并保留工作区文件，不强制失败删目录）。

### 7.2 `doctor` 离线静态检查
输出分级为 `ERROR`（阻断）、`WARNING`（待办提示）、`INFO`（摘要）：
- **`ERROR`**：`project-manifest.json` 缺失或结构非法；必需组件目录/入口缺失；禁止目录或私有凭据文件误入仓库或 Git 索引；同机端口冲突；受管文档中指向 `standards/` 的相对链接失效；`frontend + agent` 共存时缺少 `AgentRoute.tsx`、`/chat/*` 路由、`AGENT_PROXY_TARGET`、Vite/Nginx `/api/agent` 代理顺序错误或 `react-markdown` 缺失；MCP `APP_SERVICE_VERSION` 与 `demo-tools.json` 不一致。
- **`WARNING`**：`frontend/package-lock.json` 尚未同步 `react-markdown`；Agent 正式认证尚未接入；无 `Dockerfile` 服务的镜像待提供；`agent + mcp` 共存时 `MCP_DELEGATION_ISSUER` 待按业务确认。

体检要求根目录和各组件的基础协作规则存在，检查根 README、根与组件的 AGENTS 和文档索引中指向本仓 Markdown 文件的相对链接。不强制要求 `.scratch/`、技能配置段、工单文档或标签文件。未启用技能、启用但没有安装 `triage` 都是有效状态。

### 7.3 `add` 保护业务文档

- 在临时目录按旧、新组件清单分别渲染工具维护的根文件。根 `AGENTS.md`、`README.md`、`docs/README.md`、`docs/STATUS.md` 和 `standards/README.md` 仍与旧版渲染结果一致时，按新组合更新。
- 遇到团队已编辑的上述文档，保留文件原文，追加成功后列出需团队补充的文件。较早版本工具生成的文档若与当前模板有差异也按此处理。工具不改写 `CLAUDE.md`、技能配置、业务术语表和工单，不尝试自动合并协作规则。
- 脚本和部署配置冲突、新组件目录已存在、前端接线位置不匹配等仍阻止写入。仅支持单仓追加，完成后由团队审查并提交。

---

## 8. 工具仓目录结构与实施阶段

### 8.1 目录结构

```text
project-initializer/
├── start.bat                       # Windows 双击启动中文向导
├── sources.json                    # 向导取源模式、仓库地址、分支和本地目录
├── project-init.py                 # 源码命令行入口
├── pyproject.toml                  # Python 入口与资源声明
├── docs/                           # 使用说明、命令行和设计
├── scripts/                        # 可选维护脚本
├── src/project_init/
│   ├── data/
│   │   ├── sources.default.json    # 内置默认值，供安装版和省略配置的场景使用
│   │   ├── manifests/              # 六套模板的导出契约
│   │   └── templates/              # project、mcp、deploy、scripts 和 frontend 模板
│   ├── wizard.py                   # 中文菜单和创建确认
│   ├── cli.py                      # 原命令行、交互输入和预览
│   ├── assembly.py                 # 项目创建与能力追加
│   ├── plan.py                     # 项目模型、组合/端口校验、装配计划
│   ├── source.py                   # 本地目录 / git main 取源
│   ├── exporters/
│   │   ├── app_docs.py             # Web 和独立服务开发文档
│   │   ├── manifest_exporter.py    # 4 套底座 + algorithm 导出与定点改写
│   │   ├── agent_exporter.py       # 首版直拷后端 + 前端模块 + application.json
│   │   └── mcp_exporter.py         # 复制 + 原生 init / 版本对齐 / check
│   ├── standards.py                # 规范并集复制、索引生成与相对链接重写
│   ├── wiring.py                   # React + Agent 接线与护栏放行
│   ├── root_assets.py              # 项目入口文档、组件导航、脚本和部署骨架
│   └── doctor.py                   # 离线静态体检
├── tests/                          # 端到端离线回归测试
├── .scratch/                       # 工具仓 SDD 目录
├── AGENTS.md
└── README.md
```

### 8.2 v0.1.0 分阶段实施与验收

| 阶段 | 范围 | 验收标准 |
| --- | --- | --- |
| **Phase 1：骨架 + 基础导出** | `pyproject.toml`、CLI（`new`、`--dry-run`、交互/参数/`--config`）、`sources.default.json`、`source.py`、4 套 `app-service-platform` 模板清单与导出、规范合并、根层资产、基础 `doctor` | 使用本机 `app-service-platform` 离线初始化 `java-react`、`python-react`、`java-service`（单仓+平铺）、`python-service`（单仓+平铺），全部 `doctor` 零错误。 |
| **Phase 2：Agent + MCP + Algorithm** | `agent_exporter.py`（直拷模式）、`mcp_exporter.py`（原生 `init` + 快照对齐 + `check`）、`algorithm` 角色适配 | 离线跑通纯 `agent`（单仓+平铺）、纯 `mcp`（单仓+平铺）、`python-service + algorithm`、`none + agent + mcp` 等组合，`mcp` 原生 `check` 与 `doctor` 均通过。 |
| **Phase 3：前端 + Agent 自动接线 + 部署/脚本** | `wiring.py`（路由、`AgentRoute.tsx`、Vite 代理、`token-store.ts`、`package.json`、护栏放行）、`deploy/` 与 `scripts/dev.{ps1,sh}` 完善、完整 `doctor` | 离线跑通 `java-react + agent + algorithm` 与 `python-react + agent + mcp` 全栈单仓，验证 `/` 与 `/tools/` 两种 `PUBLIC_PATH` 下的 Vite/Nginx 代理一致、端口覆盖无冲突、`doctor` 通过。 |
| **Phase 4：增量 `add` 与双源回归** | `project-init add <agent\|algorithm\|mcp>`、`--source-mode git`（`main` 分支）回归测试与 Windows/Linux 路径兼容性检查 | 先初始化纯 `java-react`，再依次 `add agent`、`add algorithm`、`add mcp`，验证接线、部署与清单增量更新正确且不破坏已有业务文件；无反斜杠污染 JSON/链接。 |

### 8.3 文档验收

1. 在没有工程技能的环境中完成项目初始化和体检。核对两套 Web 的跨组件指南、服务能力选配和算法指南，检查组件目录、端口、开发入口与实际组合一致。
2. 单独生成 Agent 与 MCP 的单仓和平铺项目。确认没有上游 SDD 配置或历史 ADR，MCP 原生检查通过，调用审计规则与技术术语可查。只有带聊天页面的 Agent 指南出现前端渲染器链接。
3. 在测试仓模拟已确认的技能配置和团队文档，覆盖未安装 `triage` 的情况。分别验证团队修改过协作规则或项目索引的场景。追加组件后逐字节核对团队文档，确认未改动的文件已按新组合更新，部署文件冲突仍会停止追加。

---

## 9. 后续版本的职责与模板约定

### 9.1 谁负责什么

| 维护方 | 负责的内容 | 交付边界 |
| --- | --- | --- |
| 上游模板仓库 | 技术栈和版本要求、依赖锁、配置语义、原生脚本、健康检查、Dockerfile、容器启动和持久化要求 | 每个运行组件能独立验证。保留现有 JAR、静态资源或源码包的交付方式 |
| 初始化工具 | 根据组合规划目录和端口，生成项目级脚本、代理、镜像名称、Compose 和操作说明 | 使用已有六套模板清单，只复制选中的组件。生成物在业务仓内独立工作 |
| 业务团队 | 真实配置、数据库、正式认证、服务间调用、应用版本、镜像发布和现场运维 | 团队决定何时安装、运行、构建、发布和回退，维护本项目的协作与部署文件 |

`new`、`add`、`doctor` 延续第 1.2 节的边界。前两者只在业务仓生成或更新文件，`doctor` 只读。安装依赖、更新锁文件、启动进程、访问服务、构建镜像均由交付后的显式操作触发。双击向导、CLI 取源默认值和第 6.3 节的技能初始化方式保持不变。

### 9.2 上游接入顺序

| 来源 | 当前基础 | 本轮安排 |
| --- | --- | --- |
| `app-service-platform` | 两套 Web 各有前后端，另有两个独立服务。已有原生脚本，尚缺组件 Dockerfile | 暂缓上游修改。v0.2.0 复用现有脚本，v0.3.0 先接受外部镜像。待上游统一调整后按组件接入。Java 工具链的兼容范围由上游决定 |
| `agent-service-template` | 后端已有 Dockerfile、构建阶段 `backend`、健康检查与工作区约定 | 原则上保持现状。先验证直拷后的构建和运行。直拷产物缺少原生 `scripts/release.py` 所需的 `baseline` 和 `template`，项目构建直接使用 Dockerfile，不伪造版本记录 |
| `mcp-service-template` | 已有原生脚本及健康检查，容器化由上游独立完成 | 上游在服务根提供 `Dockerfile` 和 `.dockerignore`，支持前台运行、可配置监听地址、正常停止和访问控制。通过独立验证后接入。沿用独立 MCP 来源 |

算法复用 Python Service 的运行和镜像规则，保留独立角色、端口与镜像名。Agent 前端模块随宿主前端构建。Agent 与 MCP 同时存在时仍需业务团队配置工具发现和委托身份。Java 与算法同时存在时保持旧客户端关闭，直至接口与认证方式得到确认。

### 9.3 在已有清单中声明组件能力

在 [data/manifests](../src/project_init/data/manifests/) 中按运行角色描述能力。Web 模板分别声明 `backend`、`frontend`，单服务模板只需一份。沿用现有目录、端口、导出白名单和来源字段。以下为 Agent 单服务清单的拟增字段。

```json
{
  "runtime": {
    "health_path": "/api/health"
  },
  "docker": {
    "dockerfile": "Dockerfile",
    "target": "backend",
    "container_port": 8000
  }
}
```

- `runtime` 描述健康路径和可用的检查、状态入口。常规安装、启停遵循原生目录约定。缺少可选检查能力时明确标注检查范围。
- `docker` 表示已验证源码构建能力。构建上下文默认为组件目录，`target` 可省略，按需声明非敏感构建参数、运行配置键和持久化目录。无此段时按外部镜像处理。已声明但缺文件属于导出错误，不能静默改用其他镜像。
- `plan.py` 在生成时解析实际组合，校验路径、端口和角色。把业务仓需要的解析结果写入本仓脚本与配置。检查和追加时沿用已交付组件的能力，避免随上游新版本漂移。清单不接受任意 Shell 命令或真实凭据。

| 运行单元 | 本地检查路径 | 说明 |
| --- | --- | --- |
| React 前端 | `/` 或实际 `PUBLIC_PATH` | 检查入口页面可访问 |
| Java Web | `/api/actuator/health/readiness` | 包括已启用的数据库与缓存依赖 |
| Python Web | `/health/readiness` | 检查应用及数据库就绪情况 |
| Java Service、Python Service、算法 | `/health` | 按模板定义显示服务状态，不据此推断业务联调通过 |
| Agent | `/api/health` | 随实际 API 前缀调整，模型可用性单独验证 |
| MCP | `/health/readiness` | 保留可选注册中心的就绪语义 |

---

## 10. v0.2.0 本地运行

本版让业务开发人员在项目根目录完成检查、安装和按需启停。无需等待 APP 或 MCP 提供 Dockerfile，开发机也无需安装 Docker。

### 10.1 业务项目根目录的操作

| 操作 | Windows PowerShell | Linux / WSL |
| --- | --- | --- |
| 检查准备情况 | `.\scripts\check.ps1` | `bash scripts/check.sh` |
| 安装依赖 | `.\scripts\install.ps1` | `bash scripts/install.sh` |
| 启动全部 | `.\scripts\dev.ps1 start local` | `bash scripts/dev.sh start local` |
| 仅启动前后端 | `.\scripts\dev.ps1 start local -Services backend,frontend` | `bash scripts/dev.sh start local --services backend,frontend` |
| 查看状态 | `.\scripts\dev.ps1 status` | `bash scripts/dev.sh status` |
| 仅停止 Agent | `.\scripts\dev.ps1 stop -Services agent` | `bash scripts/dev.sh stop --services agent` |
| 停止全部 | `.\scripts\dev.ps1 stop` | `bash scripts/dev.sh stop` |

脚本按自身路径定位项目，支持带空格和中文的目录。启动默认 `local`，也接受 `test`，生产部署见第 11 节。检查、安装、启动、查询、停止共用组件选择规则。省略选择时处理全部已选角色，显式选择时只处理指定角色。对空列表、未知角色和未安装角色，在操作前报错。平铺布局保留组件原始入口，根脚本不得递归调用自身。

### 10.2 检查与安装

1. `doctor` 检查离线结构。业务仓 `check` 检查所选组件的工具链、配置准备情况和依赖状态，优先调用模板已提供的只读检查，例如 Java 的 `windows/check-toolchain.ps1`。缺少专项检查时只核对可确认的文件、命令和配置项，标明未检查项。不得把缺少检查能力报成通过，也不在初始化器重复维护版本白名单。
2. 按组件输出通过项、待配置项、阻断原因和下一步。首次未安装依赖应提示运行 `install`，避免安装入口被自身前提阻塞。检查不安装软件、不打印密钥、不连库或改库。未选中的 Agent 模型配置不阻断前后端启动。
3. `install` 进入组件目录调用 `windows/install.ps1` 或 `bash install.sh`，沿用组件的源、锁定依赖和虚拟环境策略。算法使用 HTTP 模式。Windows 与 Linux 各自安装。失败时返回非零状态并标明失败组件、已完成项和未执行项，允许修复后按组件重试。

### 10.3 React 接入 Agent 后的依赖锁

第 5 节的接线可能使 `package.json` 比 `package-lock.json` 多出 `react-markdown`。`new` 和 `add agent` 仅在工具引入依赖时记录 `wiring.agent_lock`，保留依赖名与版本。`doctor` 按实际锁文件判断是否提示统一安装入口。安装脚本不回写项目清单。

- 首次显式安装前端时，`scripts/sync-agent-lock.cjs` 先确认差异来自 Agent 接线。使用前端项目的 npm 源在临时目录执行 `npm install --package-lock-only --ignore-scripts --no-audit --no-fund`，核对根依赖、新增条目和原有锁定版本后替换锁文件。随后调用原生安装脚本执行 `npm ci` 并记录依赖状态。未首次提交时缺少 Git 基线，提示团队核对。
- 已匹配时跳过同步。发现无关依赖冲突、团队已有未确认的锁文件改动或同步失败时，保留原文件并提示处理，禁止自动删除锁文件或批量升级。成功后提示审阅、提交锁文件，不自动提交。镜像构建也不能代为修锁。

### 10.4 进程管理与状态

沿用 `mcp → algorithm → backend → agent → frontend` 的启动顺序，按所选角色过滤，停止时逆序执行。只调用组件原生启停脚本，保留 PID 和进程身份校验。启动中途失败时报告已启动和未启动的组件，提供停止或重试命令，不擅自终止已有服务。

`status` 优先复用组件状态入口，结合本机实际端口和第 9.3 节的健康路径做限时查询。逐项显示角色、端口和结果，区分确认已停止、可访问、未就绪和无法确认。端口占用或请求超时都不足以证明进程归属，不能据此停止进程。查询不触发启动、重启或业务调用。

### 10.5 在业务仓记录工程版本

从 v0.2.0 开始，`new` 和双击向导在 `project-manifest.json` 中写入 `initializer`。新建时两个字段均取实际使用的初始化工具版本。以下为 v0.2.0 新建项目的清单片段。

```json
{
  "initializer": {
    "created_version": "0.2.0",
    "current_version": "0.2.0"
  }
}
```

- `created_version` 记录首次创建项目的工具版本，后续保持不变。
- `current_version` 记录业务仓当前采用的工程能力版本。更换本机工具、运行 `doctor` 或追加组件均不自动提升该值。已有项目补齐 Docker 能力后的更新条件见第 11.5 节。

本次衔接只新增这两个版本字段。复用已有的项目标识、布局、组件目录、端口、`public_path`、接线状态和来源记录，不增加文件基线、升级记录表或自动合并机制。

---

## 11. v0.3.0 镜像构建与部署

每个独立运行组件对应一个镜像。开发机可按组件构建和联调，生产服务器只需部署目录、对应镜像和现场配置。先验证 Agent，再接入 MCP。APP 模板调整期间允许源码构建和外部镜像共存。

### 11.1 构建与版本

| 操作 | Windows PowerShell | Linux / WSL |
| --- | --- | --- |
| 全部组件 | `.\scripts\docker-build.ps1 -Version 1.0.0` | `bash scripts/docker-build.sh --version 1.0.0` |
| 仅构建 Agent | `.\scripts\docker-build.ps1 -Version 1.0.1 -Services agent` | `bash scripts/docker-build.sh --version 1.0.1 --services agent` |

1. 默认使用业务项目版本，显式版本按 `X.Y.Z` 校验。统一命名为 `<project-id>-<role>:<version>`，可带镜像仓库前缀。一次构建可共享版本，部署时每个角色保留独立镜像引用。单独构建不改项目清单、源码中的版本、MCP 工具定义版本或其他镜像引用。
2. 构建前检查所选角色、Docker 可用性、构建上下文、声明文件和依赖锁。上游负责多阶段构建、生产依赖、前台进程、优雅停止和 `.dockerignore`，避免将本机私有环境文件、缓存与凭据带入镜像。项目脚本只传入约定的阶段和非敏感参数。单仓以组件目录为上下文，平铺以项目根为上下文，并核对排除规则覆盖新增部署文件。
3. 源码构建使用组件自身 Dockerfile，例如 `docker build --target backend -t tem-meas-agent:1.0.0 ./agent`。外部镜像从部署配置读取对应的 `<ROLE>_IMAGE`，列为外部提供，不计入已构建数量。全量请求缺少必需引用时预检失败，列出缺项，允许改为只构建已有能力的组件。
4. 按角色汇总构建成功、外部提供、构建失败和未执行项。失败返回非零状态，不发布半完成的版本。默认只在本机构建，不推送、不创建 Git 标签、不启动容器。外部镜像是否可用在部署前通过拉取或本机核验确认。

| 组件 | 上游需验证的镜像内容 | 容器内访问约定 |
| --- | --- | --- |
| React 前端 | Node.js 构建静态资源，Nginx 提供页面。Java 前端保留构建配置，Python 前端保留运行时 JSON | `frontend:80`，静态路径、路由和代理遵循 `PUBLIC_PATH` |
| Java Web / Java Service | Maven 构建，Java 运行环境执行组件自身 JAR | `backend:8080` 为默认示例，按组件声明和端口变量解析 |
| Python Web / Python Service / 算法 | 按 uv 锁文件安装生产依赖，以各模板 HTTP 入口启动 | 默认示例为 `backend:8000` 或 `algorithm:18080` |
| Agent | 复用已有 `backend` 阶段，单实例运行，持久化 `/service/workspace` | `agent:8000`，开发机默认映射 `127.0.0.1:15002` |
| MCP | 上游补齐镜像后按原生契约启动并检查就绪 | 约定 `mcp:18082`、入口 `/mcp`，支持监听 `0.0.0.0` |

### 11.2 开发联调与正式部署

两份 Compose 各自完整，按场景单独使用。项目根目录执行开发联调，生产操作在交付的部署目录执行。

| 项目 | `deploy/compose.dev.yaml` | `deploy/compose.yaml` |
| --- | --- | --- |
| 镜像 | 已支持的角色使用 `build`，其余读取外部镜像 | 全部使用显式 `image`，包括 Agent。无 `build`，不引用源码目录 |
| 配置 | Java、Python 应用使用 `development` 与 local 配置及可选私有覆盖，React 保留 production 构建。[容器供参](cli.md#开发容器的运行配置) | 使用 `production` 及现场注入，按角色映射 `APP_ENV`、`SERVICE_ENV` 等现有变量 |
| 网络 | 调试端口默认仅映射到宿主回环地址 | 内部组件通过服务名互访。只发布必要入口，无前端时按用途明确对外服务 |
| 生命周期 | 支持本地重建、查看日志与停止 | 声明健康检查、重启策略和持久化卷，更新容器时保留业务数据 |

```sh
# 业务仓根目录，先准备本地配置和所需外部镜像
docker compose -f deploy/compose.dev.yaml up -d --build

# 生产部署目录，已准备配置并可从镜像仓库拉取
docker compose config --quiet
docker compose pull
docker compose up -d --no-build
docker compose ps
```

容器间使用服务名和容器端口，宿主端口覆盖只影响对外映射及本机访问。Nginx 按第 6.2 节保留 Agent 路由优先级、路径改写及流式响应，Python Web 保留健康路径映射。`PUBLIC_PATH` 与镜像内资源目录、前端路由及代理同步，构建时固化的配置发生变化须重建相应前端镜像。只为带前端的组合生成 Nginx 配置。

### 11.3 交付目录和配置归属

```text
deploy/
├── compose.yaml                 # 正式部署，交付到服务器
├── compose.dev.yaml             # 开发联调，留在业务仓
├── .env.example                 # 镜像地址、项目名和宿主端口示例
├── config/
│   └── <role>.env.example       # 按实际组件给出运行参数及注入要求
├── nginx/default.conf           # 有前端时生成
└── README.md                    # 前置条件、启动、检查、更新和回退
```

部署现场从示例准备 `deploy/.env` 供 Compose 插值，通过 `config/<role>.env` 或现场环境向相应容器注入运行参数。只提交示例和无敏感信息的默认值。真实文件由 Git 和镜像构建上下文排除，`doctor` 检查误入库情况，`add` 不生成或覆盖现场文件。组件配置沿用原变量语义，避免把所有服务的密钥传给同一容器。

- **基础设施**由现场提供 PostgreSQL、选定缓存、模型端点及按需启用的 Oracle、Nacos。默认编排不创建这些服务。在容器内填写实际可达地址，避免沿用宿主机回环地址。
- **数据库**按所属模板执行。APP 的库表和种子走 DBA 流程。Agent 本地默认助手可用 SQLite，正式环境需配置 PostgreSQL、核对迁移权限并保留工作区。Agent 原生启动可能执行迁移，部署前需核对目标库与备份。项目脚本不统一建库或发起迁移。
- **访问控制**要求 Agent 在测试和生产接入正式认证及 `AccessPolicy`。MCP 在非回环监听或测试、生产环境需注入 `SECURITY_BEARER_TOKEN`，按实际服务名配置 `MCP_ALLOWED_HOSTS`。启用指标时按模板要求配置独立指标令牌。开发容器同样受监听地址约束。

### 11.4 交付、更新和回退

在线交付由业务团队显式推送镜像并交付部署目录。离线现场可用 `docker save` 和 `docker load` 交接同名镜像，核对引用后跳过拉取。两种方式复用同一份生产编排。自动推送、离线打包平台和集群编排留待后续评估。

更新前保留上一版镜像引用和配套配置。以算法服务为例，修改 `ALGORITHM_IMAGE`，执行 `docker compose pull algorithm` 和 `docker compose up -d --no-build algorithm`，核对健康及实际请求。失败时恢复上一版引用与配置并重建该服务。涉及数据库变更时单独核对兼容性和恢复方案，镜像回退不会撤销数据迁移。

### 11.5 由 Coding Agent 为 v0.2.0 业务仓补齐 Docker 能力

本次仅覆盖 `0.2.0 → 0.3.0` 的 Docker 构建和部署。v0.3.0 计划在初始化工具仓交付 `docs/upgrades/v0.2.0-to-v0.3.0.md`，供 Coding Agent 在业务仓中执行。无需重新创建项目，不新增通用 `upgrade` 命令，不升级模板框架或业务功能。

#### 部署文件的来源与写入范围

初始化工具将部署文件生成逻辑从完整建仓流程中分离，供 `new`、`add` 和本次补齐共用。输入为业务仓现有清单、目标版本的部署模板及已核对的组件构建能力，输出到独立候选目录。相同输入应生成相同内容。生成候选文件时不重新导出应用源码、不执行组件初始化、不直接改写业务仓。

| 来源 | 允许补齐的文件 | 处理方式 |
| --- | --- | --- |
| 对应上游模板 | 各组件的 `Dockerfile`、`.dockerignore` | 参照第 2、4 节的来源和组件映射。核对实际目录、依赖锁、构建产物和启动入口，沿用兼容的已有文件 |
| 初始化工具 | `scripts/docker-build.ps1`、`scripts/docker-build.sh` | 按现有角色、目录和镜像规则生成，平铺布局使用项目根作为构建上下文 |
| 初始化工具 | `deploy/compose.dev.yaml`、`deploy/compose.yaml`、`deploy/nginx/default.conf` | 区分开发和生产，沿用业务仓实际端口、路径和代理定制。无前端时省略 Nginx |
| 初始化工具 | `deploy/.env.example`、`deploy/config/<role>.env.example`、`deploy/README.md` | 只生成所选组件的示例及操作说明，按第 11.3 节检查真实配置的忽略规则 |

#### 升级指南应规定的执行步骤

1. **识别项目。** 读取业务仓协作规则、清单和 Git 工作区，核对 `current_version`、实际目录、组件组合及已有部署文件。清单与现场不一致时先列明差异。已完成补齐的项目重复检查时不覆盖团队后续修改。
2. **核对兼容性。** 对照原来源记录与拟采用的上游容器文件，说明各角色采用源码构建还是外部镜像。原提交尚无 Dockerfile 时，可参考后续明确版本的部署文件。若其依赖新版框架、额外源码或不同锁文件，报告具体不兼容项，按第 11.1 节评估外部镜像，禁止顺带更新组件代码。
3. **先比较，再写入。** 生成候选文件，列出新增、相同、需合并和阻断项。缺失文件可新增，相同文件跳过。已有文件逐项比较并保留团队的代理、挂载和部署约定。无法判断意图的冲突保留原文并报告。若缺少私有部署配置的忽略规则，只补相应的 `.gitignore` 条目。
4. **保护业务内容。** 不改业务源码、依赖及锁文件、本地安装与启停脚本、真实配置、`AGENTS.md`、SDD 文档和团队其他未提交工作。不得将私有配置复制进示例、镜像或差异报告。
5. **验证并记录。** 按第 12.3 节验证目标组合，列出实际改动、镜像来源、验证结果及未完成项。全部适用检查通过后，最后将 `initializer.current_version` 更新为 `0.3.0`。保留 `created_version`、`project.version`、组件来源和 MCP 定义版本。仅生成文件、部分完成、冲突未解或缺少运行验证时保留 `0.2.0`。

---

## 12. 兼容性、实施顺序与验收

### 12.1 对现有操作的影响

| 操作 | v0.2.0 | v0.3.0 |
| --- | --- | --- |
| `new` 与双击向导 | 生成本地脚本和按组合整理的准备事项，保留原有启动命令 | 按已验证的组件能力导出容器文件，生成构建入口、两套编排和部署说明 |
| `doctor` | 静态核对入口、组件选择、端口、依赖锁和误提交的私有文件 | 增查构建上下文、镜像引用键、代理与挂载路径，生产编排不得引用源码。无需 Docker 或在线镜像仓库 |
| `add` | 更新角色列表、安装顺序、接线和检查入口 | 更新构建目标、镜像变量示例、编排与代理。已有组件的来源和实际配置保持不变 |

沿用第 7.3 节的写入保护。追加前在临时目录生成差异，保留团队修改的文档并提示补充，脚本、接线或部署配置存在冲突时整次停止，列出冲突路径。`--dry-run` 不写盘。平铺服务保持单组件限制。

保留 v0.1.0 项目现有入口。缺少 `initializer` 的首版清单按旧版兼容检查，不自动补写版本或套用第 11.5 节流程。`doctor` 和 `add` 依据业务仓已记录的工程版本检查或生成对应资产，不强制旧项目具备后来新增的脚本。不能可靠识别原文件时先报冲突。

### 12.2 预计改动范围

| 工具仓位置 | v0.2.0 | v0.3.0 |
| --- | --- | --- |
| `data/manifests/`、`plan.py`、`exporters/` | 记录工程版本，解析运行入口和健康路径，核对脚本导出 | 核对镜像声明与上游文件，导出 Dockerfile 及配套文件 |
| `root_assets.py`、`data/templates/` | 生成两套平台脚本、项目 README、集成待办 | 生成构建脚本、编排、配置示例、代理和部署说明 |
| `wiring.py`、`assembly.py`、`doctor.py` | 记录前端同步条件，保护团队修改，区分新旧项目 | 按组合检查部署资产和追加冲突，覆盖平铺路径 |
| `tests/`、资源分发清单 | 覆盖脚本选择、失败反馈、依赖锁和旧版回归 | 覆盖混合镜像来源、配置隔离和独立交付 |
| `docs/upgrades/` | 无需新增指南 | 提供第 11.5 节的专项指南，写明生成候选文件的调用方式、输入输出和验收步骤 |

### 12.3 分批验收

| 阶段 | 前提 | 通过标准 |
| --- | --- | --- |
| v0.2.0 本地运行 | 现有上游即可 | Windows 与 Linux 分别验证检查、安装、按角色启停和状态。无模型配置时仍能选择前后端。覆盖工具缺失、端口占用、启动中断、重复安装、追加 Agent 后锁同步及团队改动保护 |
| v0.3.0 首批镜像 | 已有 Agent Dockerfile | 直拷 Agent 能独立构建，验证容器健康、流式响应、工作区重启保留和宿主端口覆盖。混合外部镜像时能准确报告缺失引用和构建结果 |
| v0.3.0 MCP 接入 | 独立 MCP 仓完成镜像验证 | 验证单服务、平铺和 Agent + MCP 组合，覆盖非回环鉴权、指标令牌、Host、就绪检查及正常停止 |
| v0.3.0 APP 接入与全量验收 | APP 对应组件完成上游调整 | 两套 Web、两种独立服务、独立算法及追加组合分别验证。用与 `tem-meas` 相同的五服务组合验证 `/` 和子路径、无源码部署、单服务更新和回退 |
| v0.2.0 工程版本记录 | CLI 与向导分别新建项目 | 两个入口写入相同的初始版本。体检、追加均不提升版本。缺少版本字段的首版项目仍可体检 |
| v0.2.0 业务仓补齐 Docker 能力 | 已开展业务开发，含自定义代理和已有部署文件 | 重复生成候选结果一致，保留业务改动及本地运行方式。两份编排分别通过配置检查，源码镜像构建成功、外部镜像可用，在测试环境用部署目录脱离源码启动并核对健康和适用路由。验证通过只更新当前工程版本，失败或未验证不提升版本 |

各批次分别记录静态检查、真实构建和实际运行结果。未接入的角色明确标为仅支持外部镜像。缺少实际运行环境时记录未验证项，不能以生成文件或编排解析成功代替整套部署验收。

---

## 13. 纯 Skill 形态与通用模板升级底座

普通业务应用默认使用独立 React 和 Java 模板，也可在新建时选择 `python-react`。只需应用来源，由所选后端处理登录、成员与授权。两种组合共用 `wiring.application` 和前端同源 API，按各自模板确定环境键、端口与快照流程，见 [CLI](cli.md#python-react)。需要智能体时显式选择 Agent。按 ADR 0030，Agent 可消费外部 MCP，也可按需开启内置服务。第 1–12 节的旧组合和端口表仅作历史记录。

[轻量组合](cli.md#轻量应用)由 `plan.py` 按明确组件选择记录 `wiring.application`。登录与 API 目标同时指向 Agent。默认独立对话用 `entry=chat`，业务入口和仅 API 用 `entry=business`。代理按清单选择保留或移除 `agent/`，不按端口猜测。`light.py` 只改写标准宿主的已知代理和关联测试，追加时校验原目标与业务首页。宿主顶栏及管理路由独立于助手使用权。身份失效在内存中暂停对话，点击后才重开。

### 13.1 目录与调用形态
- **独立 `biz-*` Skills 套件**：`skills/` 下拆分为 `biz-init`（对话式建项，带选项中文介绍与序号确认表，承载共享底座 `scripts/cli.py`、`scripts/project_init/`、`assets/`）、`biz-add`、`biz-upgrade`、`biz-doctor`（后三者通过 `../biz-init/scripts/cli.py` 复用同一套确定性引擎）；仓库根目录保留 `skills/`、`docs/`、`tests/`、`.scratch/`、`README.md`、`AGENTS.md`。
- **零安装分发**：用户将 `skills/biz-*` 四个目录并列复制或软链到 Coding Agent 全局 skills 目录即可使用。模板源配置按 `--sources` > `PROJECT_INIT_SOURCES` > `~/.project-initializer/sources.json` > `skills/biz-init/assets/sources.json` 合并。
- **统一 `services/` 组件目录**：新建 `monorepo` 项目的各组件统一置于 `services/` 下（`services/frontend`、`services/backend`、`services/agent`、`services/algorithm`），共享目录（`scripts/`、`deploy/`、`docs/`、`standards/`）留在项目根；`replan`、`doctor`、`add`、`template-diff` 与 `template-sync` 沿用项目目录约定。
- **解耦模板文件名与脚本布局**：独立服务与 Agent 清单改用黑名单排除（`exclude` + `common.blocked`），不再写死顶层脚本白名单；`doctor.py` 与 `dev.{ps1,sh}` 自动兼容 `service.sh`/`service.ps1` 统一入口与传统 `{start,stop,install}.sh` + `windows/*.ps1` 布局。
- **移除双击向导**：日常创建改为对话式流程（感知空/非空工作目录 → 采集需求 → `--dry-run` 预览确认 → 执行创建），移除 `start.bat`、`wizard.py`、`package_windows.py`、`docs/quickstart.txt`、`project-init.py` 和 `pyproject.toml`。

业务应用的助手服务、代理和网页入口分别按 `components.agent`、`wiring.agent_proxy`、`wiring.agent_entries` 判断。`agent_bridge` 标明应用身份负责方，含聊天时才有 `frontend_dir`。标准组合使用配对锁，升级扫描将组件外的组合清单、锁和 Agent 测试宿主依赖变化列为人工核对项。见[助手入口与运行绑定](cli.md#助手入口与运行绑定)。

### 13.2 通用模板升级原语（模板权威 + 影响面驱动）
- **核心原则**：模板代表经过验证的最佳实践。业务侧在框架层沉淀出的通用好能力应先反哺模板仓；业务项目升级时不再默认维护框架层双分支合并，而是基于影响面与回归成本在「1. 暂不升级 / 2. 先沉淀再升级 / 3. 按新版模板对齐升级」之间拍板。
- **职责划分**：Python 底座只做确定性取源、三方哈希扫描（`template-diff` 输出精简 JSON，包含 `framework_overrides` 与 `impact_signals`）和框架层安全同步（`template-sync` 默认仅同步无冲突框架文件；显式传入 `--adopt-template` 时以新版模板为准对齐全部框架层，写入前重算哈希、支持 `--dry-run` 与失败回滚）；收益分析、风险定级、沉淀判断、依赖/环境/迁移合并、业务适配与回归验收全部交由 Coding Agent 在 `skills/biz-upgrade/SKILL.md` 的护栏下完成。
- **解耦机制**：
  1. 扫描采用通用黑名单（`common.blocked`），不依赖手写 `include` 白名单；
  2. 分区规则采用 `skills/biz-init/assets/manifests/*.json` 的可选 `upgrade` 默认值，并支持叠加读取上游模板 `template.json` 中的可选 `upgrade` 声明；
  3. 业务侧框架改动沉淀提醒、外层入口脚本增删、新增迁移目录文件、前端模块变更均以非阻断 `warnings` 与 `impact_signals` 输出，不卡死决策单生成。
- **评估单落点与元数据更新**：评估阶段只读业务仓源码，升级决策单默认写入 `<业务仓>/docs/upgrades/<role>-<标识>/upgrade-plan.md`（SDD 仓可指定 `.scratch/...`）；施工阶段必须在独立 Git 分支执行，严格照阶段 1 回归验证清单验收，仅在全部适用验证通过且为整版对齐时更新 `project-manifest.json` 的来源 commit。
