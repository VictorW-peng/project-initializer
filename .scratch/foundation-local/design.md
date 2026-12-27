# 03 · 导出边界与前置审查

**03I 实施结果**　已采用 `wiring.application`，字段为 `session_owner=backend`、`entry=business`、`api_target=backend`。普通组合的 React 源码和依赖图保持原样，Java 标准环境文件按前端端口与站点路径写入约定字段。生产 Compose 从部署环境接收 `AUTH_WEB_ORIGINS`。已提交模板的代理插槽保留，实际认证、Cookie、Origin、自定义头与会话行为留给平台运行验收。以下保留实施前分析，结果见[验证记录](verification.md)。

## 选择和来源

- [CLI](../../skills/biz-init/scripts/project_init/cli.py) 的 `options` 交互空答写入 `["agent"]`，[计划](../../skills/biz-init/scripts/project_init/plan.py) 的非交互默认已为空。统一普通应用空答为无附加能力，保留显式配置、`none` 和能力解析。修正 [biz-init](../../skills/biz-init/SKILL.md) 的默认表、示例与确认流程。无需新增项目类型参数。
- 继续用 `project_plan → replan → validate_manifest` 校验相同组合。建议 React + Java 在现有 `wiring` 下记录 `application`，包含会话负责角色 `backend`、业务入口来自宿主、通用 API 目标角色 `backend`。由现有组件路径、端口、`public_path` 和 `wiring.agent` 推导具体路由，不猜测示例 URL、不记录凭据或“已登录”状态。新建、追加时重算，体检和升级拒绝清单自相矛盾。具体字段为本仓提案，跨仓消费者如有约束先回平台。
- [来源](../../skills/biz-init/scripts/project_init/source.py) 的 `source_settings` 先合并内置、用户、环境配置，最后才覆盖 `--sources`。仅传平台配置仍会继承内置 MCP。删除内置键、允许集合和枚举中的独立来源。来源列表可展示 app、agent，普通项目的 `required`、预览和实际清单仅需 app。不要因 Agent 目录缺失而阻断普通项目。

## 哪些文件可能丢失或被改坏

以下为初始化器侧代码审查，未接触应用模板工作树。表中风险需用 01、02 交付的实际路径核对。

| 位置 | 当前行为与实施判据 |
| --- | --- |
| [来源快照](../../skills/biz-init/scripts/project_init/source.py) 和 [规范合并](../../skills/biz-init/scripts/project_init/standards.py) | 仅取 `react-frontend-template/`、`java-backend-template/` 和 `standards/`。规范只合入 `auth-contract.md`、`java/`、`database/`。应用仓根部的共享 OpenAPI、SQL、种子或新契约若在这些路径外会遗漏。按实际依赖补精确映射并重定位链接，去掉过期的固定“五端点”描述，不整仓复制。 |
| [React 清单](../../skills/biz-init/assets/manifests/react-frontend.json)、[Java 清单](../../skills/biz-init/assets/manifests/java-backend.json) 和 [公共过滤](../../skills/biz-init/scripts/project_init/common.py) | React 无专属排除，Java 排除 `docs/project-guide.md`，关联引用由 `app_docs.py` 定点清理。若指南含唯一的登录初始化或 DBA 步骤，需让模板提供可派生说明。任意层同名 `build`、`target`、`logs`、`coverage` 目录都会被过滤，核对 Java 包、业务资源和测试夹具。升级分区的 protected、merge 不应作为新建排除表。 |
| [导出器](../../skills/biz-init/scripts/project_init/exporters/manifest_exporter.py) | 保留业务源码、注册表、OpenAPI、SQL 与工程测试。仅按既有契约处理应用身份、运行配置、端口、路径、文档链接、Java 父子 POM、包名对应的产物名及脚本引用。React 的两份 e2e 标题、子路径 `/app` 示例、Java 的 `app-*/pom.xml`、YAML 与 JAR 引用均有硬编码锚点。模板改名或改路由时先更新受影响的已知字段及测试，必需锚点缺失应中止，禁止全局替换业务文本或删测试绕过。 |
| [脚本和部署](../../skills/biz-init/scripts/project_init/root_assets.py) | 本机三套公开配置中 `API_PROXY_TARGET` 使用 Java 宿主端口，容器两份 Compose 指向 `http://backend:15011`，宿主端口覆盖不改容器端口。现代前端用组件内 `deploy/nginx/site.conf.template`，不要求旧版根 Nginx。核对 `/`、`/tools/`、同源 Cookie、路径改写、管理与业务请求。无 Agent 时不调用 `wiring.wire`，不修改路由、注册项和认证逻辑。 |
| [体检](../../skills/biz-init/scripts/project_init/doctor.py) | 当前普通前端仅要求锁存在。新增离线核对包名、版本、锁顶层与 `packages[""]` 以及直接依赖分组，按模板实际用到的字段比较。导出回归要比对完整 JSON，包声明仅允许 name、version、description，锁顶层及根项仅允许 name、version 改动。深层解析和可安装性由派生项目 `npm ci` 证明。无需在线补锁。 |

**私有配置**　`snapshot` 和 `copy_tree` 过滤 `.scratch`、`.env`、`.env.*.local` 等。普通应用会保留标准 `.env.local`、`.env.test`、`.env.production`，且 `.npmrc`、`build.env` 不因文件名自动排除。只使用已评审的模板公开版本，不能把开发机同名文件当作公开配置。对真实来源只核对公开交付范围，凭据测试使用虚构标记。另查实际生成目录，`doctor.files` 在 Git 下看不到被忽略的未跟踪文件，也允许业务仓后来自建根 `.scratch`。禁止上游资料外带不影响业务团队后续自行跟踪工单。

**启动前检查**　`dev.ps1` 的 Java 检查仍引用 `TOKEN_SECRET`。与 01 核对新会话配置和两端脚本，若模板已不需要该值，同步去掉过时提示。运行环境配置由平台准备，不能把真实值写进模板。

## 取消独立工程的最小改动面

1. 在 `plan.py`、`common.py`、`cli.py`、`source.py` 和 `assets/sources.json` 删除独立选项、模板标识、15017 默认端口、启动角色、提示与来源。未知角色按现有校验拒绝，不把数字 15017 禁作用户自定的其他服务端口。
2. 移除 `assets/manifests/mcp.json`、`assets/templates/mcp/`、`exporters/mcp_exporter.py` 及 `assembly.py` 分派。清理 `root_assets.py` 的导航、待办、Compose 分支，连同 `dev.ps1`、`dev.sh` 的服务判断。清除 `doctor.py` 的独立版本、快照、委托提示及 `template_diff.py` 的特殊根目录、跨目录映射、finalize 元数据逻辑。
3. 更新四份仓内 Skill、README、CLI 和设计的现行说明。保留历史证据，不改 AGENTS.md，其中“7 套”口径交平台另行处理。勿全局过滤 `mcp` 文件名或删除 [Agent 导出](../../skills/biz-init/scripts/project_init/exporters/agent_exporter.py) 内的工具、配置、测试与外部客户端。显式 Agent 的注册表与锁接线沿用原流程，P1 已知接线问题不在此单宣称解决。
