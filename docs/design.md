# `project-initializer` 首版设计汇总（MVP · 极简落地版）

> 初始化器从本地目录或 Git 分支装配项目，保持上游仓库不变。业务团队接手后维护自己的项目文档和协作规则，按需在业务仓根目录配置工程技能。

---

## 1. 目标与边界

### 1.1 首版目标
业务团队提供项目名、目标目录、应用类型和扩展能力。工具生成独立的业务仓库，包含所选源码、技术规范、开发指南、脚本、部署骨架和 `project-manifest.json`，支持离线检查（`doctor`）和追加能力（`add`）。交付文档回答三个问题：如何配置并启动、在哪里扩展业务、如何验证改动。上游的历史决定与验收记录不作为业务项目的结论。

项目创建和工程技能配置分开进行。初始化器不依赖 Codex，不探测或调用技能。团队可先完成本地开发环境配置，再在业务仓首次使用工程技能前执行一次 `$setup-matt-pocock-skills`，详见第 6.3 节。

### 1.2 执行环境与边界
- **运行环境**：Python 3.11+ 标准库 + Git CLI，**无第三方 Python 依赖**。初始化过程不依赖 Node.js、uv、Maven、Docker 或 Bash。
- **执行边界**：
  - 命令行新建项目默认使用 `--source-mode local`。双击向导默认使用 Git，可在根 `sources.json` 中切换。
  - 可选 `--source-mode git`，从配置的远端仓库 `main` 分支（或指定 `ref`）浅克隆到临时目录后执行相同的离线装配；
  - 初始化阶段只做文件处理、定点文本/JSON 改写、必要的 `git init` / 初始提交，以及 MCP 原生 `scripts/template.py init` / `check`；
  - **禁止**在初始化阶段执行 `npm install`、`uv sync`、`mvn`、启动服务、连接数据库/注册中心或构建 Docker 镜像。

### 1.3 首版明确不做（留待二期）
- **不要求上游打 Git tag，不改动上游仓库**（`app-service-platform`、`mcp-service-template`、`agent-service-template` 首版均保持现状零改动）。
- **暂不接入 `agent-service-template` 原生 `template.py init` / `upgrade` 子树三方合并**（等后续 `agent-service-template` 完成 `--fetch-from` 并发布 `v0.2.0` 标签后，二期再无缝切换，并补充 `upgrade` 命令）。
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

### 6.2 根层工程与部署资产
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

### 8.2 分阶段实施与验收

| 阶段 | 范围 | 验收标准 |
| --- | --- | --- |
| **Phase 1：骨架 + 基础导出** | `pyproject.toml`、CLI（`new`、`--dry-run`、交互/参数/`--config`）、`sources.default.json`、`source.py`、4 套 `app-service-platform` 模板清单与导出、规范合并、根层资产、基础 `doctor` | 使用本机 `app-service-platform` 离线初始化 `java-react`、`python-react`、`java-service`（单仓+平铺）、`python-service`（单仓+平铺），全部 `doctor` 零错误。 |
| **Phase 2：Agent + MCP + Algorithm** | `agent_exporter.py`（直拷模式）、`mcp_exporter.py`（原生 `init` + 快照对齐 + `check`）、`algorithm` 角色适配 | 离线跑通纯 `agent`（单仓+平铺）、纯 `mcp`（单仓+平铺）、`python-service + algorithm`、`none + agent + mcp` 等组合，`mcp` 原生 `check` 与 `doctor` 均通过。 |
| **Phase 3：前端 + Agent 自动接线 + 部署/脚本** | `wiring.py`（路由、`AgentRoute.tsx`、Vite 代理、`token-store.ts`、`package.json`、护栏放行）、`deploy/` 与 `scripts/dev.{ps1,sh}` 完善、完整 `doctor` | 离线跑通 `java-react + agent + algorithm` 与 `python-react + agent + mcp` 全栈单仓，验证 `/` 与 `/tools/` 两种 `PUBLIC_PATH` 下的 Vite/Nginx 代理一致、端口覆盖无冲突、`doctor` 通过。 |
| **Phase 4：增量 `add` 与双源回归** | `project-init add <agent\|algorithm\|mcp>`、`--source-mode git`（`main` 分支）回归测试与 Windows/Linux 路径兼容性检查 | 先初始化纯 `java-react`，再依次 `add agent`、`add algorithm`、`add mcp`，验证接线、部署与清单增量更新正确且不破坏已有业务文件；无反斜杠污染 JSON/链接。 |

> **二期演进预留**：待 `agent-service-template` 完成 `--fetch-from` 并发布正式 `v0.2.0` 标签后，可在 `agent_exporter.py` 增加原生 `template.py init --fetch-from` 模式，并按需扩展 `project-init upgrade agent`、`adopt` 及离线锁文件补丁能力，不影响首版目录结构和 `project-manifest.json` 演进。

### 8.3 文档验收

1. 在没有工程技能的环境中完成项目初始化和体检。核对两套 Web 的跨组件指南、服务能力选配和算法指南，检查组件目录、端口、开发入口与实际组合一致。
2. 单独生成 Agent 与 MCP 的单仓和平铺项目。确认没有上游 SDD 配置或历史 ADR，MCP 原生检查通过，调用审计规则与技术术语可查。只有带聊天页面的 Agent 指南出现前端渲染器链接。
3. 在测试仓模拟已确认的技能配置和团队文档，覆盖未安装 `triage` 的情况。分别验证团队修改过协作规则或项目索引的场景。追加组件后逐字节核对团队文档，确认未改动的文件已按新组合更新，部署文件冲突仍会停止追加。
