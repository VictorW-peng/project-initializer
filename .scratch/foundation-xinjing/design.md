# 芯境选择与服务归属

复用[普通应用和独立助手](../foundation-agent/design.md)、[轻量项目](../foundation-light/design.md)的 `wiring.application`。本次只增加登录方式选择。建议以 `--login-mode local|xinjing` 和等价配置表达，省略按 local。按[统一配置](../../../app-project-templates/.scratch/foundation-xinjing/design.md#配置与跨仓交接)把部署项留给唯一会话服务。选配首访策略默认 pending，其他策略由部署者配置。保持受保护的业务文件冲突零改写。

| 组合 | 接收首跳、业务 API 和本地登录的服务 | 助手请求 |
| --- | --- | --- |
| Java 或 Python，含选配助手 | backend | 选配时只向 agent 转发助手前缀，保留原桥接。 |
| 轻量 | agent 中的应用路由 | 同服务，保留 /api/agent/ 段。 |

React 三环境与运行时文件仅展示 `auth.loginMode`、`auth.localLoginEnabled`。接入时 local 环境保留本地账号，test 与 production 按明确的指定成员配置展示，本地入口关闭不改变服务端校验。既不导出本机私有配置，也不要求在预览里填写名单、公钥或首跳请求。部署物为公钥文件提供只读挂载或既有注入说明。缺部署变量报变量名，不输出值。根路径和子路径下入口必须直接到应用，禁止带参数回退 SPA。

离线体检核对标准声明和代理目标，无权推断外部平台已可用。保留 [四项认证](../../../app-project-templates/standards/auth-contract.md)及基础 OpenAPI。另核对选配导出、类型和配置来源。实际首管身份、真实签发、公钥及管理员权限由部署方负责。
