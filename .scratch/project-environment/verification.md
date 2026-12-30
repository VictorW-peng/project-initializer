# 验证记录

平台已批准三处接缝和八张工单。仅记录实际执行结果，工单不自动关闭。

## 01

Python 3.13.9，test_environment 和 test_startup_contract。先复现 v1 拒绝 v2 正例及缺少环境解析器，再通过声明、加载与文档副本测试。模板端实际加载待联验。

## 02

test_environment.Generated 3 项通过。真实临时 Git 源含假私有文件，先复现仍依赖 .env.test，修复后验证平铺提交树、子目录忽略失效、强制跟踪、Git 故障和旧声明写前拒绝。Docker 发布和六模板实测待验。

## 03

test_environment、test_startup_contract 共 10 项通过。复现缺少 env 入口、未创建三环境、同库与共享令牌缺失、同步中断无法恢复。修复后在 Git 克隆、CRLF 手改与改名冲突、未跟踪私有状态、密钥丢失及重复执行通过。中断用待办记录模拟。

## 04

test_environment.Generated.test_add_and_upgrade_preserve_local_and_business_inputs 通过。隔离 Git 提交中追加算法，再引入框架配置并 finalize。保留自定义业务声明、注释和本机配置。真实应用 d6a4240 和 Agent c667693 双人克隆追加通过，覆盖两端各自端口、密码和派生桥接地址。真实库迁移历史待验。

## 05

开发与生产生成文件隔离测试通过。应用 e9b20e87、Agent eb916011 早期 Git 导出通过 Java/Python 配 React 和 Agent、轻量子路径、独立 SQLite Agent、纯前端与两个平铺服务。修复旧 Cookie 字段和服务名称锚点，平铺 .gitignore 去重打乱顺序问题可复现。Python + React /tools/ 的默认与自定义端口（17040、17041）均通过，开发和生产分别改坏映射、Cookie 路径、内部端口，12 次体检均拒绝。无本机 Docker CLI，未构建镜像或启动容器。外部桥接地址改用进程可选透传，平台另报 WSL Compose 合并通过。

## 06

Windows Python 3.13.9 离线及隔离用例通过。test_environment、test_environment_compose、test_startup_contract 16 项，另通过 PowerShell 和 Git Bash 入口、test 独立文件两项。回环 HTTP 替身核验 IDE 匹配、冲突及禁止停止，脚本替身验证按锁更新、重复和独立失败。Windows 空闲端口误报已复现，增加连接等待后空闲、无响应和 IDE 两项通过。端到端真实启动、PID 复用、Linux 原生和首登待验。

## 07

先复现旧入口和缺少第五个 Skill，再通过 test_assets 七项。核对新增指南、服务分层及五个 Skill 的脱敏入口。未执行全局安装。

## 08

### 分阶段联验

下列记录补充 01–07 早期结果。各轮使用当时的模板提交，不代表最终版本全矩阵重跑。初始化器范围 `918097a..713ce6c`，执行环境为 Windows、Python 3.13.9、Windows PowerShell 5.1 和 Git Bash。

| 验收 | 可复核的本仓证据 | 仍需独立验证 |
| --- | --- | --- |
| A1、R2-3 | 02、05 的公开树与 Compose 测试。修正 Java 应用名、Python 环境键、React 代理锚点。开发选 development，部署只引用镜像。平台另报 WSL 合并通过 | 镜像逐层、正式发布包、真实容器启停及外部目标挂载 |
| A2、R2-2、R2-3 | 应用 `3782c5d`、Agent `d4e1e42`，按 `461de99` 修正生成脚本。Java、Python 分别配 React 和 Agent，另测轻量 Agent。各用一个平台专库，后端先行再由 Agent 准备，同组目标文件的数据库标识一致 | 反向登记、预建域、历史漂移、只读冷启动和 systemd 由平台与模板侧联验 |
| A3、R2-1、R2-2、R2-4 | 使用预置目标、本机回环动态端口和进程注入，首管文件仅交给负责服务的 prepare。开发准备与常驻挂载路径一致，权限分开 | 交互内网确认与取消、断连并发、中断恢复和跨容器路由 |
| A4 | `b6f49ae` 和 `6bf1c34` 六份真实声明校验。芯境五种宿主分别核对本地登录和芯境登录。轻量缺省首访策略和一次 Windows 改名拒绝在修复后单独重跑通过 | 真实 Oracle、TLS、跨入口逐值对照与部门网络 |
| A5 | 应用 `f3de5ad`、Agent `6bf1c34`，设置 PROJECT_INIT_PAIRED_SOURCES 后执行 `test_environment_integration`。Java、Python 两种宿主均完成甲追加、乙拉取、各自同步，保留自定义 Docker 过滤、各自密码及端口，桥接随动。升级差异组 16 项通过 | 两份克隆同时启动、自然语言入口实装 |
| A6、R2-4 | 三个专库项目在 `/tools/` 下执行 `dev.ps1 start local -services agent -json`。核对依赖、check、status、重复启动复用 PID、stop 及停止状态。IDE 识别用回环替身。见下方 React 记录 | 真正的 IDE 进程、Linux 原生、整组 UI 登录、模型和对话 |
| A7 | `713ce6c` 的 `test_environment.Generated.test_root_git_diagnostics_are_actionable_and_redacted`。平铺项目三种 Git 失败 × update、check、start × 文本和 JSON，18 例均拒绝且区分原因。索引和文件不变，未知私有文件名不输出。正常提交树、缺 Git 根及子目录忽略另测 | 原用户工作区具体报错原因未复现，不推断 |

### 复验与限制

- 新建纯 React 项目用应用 `b6f49ae`，公开路径 `/tools/`。PS 7 的模块路径传给 Windows PowerShell 5.1 后，安装已完成却找不到 Get-FileHash。隔离模块路径后离线安装通过。首次安装后一次根健康探针失败，受管停止成功。再次启动、同一 PID 复用、检查和停止均通过。首次探针失败原因仍未定位，不放宽身份验证。
- `54537ce` 的脚本改动和 Git 根目录保护在提交前运行 55 项通过，新增 Git 诊断后针对性复验 12 项通过。两组有重复，不合计为完整套件。未修改已安装 Skill，未推送、发布、迁移存量或操作生产。真实服务已停止，平台负责专库回收。
- 本仓[开发自审](self-review.md)与平台独立评审分开。

## 初审后固定版本复验

2026-12-29，Windows、Python 3.13.9、Node 24.18.0。初始化器 `41b847b`（含 `f7678ad`、`b4e67e0`），应用 `cfab952`，Agent `df15655`。此轮按[初审编号](review.md#实施方回归记录初审后待独立复审)复验，单列于历史阶段记录之后。

1. 在本轮隔离目录创建两份本地 Git 副本，核对 HEAD 后配置同一份相对来源文件，source_mode 为 local。PROJECT_INIT_SOURCES、PROJECT_INIT_PAIRED_SOURCES、PROJECT_INIT_DEVELOPMENT_SOURCES、PROJECT_INIT_XINJING_SOURCES 均指向该文件。设置 PYTHONPATH 包含 skills/biz-init/scripts 和 tests，TEST_BASH 指向 Git Bash，启用 UTF-8 和禁止字节码缓存。
2. 执行 `python -B -m unittest discover -s tests -v`，164 项，162 通过、0 失败、0 错误、2 跳过，耗时 1118.211 秒。真实 Git 源覆盖 Java 和 Python 双人克隆、追加、芯境与开发 Compose 生成。更早一次分项试跑期间初始化器脚本发生变动，Python 追加因宿主保护被拒绝，已在本轮固定版本重跑通过。
3. 跳过项要求无 .git 的公开目录夹具。用应用同一提交 git archive 导出 react-frontend-template，切换 PROJECT_INIT_PAIRED_SOURCES 至目录夹具，运行 `python -B -m unittest test_light.LightDeliveryTests.test_both_proxy_modes_and_shell test_light.LightDeliveryTests.test_modified_proxy_import_is_not_a_slot -v`，两项均通过。
4. 本轮只使用离线模板、隔离项目、交互与服务替身及本机回环探针。未执行全局安装、生产操作、真实库或 Linux 原生全链路。R09、R10 未覆盖部分保持待验。

## 二轮后 R04 局部交互复验

2026-12-29，Windows、Python 3.13.9，初始化器 `be0782c`。保留 [Carbon 二轮评审](review.md) 原文。以下是实施方离线复验，独立增量复审由平台另行安排。

- 在 `2c18f1c` 先用 `startup.local(..., apply=True)` 预置双端配置，再以交互替身选择 backend 和 frontend。输入非默认主机触发 shared configuration conflict，只输入密码则后续全量检查报告 Agent 缺 DATABASE_PASSWORD。另复现未选端部分文件缺少基线时，若把未写入的生成项标记为已建立，会误报密钥丢失。
- 修复后 `test_startup_scripts.SharedTerminal` 八项通过。校验五项连接建议可替换、仅填密码、已有密码复用、进程值不落盘、同值手改保留、分库隔离、冲突和单边显式空值零写入、局部文件的记录与实际写入一致。检查未选服务没有被调用，输出及记录不含测试口令。已有端口联动、空克隆基线与无派生账号单问用例继续通过。
- 真实导出使用本地 Git 固定应用 `1fc0f36` 和 Agent `df15655`，仅文件协议。分别新建 java-react 和 python-react 带 Agent 的 `/tools/` 项目，验证新建后改连接、克隆后执行 `env --apply --json` 再只填口令、空克隆首次录入三种起点。通过生成项目的 `scripts/startup.py` 运行交互 start，选 backend、frontend，随即全量 check。六组均只询问一次密码，双端同步、启动范围、待填记录及检查结果均符合预期。工具检查、安装、终端输入、进程状态和服务动作使用替身，未启动真实应用服务或连接数据库。
- 相关离线回归 `python -B -m unittest test_environment test_startup_scripts test_runtime_scripts test_startup_cli test_startup_contract test_environment_compose test_assets test_python_version test_lock_sync test_cli.IntegrationTests.test_agent_services test_template_diff -v` 共 85 项通过，0 跳过，包含上述八项。PYTHONPATH 包含 skills/biz-init/scripts 与 tests，TEST_BASH 指向 Git Bash，PROJECT_INIT_SOURCES 和 PROJECT_INIT_PAIRED_SOURCES 使用平台相对来源配置，执行时应用和 Agent 的 HEAD 分别为 `7ddcabd` 和 `97db061`。本轮按变更范围运行，未重跑完整矩阵，不改变 R07–R10 边界。

## 第三轮代码复审与平台补证

2026-12-29，[Carbon 第三轮复审](review.md#评审摘要)对交付提交 `049c24d`（代码 `be0782c`）的结论为**代码评审通过，验收待完成**。R04 复验通过，未解决代码阻塞项为零。以下补录[平台三仓集成复验](https://github.com/VictorW-peng/ai-agent-platform/blob/7cc36614600cab2e11c3cccc2d7c35bcd0bd6cb1/docs/workflows/project-environment.md#三仓集成复验)，按执行方式分别记录。

### Windows 真实运行（平台 `ca1b245`）

初始化器 `be0782c`、应用模板 `7ddcabd`、Agent `97db061`。平台分别生成 Java 17 和 Python 两种带前端及 Agent 的项目，使用本地依赖缓存、两个 PostgreSQL 17.12 新空库及预置的目标批准文件和首管文件。局部启动直接调用生成的 Python 调度器，模拟终端录入。其余项目命令通过 `dev.ps1` 执行，服务、数据库和浏览器均实际运行。

1. 两个项目各执行 `update`。依赖安装完成，后端和 Agent 均报告缺少数据库密码。
2. 局部启动 `backend,frontend`，每个项目仅录入一次专库连接，后端和 Agent 均保存。随即执行全量 `check`，三端通过，未选的 Agent 仍处于停止状态。
3. 整组启动复用前端和后端原 PID，Agent 使用相同的登录和数据库标识接入。HTTP 和 Chromium 登录、缺模型时禁止发送均通过。Git 工作树干净，停止后复查无运行服务。

### 模拟对照与 Git 根目录检查（平台 `400e88e`）

- 在**局部启动模拟对照**中，平台固定应用模板 `7ddcabd` 和 Agent `97db061`，分别用初始化器 `2c18f1c` 与 `be0782c` 验证已有双端 `.env.local` 的 Java、Python 组合。直接调用生成的调度器，使用真实文件、配置解析和 Git 检查，模拟终端、工具及服务动作。旧版修改建议地址时中止，仅填密码后全量检查报 Agent 缺密码。修复后两种输入均只问一次密码，两端连接一致，全量检查通过。再次执行无重复提示，未启动 Agent。两端已有库名冲突时无写入、无启动。
- 为验证**缺少有效 Git 根目录**时的行为，平台从初始化器 `be0782c` 的生成项目仅复制公开声明、样例和脚本，建立不含 `.git` 的独立副本。分别执行 `check`、`start`、`update`，三项均返回 `git_root` 和退出码 1，文件清单及内容不变。未调用部署入口。这三项与此前其他 Git 拒绝场景的 15 次检查分列。

### 验收边界

R07 的角色必需键校验与旧资产清理、R08 的分库追加选项仍是非阻塞建议。R08 的 `template-finalize` 本机冲突结构化输出已复验通过。R09、R10 仍待补证。上述 Windows 实测覆盖该版本的局部与整组启动，预置批准文件未验证真实内网终端核准、取消及路由切换。最终固定组合的回归、Linux 原生八命令、镜像分层与容器挂载启停、双克隆并跑、真实 IDE 共存及纯前端首次探针偶发失败等仍按平台清单核对。各阶段证据独立保留，不合算为最终验收通过。

## 本机开发验收

2026-12-30，用户确认本轮按业务开发可用范围结束。工单的勾选项记录有实测依据的结果，原始测试设计保留用于追溯。本次未覆盖的场景不作通过结论。

初始化器 `374aa5e`、应用模板 `7ddcabd`、Agent `c4bcaef` 生成五种网页组合。在 Windows 上使用独立 PostgreSQL 17.12 专库，五组均通过首次启动、浏览器登录、重复启动复用进程和停服后重启。三组带 Agent 的工程验证了缺模型时禁止发送。

WSL 使用同一初始化器和应用模板，Agent 换为只补文档的 `c14f0cf`。五组工程通过源码启动、HTTP 登录及重复启动。停服后根命令误报端口冲突的问题另在初始化器 `6075619` 修复，回归使用回环 HTTP 探针，未重跑五组全流程。

`a04d2d5` 的五个 Skill 已在 Windows 安装并逐文件核对。使用默认 Git 来源（应用 `a40a8bc`、Agent `100439f`）生成独立 Agent 后，根命令启动到 healthy，健康端点和 `/api/app` 返回 HTTP 200，重入复用 PID，检查和停止正常，Git 工作区干净。同版 Python + React + Agent 仅复核生成结果和私有文件隔离。探针、目录来源补测与依赖断言修正见[模板适配记录](../template-env-sync/verification.md)。

平台原始记录见[跨仓组合](https://github.com/VictorW-peng/ai-agent-platform/blob/7cc36614600cab2e11c3cccc2d7c35bcd0bd6cb1/docs/workflows/project-environment.md#三仓集成复验)、[WSL 源码运行](https://github.com/VictorW-peng/ai-agent-platform/blob/7cc36614600cab2e11c3cccc2d7c35bcd0bd6cb1/docs/workflows/project-environment.md#本机-linux-复验)和[模板入口](https://github.com/VictorW-peng/ai-agent-platform/blob/7cc36614600cab2e11c3cccc2d7c35bcd0bd6cb1/docs/workflows/project-environment.md#独立模板更新与-agent-联调)。

## 后续专项

- [ ] R09　分版本的启动、追加、配置同步已验证。五个 Skill 的完整自然语言流程、双克隆并跑与跨版升级仍需专项验证。
- [ ] R10　Linux 全部命令、IDE 实例共存、首次前端探针稳定性、真实内网核准和全组合镜像托管仍需专项验证。
- [ ] R07、R08 的非阻塞建议保留原记录，涉及声明删键校验及分库追加参数。
