# 01 · 新建和追加 Java 台账助手

**单一实施方**　平台派发的初始化器 Codex。覆盖[规格 A1–A5](../spec.md)与[装配设计](../design.md)。02 交回后由平台续派本单，先做台账右侧栏，再复验其他入口。只改本仓相关脚本、资产、测试、四个 Skill 与现行说明。见[离线自验和运行待办](../verification.md)。

## 前置交付

- 应用仓 [J2](../../../../app-project-templates/.scratch/foundation-agent/issues/01-java.md) 负责默认关闭的桥接、按次登录复核、两权与只读查询、契约样例、数据库种子及追加说明。[R2](../../../../app-project-templates/.scratch/foundation-agent/issues/02-react.md) 负责可选 `businessSlot`、身份通知、角色目录、代理隔离与 `combinations/react-agent/{package.json,package-lock.json}`。普通宿主与组合资产须来自同一受审版本。
- Agent 仓 [01](../../../../agent-service-template/.scratch/foundation-agent/issues/01-access.md) 负责正式策略和编号转换，[02](../../../../agent-service-template/.scratch/foundation-agent/issues/02-ledger.md) 负责只读在用工装，[03](../../../../agent-service-template/.scratch/foundation-agent/issues/03-runtime.md) 负责运行与交付复核，[04](../../../../agent-service-template/.scratch/foundation-agent/issues/04-chat.md) 负责同源聊天、重连与清理，[05](../../../../agent-service-template/.scratch/foundation-agent/issues/05-composition.md) 负责 `backend/app/business/agent.py` 组合入口及 `backend/.env.example` 配置交接。
- 可先用公开样例和本地夹具写失败测试。未交付资产、版本配对不明或没有正式适配时标记具体依赖，不能用占位模块宣称派生通过。

## 实施与验收顺序

1. [x] **先复现。** 扩展 `tests/test_cli.py`、`test_bases.py`、`test_lock_sync.py`、`test_assets.py`、`test_runtime_scripts.py` 和 `test_template_diff.py`。先断言真实注册表仍为 `AppModule[]`、两个分支各注册一次、台账无强制 `/chat`、默认锁可直接安装、仅 API 不依赖前端模块。记录当前失败和修复后结果。
2. [x] **选择与取源。** 统一 `cli.py`、`plan.py`、四 Skill、清单往返与预览。`source.py` 对新建和追加都按入口选树。仅 API 的 Agent 来源只有 `backend/` 即可。追加 UI 时显式取原宿主基线和组合资产，保留已有来源记录。检查 `standards.py` 及清单是否包含 J2 从认证契约链接的公共样例，确保普通项目链接有效且不启用助手。禁止复制 `test-host/`、私有覆盖和 `.scratch/`。
3. [x] **先打通新建。** `manifest_exporter.py` 在改名之前选择并校验包锁配对，`frontend.py`、`wiring.py` 与 `root_assets.py` 清除标准组合单补 `react-markdown` 及首次安装刷新锁的假设。核对实际导入、11 项直接运行依赖与两项类型依赖。宿主复用 React/DOM。根 PowerShell、Bash 脚本不得因服务存在就调用 `sync-agent-lock.cjs`，安装与启动都不更新锁。
4. [ ] **按原型挂载。** `agent_exporter.py` 与前端资产仅在 UI 选中时复制模块。通过注册表与 `businessSlot` 按 `business:agent:use` 守卫，台账读权 `business:example:query` 独立。用同一 `ChatProvider`、`useChatBinding` 和模块现成四入口。网页 `baseUrl=paths.apiBaseUrl + "/agent"`，`same-origin`，认证回调只加 `X-App-Client: browser`。身份变化调用 `resetChatIdentity()`。验证 401 复核、403 拒绝、409 `viewer_changed` 清理、503 不可用和跨标签迟到响应。保留原业务页、管理区往返与自定义渲染器。
5. [ ] **正式绑定与代理。** 按[编号映射](../design.md#平台已确认的绑定)核对显式 `AGENT_ID = AGENT_BRIDGE_APP_ID = JSON app_id`，确认 Agent 先检查内部 `AccessTarget.app_id` 与 `service_identity()` 派生运行域，再使用固定外部值。测错域拒绝、尝试覆盖外部编号无效。含仅 API 都要求 `AGENT_AUTH_MODE=required`、同一环境、固定 `AGENT_BRIDGE_BASE_URL`、对应 `AGENT_BRIDGE_COOKIE_NAME` 和部署注入的共享 `AGENT_BRIDGE_TOKEN`。不生成密钥，不向已有角色自动授权。校验两套代理的优先顺序、断流续读、改写前后内部路径与服务头隔离。普通应用不暴露助手目标。
6. [ ] **再验追加、体检、升级。** `assembly.py` 纳入锁、代理及两端启用配置，受控文件分区与 `template_diff.py` 同步。制造已有模块、路由冲突、改锁、声明漂移、源版本不匹配、写前变更和交付后校验失败，逐项比较原文件与清单未变。`doctor.py` 识别损坏类型、漏注册、缺锁、错目标、错误绑定和开发身份，报告具体路径。保留团队定制，重复追加不写入，升级冲突不推进基线。
7. [x] **交回。** 按[复现清单](../verification.md)先验新建与追加的侧栏，再验仅 API、其他入口及组合，分别记录自审、平台运行和未测项。安装、真实服务、数据库与模型验证不在初始化器中执行。

## 分层交接

- [x] 第 4 项已完成四入口、业务槽、身份清理和回调的装配，侧栏与悬浮窗的 Escape 交组件独占，仅内嵌面板由宿主处理。
- [x] 第 5 项已完成部署变量、启动子进程、端口、Cookie 名、应用与服务的绑定和代理静态检查。运行域验证归 Agent 服务，不在初始化器模拟身份。
- [x] 第 6 项已完成新建与追加一致性、冲突保留、体检失败回滚、锁漂移与组件外资产变化的离线验证。新增入口不替换台账，也不默认分配角色。
- [ ] 平台在三仓实际组合上复验上述运行行为、真实权限、登录与流式事件，确认发布提交、原生构建与部署。追加写入竞争和所有浏览器状态组合未逐一实测，待复审。

## 首轮评审修复 · 待复审

- [x] R01　追加前和体检时核对业务清单中的助手路由字面量、独立代理变量与实际目标。仅 API 同样校验代理。冲突时清单和业务文件逐字节保持不变。
- [x] R03　独立页失效后在内存中暂停，清空原选择和地址中的会话编号，旧通知不能重复发起复核。宿主重挂时保留手动重开按钮。离线核对 `/` 和 `/tools/`。
- [x] R04　仅启用桥接时按角色检查进程中的编号与共享鉴别值。缺项只提示变量名。保留启动角色隔离。
- [x] R05　Python 作为会话负责方时，新建、追加和体检检查 PY2 的公开访问实现、路由注册、配置字段与三个环境声明。缺件停止交付。
- [ ] 平台按[验证记录](../verification.md#首轮评审修复)复验宿主持续 401、换人、手动重开和同人聚焦恢复，另验完整来源、部署与真实权限。

- [x] R03 复审增量　身份失效按宿主大小写不敏感和逐段解码规则匹配独立页，清理后回到标准 `pageHome`。已验证根路径和子路径，平台另行重放。

- [x] 第六批焦点复核交错。遮挡期间保留助手身份订阅和业务槽关闭监听，409 先后两种顺序均复核。真实卸载和旧请求不能影响重开后的对话，独立页仍清理旧选择并手动恢复。离线自验完成，待平台组合复验。
