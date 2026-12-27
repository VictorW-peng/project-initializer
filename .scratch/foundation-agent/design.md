# 最小设计与复现顺序

[规格](spec.md) · [助手工单](issues/01-agent.md) · [Python 工单](issues/02-python.md) · [复现清单](verification.md)。平台调整派发顺序，先完成 02 独立 Python 普通应用，再另派 01 Java 台账侧栏生成和追加。两张工单在本仓串行实施，共用文件由当期工单负责人独占。上游可并行交付，不在本仓代写接口、用户体系、业务逻辑或依赖锁。

## 实施前只读核查 · 2026-12-27

当前三个内嵌仓均在 `main`。以下是工作树代码和内存调用结果，未生成或运行项目。

- [计划](../../skills/biz-init/scripts/project_init/plan.py)将有前端且选 Agent 直接等同于挂载聊天，`replan` 还会重建旧的单包待同步标记。`project_plan` 下 Java 有 `wiring.application`，Python 虽为 15012 却只有 `agent=false`。应用角色与入口应分别决定。
- 对[真实注册表](../../../app-project-templates/react-frontend-template/src/app/modules/registry.ts)在内存调用 [`_register_agent_module`](../../skills/biz-init/scripts/project_init/wiring.py)，得到 `AppModule[agent]`。原因是整条声明的方括号均被替换。现行模板强加 `/chat` 和导航，`AgentModuleRoute.tsx` 还读取 `getToken()`。现有 [Agent 业务入口](../../../agent-service-template/backend/app/business/agent.py)未装配正式访问策略。
- 测试宿主的 [main.tsx](../../../agent-service-template/test-host/src/main.tsx) 和 [Host.tsx](../../../agent-service-template/test-host/src/Host.tsx) 直接导入同一 `frontend-module/`。将该模块静态和异步导入与[测试宿主](../../../agent-service-template/test-host/package.json)、[React 宿主](../../../app-project-templates/react-frontend-template/package.json)声明交叉核对。除 React、React DOM 外缺 11 个直接运行包，另缺 `@types/katex`、`@types/prismjs`。旧逻辑只补模块未用的 `react-markdown`。核查时应用仓拟供的 `combinations/react-agent/package.json` 尚未交付。包数仅作缺口证据，实施按上游同版清单核对。
- [来源解析](../../skills/biz-init/scripts/project_init/source.py)只取选中组件与规范，追加 Agent 通常不取 app。[追加暂存](../../skills/biz-init/scripts/project_init/assembly.py)缺前端锁和应用后端接线文件。单改注册表无法更新成对资产。两端根安装脚本仍按服务存在触发旧锁同步。
- [体检](../../skills/biz-init/scripts/project_init/doctor.py)将应用组合映射到 Java 容器和单下划线认证键。[Python 导出](../../skills/biz-init/scripts/project_init/exporters/manifest_exporter.py)改名与端口已存在，自定义端口仍会触及 Dockerfile 和 Compose 内部值。React 的 [快照同步脚本](../../../app-project-templates/react-frontend-template/scripts/sync-openapi.mjs)未指定来源时会从相邻 Python 工程导出全量路由。

## 上游交付与待对齐点

| 唯一维护方 | 本仓输入与边界 |
| --- | --- |
| [应用仓 J2 与 R2](../../../app-project-templates/.scratch/foundation-agent/design.md) | J2 提供内部首次解析、复核、在用查询与 `standards/agent-access-v1.{md,json}`。R2 提供 `AppModule.businessSlot`（组件加载器与权限）、`registry.ts`、`ModuleIdentityBridge.tsx`、代理和 `combinations/react-agent/{package.json,package-lock.json}`。原型传参、组合版本配对依据以交付为准。 |
| [Agent 仓](../../../agent-service-template/.scratch/foundation-agent/design.md) | `backend/` 自带策略、只读工具和启动入口，`frontend-module/index.ts` 提供四入口与清理能力。按[装配单](../../../agent-service-template/.scratch/foundation-agent/issues/05-composition.md)确认启用开关、公开配置样例及依赖依据。测试宿主只作对照，不复制到派生项目。 |
| [应用仓 PY1](../../../app-project-templates/.scratch/foundation-python/design.md) | 交付同一网页的 Python 行为、脚本、三环境配置、公开快照导出、双库交付资料。公共 `standards/auth-contract.md` 和 React 快照各由平台指定的应用仓负责人维护。 |
| 本仓与平台 | 本仓处理选项、清单、来源、定点接线、保护与离线校验。平台确认协议、版本配对、受审公开副本及真实联验。下文内部字段沿用上游提案，未定稿时只用共享样例测试，不自行增加请求头、接口或假授权。 |

## 01 · 服务、网页与登录分开

以 `components.agent` 表示服务。按原型选入口集合，`frontend_dir` 仅在有聊天 UI 时存在。`wiring.application` 沿用唯一会话负责方与通用 API 目标；清单另记可回读的入口、助手代理目标和适配选择，`replan`、预览、追加、升级与体检据此校验。分开报告已选择、静态接线完整、尚需部署配置及运行实测。清单不保存凭据、原登录引用和本机路径。

| 意图 | 服务与代理 | 宿主变化 |
| --- | --- | --- |
| 普通未选 | 无 Agent 目标 | 原包和锁，无聊天模块。空的可选代理槽合法。 |
| 仅 API | Agent 与受保护代理开启 | 原包和锁，无模块、导航、样式、路由、前端目录或锁同步脚本。 |
| 有聊天 UI | 同上 | 一份模块与组合锁。台账默认 `ChatDrawer`，纯对话默认 `ChatPage`，可按原型加 `ChatPanel`、`ChatWidget`。 |

CLI 沿用 `--capabilities agent` 与 `add agent`。两者接受可重复的 `--agent-entry`（`drawer/page/panel/widget/api`），配置和清单分别用 `agent_entries`、`wiring.agent_entries`。清单的 `agent_proxy` 标明目标，`agent_bridge` 标明复核负责方。Skill 按明确意图和原型传入，交互、配置与非交互同解。仅 API 与 UI 互斥，无服务的入口、无前端的 UI、无挂载点或路由冲突在写入前指出。未提供原型时已有台账用侧栏。纯对话由明确选择决定，不猜测业务源码。

1. **来源和锁**　仅 UI 取 Agent 前端模块及 app 组合资产。新建与宿主同版，追加按原前端 `source_commit` 取对应普通基线与组合，不能静默退到新 HEAD。受审目录预验用同一公开副本核对基线，缺版本证据需标注。先核包名、版本、锁顶层、`packages[""]`、所有直接依赖组及模块所需运行和类型声明。套用完整已验证配对，仅改项目身份，测试逐项比较其余锁图。无匹配版本或配对缺失即停止，不借用测试宿主锁，依赖版本取同版测试宿主并与组合逐项比对，不以首次安装修锁。
2. **安全装配**　从应用仓公开配置启用后端适配及代理，包含仅 API。仅 UI 通过宿主提供的唯一锚点加一次导入，只改初始化表达式中开发和生产两个值数组，保留 `AppModule[]`、顺序和定制模块。用同一 `ChatProvider` 和绑定，按槽位延迟加载。身份失效、退出、恢复失败、切人或同人重新登录时按宿主事件清理旧绑定、订阅、确认和迟到回包。仅独立页声明其路由及可选导航。不得绕过宿主类型或质量检查。
3. **追加与升级**　将包、锁、注册表、接线配置和会改的受管文件纳入原有暂存与写前复核；代理先检查有效规则。将当前包和锁与按原身份派生的普通基线比较。定制冲突按文件、依赖组或锁项报告，保留原件，禁止覆盖原型、业务、渲染器及私有设置。安全差异保留。清单最后写，失败回滚，新建失败不落盘。升级将新增接线文件纳入保护或合并区，只有核对整版和回归通过后才更新基线。冲突未写入时应报告本次装配未完成，原普通应用仍可单独体检。
4. **身份和网络**　按下表装配，Agent 只向固定可信源调用 `/api/internal/agent/v1/` 的 `resolve`、`decide` 和 `tooling/in-use`。首次解析只转当前渠道凭据与原方法、来源、网页标记。后台按原 `session_ref` 与当前权限复核，不保存用户凭据，不用 `/api/auth/me` 快照代替复核。无策略、固定开发身份、缺配或错绑定不得报正式可用。
5. **代理**　`/` 和 `/tools/` 均先隔离内部复核、服务认证头与 MCP，再按路径边界把 `<base>api/agent/*` 转 Agent `/api/*`，`<base>api/*` 转应用 `/api/*`。禁止内部路径借任一入口到达，不能把助手请求兜底转业务后端。Vite 与 Nginx 的 `start.sh`、`site.conf.template` 同验。保留查询串、Origin、`X-App-Client: browser`、请求 ID、网页 Cookie 与响应 Set-Cookie 或独立 API Bearer，拒绝混用。保留 `X-Chat-Viewer`、`Last-Event-ID`，SSE 禁缓存和缓冲。网页不自行读取令牌。代理插槽与真实流式交付分开验证。

#R2 挂载点在业务顶栏、用户菜单左侧。`AgentSlot` 只在首次请求入口时懒加载聊天，收起后保持已打开的视图和绑定。`ChatDrawer` 和 `ChatWidget` 独占各自的分层 Escape 与还焦。宿主只监听内嵌 `panel`，限其内容与触发按钮，跳过已处理事件、合成和连按。应用通过 `onIdentityChange` 同步清理已加载绑定，聊天通过 `onIdentityInvalidated` 请求宿主复核，不主动登出。

## 平台已确认的绑定

| 范围 | 装配与校验 |
| --- | --- |
| 外部应用编号 | 服务间 JSON 的 `app_id` 固定取显式配置的 `AGENT_ID`，应用端 `AGENT_BRIDGE_APP_ID` 与它逐字相等。不能由用户、网页、模型或调用参数指定或覆盖，不从项目包名、Cookie 或成员编号推断。 |
| Agent 运行域 | [`service_identity()`](../../../agent-service-template/backend/app/framework/config/settings.py) 派生的内部编号继续用于会话和运行归属。Agent 适配层先核对 `AccessTarget.app_id` 与当前运行域相同，再用固定外部值发送。错域拒绝，不改内部编号，不把派生值写进应用绑定。 |
| 启用及环境 | 未选服务时应用 `AGENT_BRIDGE_ENABLED=false`，无鉴别配置要求。选中含仅 API 时显式启用桥接，Agent 设 `AGENT_AUTH_MODE=required`，local 也适用。两端 `APP_ENV` 一致，显式配置 `AGENT_BRIDGE_BASE_URL` 与 `AGENT_BRIDGE_COOKIE_NAME`。前者指向真实应用服务，本机按选定后端端口，生产用受信内网 HTTPS。后者按改名后 Java 的 `SessionProperties.cookieName()` 逐环境核对，`app_session_<application>_<environment>`，不受站点子路径影响。 |
| 鉴别 | 部署按应用和环境独立注入双方共享的 `AGENT_BRIDGE_TOKEN`，服务请求使用唯一 `X-Agent-Service-Token`。模板只给配置说明，不生成、读取或记录密钥，不复用 Java `TOKEN_SECRET` 或 MCP 凭据。体检只验公开装配与缺项，实际注入情况留给启动校验。 |

## 02 · 同一宿主切换为 Python

`python-react` 与显式前后端选择等价。沿用 `wiring.application` 的 backend 会话负责方、business 入口和 backend API 目标。按模板契约选择键和端口，避免把 Java 设置复制到 Python。

- 共享资料只沿 `standards/auth-contract.md` 到同目录 `agent-access-v1.md` 和所链接 `agent-access-v1.json` 的实际引用选择。两种后端均检查存在性和 Git 可见性。不要求无引用版本提供样例，不启用运行时能力，01 可沿用。
- 生产根编排显式要求部署变量 `AUTH__WEB_ORIGINS`。组件编排支持 PY1 同名键透传，缺键时补入必填的部署引用。开发编排指定 local，Python 镜像按 production 校验，本机按原生脚本验收。两端检查 `DATABASE__URL` 按进程、`.env.local.local`、`.env.local` 的优先级判断，不输出值。

- 三环境 `APP__SERVICE_NAME=<项目标识>-backend`，与服务配置、导出锚点、应用元数据及可观测标识一致。保留 `APP__API_PREFIX=/api`、`APP__ENV`、`SERVER__PORT`。按 PY1 提案使用 `AUTH__EXPIRE_MINUTES=4320`、`AUTH__COOKIE_PERSISTENT`、`AUTH__COOKIE_PATH`、`AUTH__WEB_ORIGINS`。Cookie 名由 Python 按服务名与环境生成。local/test 网页来源用实际前端端口的两个回环源，HTTP 80 省略端口。生产由部署者提供准确 HTTPS 来源。
- 外部 `/api` 或 `/tools/api` 与 Cookie Path 一致，Python 均收到 `/api`。Vite 目标使用实际宿主端口，根 Compose 指向 `http://backend:15012`。覆盖宿主端口只影响宿主映射和需要访问宿主的目标，React/Python 镜像内部监听、探针和 EXPOSE 保持 15010/15012。核对两份根编排及组件 Compose。未实测的容器环境单列。
- 保留 `pyproject.toml`、`uv.lock` 的根项目改名与其余依赖图、SQL、测试和导出脚本。按 [PY1 工单](../../../app-project-templates/.scratch/foundation-python/issues/01-python.md)在派生后端用拟交付的 `scripts/export_openapi.py --scope application --output <绝对路径>` 导出 12 条公开路径、14 个操作。派生前端显式设置 `OPENAPI_SOURCE` 为该文件，执行 `npm run api:sync`、`npm run api:check`，核对再次同步无差异。生成器不执行同步，不改共享模板，不用全量路由或旧快照充当证据。
