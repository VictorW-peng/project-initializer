# 第五批 · 初始化器离线自验

仅本仓实现，待平台复审与实跑。第四批首评增量另记在[轻量验证](../foundation-light/verification.md)。

## 来源和复现

- 工作位置为内嵌 project-initializer main。来源均为本机。Git 只读导出应用和 Agent 的 HEAD 中允许公开的标准模板，再在独立临时根覆盖已审的开发版公开文件。应用包括配对依赖、代理、登录配置、成员页面、认证宿主、可选类型与快照、服务路由、导出脚本和公开部署资料。Agent 包括 test-host 的包声明、公开组件、轻量业务模块、迁移、环境声明和导出脚本。Java、Python 的公开环境以 HEAD 加模拟开关和空部署字段构造。无本机覆盖文件、私有输入或真实密钥。这是目录夹具验证，未将工作树当成已提交版本，也不代表全部开发版可运行。
- 重放时在独立临时根准备同版受审的 app、agent 目录，用本仓来源格式指定 `source_mode=local` 和两个 `local_path`，令 `PROJECT_INIT_XINJING_SOURCES` 指向该文件。完整支持芯境的公开副本也可复用。`PROJECT_INIT_SOURCES` 指向显式本地来源，用户目录、TEMP、TMP、TMPDIR 隔离。禁用远程协议。Windows 设 `TEST_BASH` 为 Git Bash 可执行文件。`PYTHONPATH` 包含本仓的 `skills/biz-init/scripts` 和 `tests`。
- 运行 `python -B -m unittest -v test_xinjing`。生成均带 `--no-commit`，临时工程由测试清理。无需运行安装、同步或服务。

## 结果

1. 红测时 CLI 不认识 `--login-mode`，计划层拒收 `login_mode`。补实现后 `test_xinjing` 5 项通过，无跳过。含五种组合各一次默认、一次显式，共 10 次成功创建及离线体检。普通 Java、Python 使用根路径，二者带独立助手和轻量使用 `/tools/`。对比包锁非根完整 packages 图，确认选配不改变原图。另测配置文件、交互、预览、追加计划继承和不支持的组合。
2. 缺 Python 首跳路由时返回错误，目标不存在。逐项破坏 Vite 目标、Nginx 首跳、test 登录模式、生产本地入口、公开运行时字段、网页环境、独立助手示例、服务首访策略、Compose 登录方式和可选契约时 doctor 拒绝，不回显哨兵。独立助手模式错配、网页混入名单的两项先复现误放行，再修复通过。
3. `python -B -m unittest -v test_xinjing.LoginPlanTests test_cli.CommandTests.test_interactive_defaults_to_business_application test_cli.CommandTests.test_interactive_cancel test_agent_composition.AgentPlanTests.test_cli_and_interactive test_light.LightPlanTests test_assets test_runtime_scripts.ScriptTests.test_xinjing_isolation test_runtime_scripts.ScriptTests.test_scoped_agent_start_environment test_runtime_scripts.ScriptTests.test_light_environment test_runtime_scripts.ScriptTests.test_bridge_check` 当次 18 项通过，含与上面重复的计划层测试。后续第四批另增一项分区断言，单跑通过。最终启动提示调整后单跑 `test_runtime_scripts.ScriptTests.test_xinjing_isolation` 通过。Windows PowerShell、pwsh 和 Git Bash 只调用临时脚本替身，验证双方角色隔离、关闭首跳仍保持 xinjing、基础角色缺项提醒和输出脱敏。
4. 受影响跟踪文件的 `git diff --check` 通过。代码位于 `project_init/{cli,plan,assembly,doctor,root_assets,xinjing}.py`，轻量应用基础操作与选配操作分开核对在 `light.py`。同步根脚本、选配浏览器场景、测试、README、CLI 与仓内 Skill。原本地回归使用本地登录夹具，新增选配测试直接读取生成的登录方式，断言待授权刷新不请求 API。

## 平台复验

- 使用完整开发版受审来源重放五种组合的根路径和子路径。核验唯一会话服务、首跳不回落 SPA、不带入助手、Cookie Path 和原有助手桥接。轻量用根入口，原生 .env.example 必须维持 local。容器由部署者只读挂载验签公钥。静态体检只认公开默认值，首管通道、进程注入和生产开放的指定账号由部署者另验。
- 用受控模拟数据核验隔离标签不调 me、显式换人、撤销与签发失败边界、待授权后成员页开通或关联再进入。待授权用 pending_id 和核实的 expected_sub，错配 409 无部分写入。预关联用 sub。核对角色拒绝、互斥字段、空名单、账号前缀与脱敏。业务逻辑由上游负责，初始化器不实现第二套认证。
- 未运行构建、Vitest、Playwright、真实应用、容器、数据库、模型、芯境或验签。未安装依赖、更新已安装技能、发布或提交。

## 首评 X01–X04 增量

本轮直接指定平台只读公开输入 matrix/app 与 matrix/agent。用临时来源文件分别设置 PROJECT_INIT_SOURCES、PROJECT_INIT_PAIRED_SOURCES、PROJECT_INIT_XINJING_SOURCES。程序在独立临时根生成，禁用远程协议，未访问已生成的平台项目。第四批 [I03 记录](../foundation-light/verification.md) 另列。

| 项目 | 红测结果 | 修复与离线复验 |
| --- | --- | --- |
| X01 | 默认环境可把登录模式和首访设置带入组件，显式模式只清固定键，额外 XJ_ 字段流入非会话服务。 | PowerShell 对各组件临时移除并在 finally 恢复，Bash 在组件子 shell 清除。默认无接入时对所有组件生效，显式接入只保留给会话方。仅继承 XJ_FIRST_VISIT=pending、继承 xinjing/false/pending 及额外字段都已验证。 |
| X02 | 删除条件挂载、删首管调用仍可生成，改回原回调也通过体检。 | 检查实际条件挂载、首管导出、回调调用与返回、bootstrap 绑定执行。前两种缺失均拒绝生成且无目标，三种已生成项目改坏后 doctor 均失败。 |
| X03 | 开发网页缺少可见的本地入口，且更改会话服务环境未报错。 | 由生产公开配置仅改 auth.localLoginEnabled，写入 deploy/runtime-config.dev.json，开发编排只读挂载到 /app/dist/runtime-config.json。Nginx 仍用 production、BUILD_ENV 和空权限检查。正式编排无此挂载。改为可写、改变会话服务环境或添加默认权限，doctor 均拒绝。 |
| X04 | 旧 **/api/** 模式也匹配 src/shared/api 的模块请求。 | 用 Node 直接执行生成模板中的 URL 谓词，根与 /tools/ 的 me、助手与管理请求被命中，http-client.ts、api-error.ts、查询参数和相似路径不命中。待授权页与刷新后各有一次零 API 断言。 |

- `python -B -m unittest -v test_xinjing` 分组运行 8/8，通过 5 类组合的 local 与 xinjing 共 10 次生成和体检、锁图对比、错误配置与缺实现反例。验证 / 和 /tools/。
- `test_runtime_scripts.ScriptTests` 的 test_default_login_isolation、test_xinjing_isolation、test_scoped_agent_start_environment、test_light_environment、test_windows_java_react_first_check、test_bash_react_receipt_and_required_tools 共 6/6。使用 Windows PowerShell、pwsh 和 Git Bash 的临时脚本替身，无真实服务。
- 核对受审 React Dockerfile、Nginx start.sh、Java scripts/linux/container.sh、Python scripts/start.sh 及轻量入口。前端只调整开发显示，未降低认证或修改镜像。Java 容器固定生产 profile、Python 入口按 production 检查，实际 local 后端开发容器仍依赖上游镜像方案，当前按原生脚本验收。
- 未安装、构建、运行 Vitest、Playwright、容器、真实服务、数据库或模型。请平台用完整派生项目复验 /tools/ 和根路径的待授权隔离、刷新、显式关闭首跳时已有本地入口和首管准入。未改评审、平台副本、AGENTS 或已安装技能，未暂存或提交。
