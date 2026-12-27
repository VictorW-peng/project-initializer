# 02 · 同一 React 派生独立 Python 应用

**单一实施方**　平台已先派 02，由本仓一名 Codex 独占组合规划、导出、根资产、体检、测试与现行说明。02 交回后平台另派 01。覆盖[规格 P1–P3](../spec.md)的初始化器部分，真实派生与运行联验由平台按 [PY1](../../../../app-project-templates/.scratch/foundation-python/issues/01-python.md) 执行。本单不接 Agent，不改 Python 或 React 上游。

## 输入与验收顺序

1. [x] **先复现。** 在 `test_cli.py`、`test_bases.py`、`test_assets.py` 与 `test_runtime_scripts.py` 复现应用归属、容器探针、快照指引、认证文档与私有覆盖缺口。`test_template_diff.py` 验证部署区升级保护。显式组件组合与 `python-react` 等价，保留 Java 与无关能力的既有测试。
2. [x] **按后端契约生成。** `plan.py` 记录 Python 作为唯一会话和 API 负责方，入口 business。`manifest_exporter.py`、`root_assets.py`、`doctor.py` 与清单共用 [Python 规则](../design.md)。核对 `APP__SERVICE_NAME`、服务版本、三环境 `APP__ENV`、`SERVER__PORT`、`APP__API_PREFIX`、`AUTH__*`、观测字段、Cookie 命名输入与路径，不注入 Java 认证键或生产假域名。保留 `docs/database/`、外置 SQL、种子说明、`standards/auth-contract.md` 所引公开资料和 `scripts/export_openapi.py` 改名锚点。
3. [ ] **验证两种部署。** 根路径 15010/15012 和 `/tools/` 15210/15212 的通用 API、网页 Origin、标记、Cookie、Set-Cookie、请求 ID 及独立 Bearer 都应正确。宿主覆盖不改容器内部 15012。反例逐一改成 Java 目标、错环境名、缺来源、错误 Cookie Path、残留 Agent 代理或模块、错误锁根，要求指出文件与差异。标准 React 锁仅变身份，`uv.lock` 仅变根项目标识与版本。测试缺文件和冲突保留原件。
4. [ ] **交付可同步快照。** 与 PY1 核对 `--scope application` 的实际导出、双库资料和脚本，派生说明明确同步顺序，初始化器不调用同步工具。按[复现清单](../verification.md)由平台从派生后端导出公开快照，同一 React 直接校验、按锁构建，重复同步无额外变化。覆盖账号、授权、管理、审计和台账的 [PY1 P1–P5](../../../../app-project-templates/.scratch/foundation-python/spec.md)。
5. [x] **后续边界。** 保留按次登录与当前授权复核的复用点。PY1 交付普通应用，后续 Python 接 Agent 的服务间协议由平台另排，不增加网页复核字段、假路由或默认助手。见[自审与平台待验](../verification.md)。第 3、4 项的离线装配与反例已覆盖，真实行为、快照与构建尚待平台验证。

## 首轮评审修复 · 待复审

- [x] R02　计划与体检共用 Python 应用项目标识的 120 字符上限。验证独立后端与 React 组合，标识 120 字符生成的 `APP__SERVICE_NAME` 为 128 字符，121 字符在写前拒绝。实测见[验证记录](../verification.md#首轮评审修复)。
- [x] PY2 装配检查归 [01 的 R05](01-agent.md)。普通应用仍无需助手依赖与鉴别配置。

## 第六批 · 认证规范引用夹具

- [x] 在已提交的应用仓 HEAD 复现 `test_auth_standard_relative_references` 原第 685 行失败。Python 的 `docs/guide.md` 第 124 行也直接链接 `agent-access-v1.md`。仅去掉认证契约中的引用后，生成器正确拒绝了指南中的断链。
- [x] 仅调整测试夹具。保留缺文件拒绝和体检断链检查，新增指南仍引用时拒绝新建并且目标目录不存在的断言。两处都无引用时才模拟旧输入，确认未导出契约及 JSON 样例，体检通过。
- [x] 本地 HEAD 定向复验 6 项全部通过，无跳过。上述测试 1 项。另用 HEAD 中 7 个代理文件与 `deployment-paths.ts` 组成短路径无 Git 目录，Node 24 下 `test_both_proxy_modes_and_shell`、`test_modified_proxy_import_is_not_a_slot` 通过。显式设置 `TEST_BASH` 为 Git Bash，`test_bash_python_private_settings`、`test_bash_native_stopped`、`test_bash_react_receipt_and_required_tools` 通过。未重复执行全套。
