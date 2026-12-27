# 轻量装配约定

1. [plan.py](../../skills/biz-init/scripts/project_init/plan.py)统一识别 React、未选业务后端、已选 Agent。只有明确选择轻量应用时默认带助手。保留纯前端、普通业务和纯服务选项。已有业务应用追加助手时保留应用后端。独立对话首屏用 `entry=chat`，侧栏、内嵌、悬浮、仅 API 的业务首屏用 `entry=business`。入口集合单独保存。
2. 按[服务内约定](../../../agent-service-template/.scratch/foundation-light/design.md#平台装配约定)设置 `session_owner=agent`、`api_target=agent`、`AGENT_LIGHT_ENABLED=true`、`AGENT_AUTH_MODE=required`、`AGENT_BRIDGE_ENABLED=false`、显式 `AGENT_ID` 和 `AGENT_API_PREFIX=/api/agent`。复用现有启动与容器配置通道。对齐环境、Cookie 路径与网页来源，不写凭据、不覆盖私有设置。只提示 DBA 预置条件。
3. [root_assets.py](../../skills/biz-init/scripts/project_init/root_assets.py) 两个代理目标均指向唯一服务。开发与部署先匹配助手，移除站点前缀后保留 `/api/agent/`，应用保留 `/api/`。探活按 `/api/agent/health`。Vite 用 [rewriteAgentPath](../../../app-project-templates/react-frontend-template/src/shared/config/deployment-paths.ts) 的 shared 分支，Nginx 同步保段。仅改已验证的装配锚点。其他部署继续按各自的路径规则转发。禁止按端口推断或注入外部默认业务地址。
4. 复用[组合锁与注册](../foundation-agent/design.md)。独立页应可进入原宿主管理页，不能因聊天全屏丢失管理、退出或无助手权限时的业务入口。对接 [Agent 02](../../../agent-service-template/.scratch/foundation-light/issues/02-composition.md) 的公开契约导出。服务端缺配不自动降级。
