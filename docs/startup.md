# 启动协议 v1

每个现代模板在组件根交付 `startup.json`，与 `template.json` 同级。既有身份字段、工具入口、镜像和发布包行为仍由各模板维护。根向导读取声明并按已知动作调用脚本。声明不得包含凭据、任意命令或自定义代码。

- [声明 JSON Schema](startup/startup.schema.json)和[无库示例](startup/startup.example.json)
- [短动作结果 JSON Schema](startup/result.schema.json)和[prepare 成功示例](startup/result.example.json)

## 声明字段

`template` 与短动作的 `service` 均为模板 ID。Java、Python 应用使用 application，Agent 使用 agent，React 使用 frontend，两个独立服务使用 service。算法沿用 python-service。tools 的 version 为实际版本要求字符串，只有存在性要求时用 required。actions 只声明真实支持的动作。有 PostgreSQL 能力的模板给 database 对象和 prepare，域名按真实受管范围列出。revisions 按域列起止版本，空起点用 empty，业务依赖在 requires 列出。dba 是随包说明的组件相对路径。没有数据库能力时用 null。

inputs 按键唯一。必填级别为 blocking、deferred、optional。when 为条件映射，值用字符串列表，键间同时成立，列表内任一值匹配，空对象总适用。选择器为 environment（local/test/production）、target（native/compose/deployment）、role（backend/agent/frontend/algorithm）、session_owner（backend/agent/none）、login_mode（local/xinjing）、bridge 和 light（true/false）、cache（database/redis）、storage（postgresql/sqlite/oracle/none）、first_visit（pending/prelinked/base_role）、migration_mode（auto/validate/disabled）、action（动作名）。未选能力不触发。模型三项用 deferred，生产提升为阻塞。多个组合共享的同一键只声明一次，固定身份由装配提供。示例条目如下。

```json
{
  "key": "DATABASE__URL",
  "kind": "url",
  "sensitive": true,
  "scope": "runtime",
  "when": {},
  "required": "blocking",
  "sources": {
    "native": ["process", "environment_private", "private"],
    "compose": ["container_process", "container_private"],
    "deployment": ["runtime_injection"]
  },
  "purpose": "应用数据库连接",
  "remedy": "运行 setup 配置当前服务的数据库"
}
```

原生应用按进程、当前环境私有覆盖 `.env.<E>.local`、通用私有 `.env.private`、公开 `.env.<E>` 解析。来源名依次为 process、environment_private、private、public。Agent 仅 process 和 environment_private，后者对应 `.env.<E>`，不加载示例。显式空值不向下回退。秘密不得使用 public。容器按 container_process、container_private（`.env.<E>.compose.local`）及获准复用的非地址来源解析。正式运行只接收 runtime_injection。migration 与 first_admin 作用域只允许 migration_file 或 admin_tty、admin_file，不能混入常规配置。generate 仅允许 TOKEN_SECRET 使用 token 和 AGENT_BRIDGE_TOKEN 使用 bridge。

identity 声明组件相对路径、受管字段或固定锚点名、派生类型及原始标识。按单文件逐项列出，不接受任意正则。upgrade.light_managed 是每版轻量身份文件相对路径的精确列表，禁止目录或通配。business_roots 为业务扩展目录。无对应项均用空数组。保留模板来源、外部身份、固定 schema、历史修订和业务定制。

## 受控动作

根先离线检查所有选定项，再按服务顺序前台执行 `service.ps1 prepare <E>` 或 `bash service.sh prepare <E>`，全部成功才启动。保留交互终端，不传口令或数据库状态。服务在内部只读 inspect、确认实际目标、按模式准备数据库，仅会话负责方需要时受控开通首管。服务按 PROJECT_ID 与私有 DATABASE_TARGET_FILE 绑定目标，持锁复查后才分配首次库身份。独立 start 重验。生产默认 validate，显式 auto 每次单独向短时任务提供 DATABASE_MIGRATION_CREDENTIAL_FILE，运行身份不可读。Python 文件只含 driver、host、port、database、username、password、ssl，应用使用 psycopg，Agent 使用 asyncpg。

短动作可加 `-Json` 或 `--json`，标准输出仅一条符合结果契约的 JSON。0 表示本动作完成，1 为阻塞或执行失败，2 为参数或协议错误。pending 仅为子步骤可继续的中间状态，prepare 只允许 ok 且无阻塞时返回 0。next 无后续动作用空字符串，未知状态用 unknown，未涉及用 not_applicable。missing 只给键、原因、逻辑来源和修复办法，禁止回显原值、连接串、令牌、主体或异常正文。日志与标准错误同样脱敏。保留原有 stop/status 行为。

首次管理员的一次性文件指针为 FIRST_ADMIN_FILE，仅在确需开通的 admin-init 受控动作中读取。UTF-8 JSON 含 username、display_name、password 和按需的 xinjing_subject。根前台 prepare 保留终端供服务隐藏输入，不向常驻进程或 Web 投递文件指针。
