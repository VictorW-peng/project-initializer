# 第四批初始化器离线自验

2026-12-27，内嵌 main，按 [01 单](issues/01-light.md) 实施。仅验证生成、受控追加、静态体检和替身行为。待平台复审。

## 输入和重现

沿用 [第二批隔离设置](../foundation-agent/verification.md)并将本次临时根缩短到仓内 `.codex-temp/b4263`。`TEMP`、`TMP`、`TMPDIR` 同指临时根，临时 HOME 与 USERPROFILE、仅本地 Git、`PYTHONPATH=skills/biz-init/scripts;tests`，Windows PowerShell 5.1、PowerShell 7.6、Git Bash、Node 24.18 和 Python 标准库。调用生成器使用 `--no-commit` 或 `--dry-run`。

- `PROJECT_INIT_SOURCES` 指向平台内嵌仓 Git 来源。已提交 app HEAD 仍缺组合锁，Agent HEAD 仍缺轻量设置与 `scripts/export_application.py`。普通 Java 和 Python 以提交版执行。未把未提交内容当成可发布版本。
- `PROJECT_INIT_PAIRED_SOURCES` 指向临时公开目录配置。基于第二批的受控混合夹具，叠加上游公开代理、测试、模块注册与宿主壳、组合包和锁、权限契约、PY2 接线、Agent 的公开示例、`app/bootstrap.py`、`app/business/agent.py`、`app/business/light/` 公开模块与迁移资料及 `scripts/export_application.py`。仅复制选定文件，未读真实私有配置。夹具用于装配，不能代表三仓完整工作树。
- 双代理用 Node 的内建 TypeScript 支持在内存中执行同源路径函数与 Vite 的代理声明，未执行完整 Vite、未打开端口。脚本测试在临时服务目录只调用打印测试标记的替身。`TEST_BASH` 指向 Git Bash。没有 Node TypeScript 支持时该动态用例会跳过，本次实际执行。

```powershell
python -B -m unittest -v test_light test_agent_composition.AgentPlanTests.test_identity_reset_and_manual_resume test_assets test_runtime_scripts.ScriptTests.test_light_environment test_agent_composition.AgentDeliveryTests.test_api_without_chat test_agent_composition.AgentDeliveryTests.test_python_multiple
python -B -m unittest -v test_runtime_scripts.ScriptTests.test_light_environment test_light.LightPlanTests test_agent_composition.AgentPlanTests.test_identity_reset_and_manual_resume test_assets.RootAssetsTest.test_documentation_has_no_skills_side_effects test_light.LightDeliveryTests.test_chat_and_doctor test_cli.IntegrationTests.test_java_react_app_only test_bases.BaseExportTests.test_python_web_swaps_ports_and_keeps_the_dependency_graph
```

## 结果

| 阶段 | 证据 |
| --- | --- |
| 红测 | 6 个测试中含子用例 4 次失败、7 个错误。缺登录归属，通用代理仍到 15011，缺轻量身份仍交付，追加未拒绝改过的原目标。随后单独复现容器缺保段探活、前端继承测试数据库变量。 |
| 计划与主轮 | 先过 3 个计划用例。第一轮 26 项 131.810 秒全过，含轻量新建和追加、普通 Java 侧栏新建和追加、仅 API、Python 多入口及根资产。 |
| 双代理和原生变量 | 增量 6 项 50.723 秒全过。两种站点前缀、两种代理组合分别核对请求目标、查询串、助手路径及内部路由拒绝。同端口错配拒绝。两种 PowerShell 和 Git Bash 验证 Agent 子进程变量与原桥接隔离。 |
| 收尾 | 上面两条命令各 18 项 72.381 秒及 9 项 40.307 秒，均通过，无跳过。覆盖重叠，不相加。检查前端子进程不继承进程中的测试数据库连接、模型密钥和远程鉴别值。3 个派生代理测试通过 Node 语法检查，Nginx 入口通过 Bash 语法检查，7 个代理文件归合并区，3 个首页文件归保护区。 |

- L1 只选 page 时生成带顶栏的 `/app`。注册表切换到轻量首页，保留原台账文件，页面内核对助手权，独立 `/chat` 维持路由权限。内存中核对 `/app` 暂停与重开均保留地址。另按平台续件修复[第二批 R03 等价路由](../foundation-agent/verification.md)，未改评审记录。
- L2、L3 侧栏保留业务首屏，API 不生成聊天模块。仅选择 React 不启用 Agent。子路径用 `/tools/api`，应用与助手同到 Agent，代理保留 `/api/agent/`，原 Java 和 Python 组合仍移除 agent 段。完整组合锁只改变包根身份。
- L4 对代理目标、模式、路径、容器开关与探活、身份模块、权限和清单归属逐项反测。已定制首页会拦截默认纯对话追加，改过的 API 目标不覆盖。正式鉴别、首管和数据库缺配不报告可运行。

## 待平台验证

1. 文件齐备后，用同一组 `AGENT_ID`、`APP_ENV` 执行 `python scripts/export_application.py --output <临时绝对路径>`，核对 `/api` 下 12 个路径、14 个应用操作和 Cookie 名，再指定 `OPENAPI_SOURCE` 同步、校验并执行宿主原生验证与构建。
2. 无助手权且仅有成员或角色管理权时，实测登录、`/app` 顶栏菜单、进入与返回管理和退出。获助手权后核对内嵌对话及独立页。换号、持续 401 或 viewer_changed 后，确认清除旧会话选择且仅手动重开。检查与台账版的原型和预算差异。
3. 实测 HTTP、SSE、Vite 与 Nginx、生产域名和同源 Cookie、Agent 自身启动与容器探活。由部署方准备独立数据库、首管和模型，生产私有模型配置由部署环境注入。本仓未安装依赖、构建、同步实际接口、启动服务、操作数据库、连接模型或执行浏览器联验。

## 首评 I01–I03 增量

使用平台只读公开副本 fixed/app、host4/app 分别配 light/agent。修复前旧版 vite.config.ts 导入阻止生成，新版删除三个文件仍返回成功，首页测试仍断言台账。修复后两套来源分别执行 python -B -m unittest test_light.LightDeliveryTests.test_missing_light_modules test_light.LightDeliveryTests.test_home_coverage test_light.LightDeliveryTests.test_add_protects_customizations test_light.LightDeliveryTests.test_drawer_and_api，各 4 项通过。未修改平台副本。

纯对话项目保留原台账断言。Vitest 仅在测试中额外登记 /app/ledger，登录后先看无助手权限提示，再进入台账。Playwright 原业务夹具在测试上下文加载原台账模块，新 chat 用例不替换首页，分别走真实聊天首页和无权成员管理员的菜单、管理、退出。业务组合不动，未调超时、预算或门禁。仅离线验证导出，未安装、启动或跑 Vitest 和 Playwright，需平台实跑确认。

补测两套只读来源的 test_modified_proxy_import_is_not_a_slot、test_both_proxy_modes_and_shell、test_chat_and_doctor 各 3 项通过，含 Node 内存执行根与子路径的代理声明。升级保护新增 test_generated_home_tests_need_review_on_upgrade，先发现两个集成文件未列入合并区，补清单后通过。两版合计 14 次来源用例，另 1 项分区断言。范围为 light.py、assembly.py、wiring.py、react-frontend.json、frontend/chat-home.* 与 tests/test_light.py。

## I03 第二轮增量 · 槽夹具只使用自己的路由

仅使用平台指定的只读公开来源 fixed/app 和 matrix/app，分别配 matrix/agent。每套独立指定 PROJECT_INIT_PAIRED_SOURCES，使用本仓受控临时根和新生成项目。未使用平台已有生成目录。I01、I02 代码未动。

- 红测时两版 test_home_coverage 都在导出后发现 source.activeModules，实际助手和测试槽均可注册 /chat，且 /app 随派生入口变化。实跑 3/4 是平台先前的 Vitest 结果。
- 修复后仅替换 tests/integration/business-slot.test.tsx 中模拟注册表的来源。显式导入台账、成员、角色清单，保留 test-slot 以及之后全部代码。用两版原文分别比对该段，含四项测试、独立助手权限、草稿与身份事件、撤权、角色提交。既有 app-startup 与 local-app 分别验证真实聊天入口、真实台账，生成项目注册表保持原选择。复核了两版 tests/integration 的同类路由引用。
- 两套来源各运行 `python -B -m unittest -v test_light.LightDeliveryTests.test_home_coverage test_light.LightDeliveryTests.test_add_protects_customizations test_light.LightDeliveryTests.test_drawer_and_api`，均为 3/3。验证新建、追加、定制冲突、业务入口与仅 API。独立 Agent 的 test_drawer_and_append、test_python_multiple、test_api_without_chat 和 test_assets、test_light.LightPlanTests 合计 13/13。
- 本仓只验证生成结果和保护规则。请平台在 /tools/ 轻量加芯境派生项目执行该文件四项 Vitest、app-startup、local-app 和原有浏览器场景，确认无同路径抢占和重复挂载。
