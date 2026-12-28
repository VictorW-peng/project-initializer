# 评审记录

## 评审摘要

- 当前轮次　1 / 3（无追加授权轮次）
- 本次操作　首次评审
- 评审结论　**评审未通过**（适用于提交 `a563c7c554a83308b2a169a4ec5ec9e683bff87b`，比较基准 `main` `66dc8e6cbbc01bc455769cae415fc9dfd57ed88e`，工作区在评审前干净）
- 未解决阻塞项　6 项（`R01`、`R02`、`R03`、`R04`、`R05`、`R06`），其中待复验 0 项
- 非阻塞建议　3 项（`R07`、`R08`、`R09`）
- 必要验收　0 / 11（`A1`–`A11` 完整端到端通过数 / 总数；明确取消项 0 项；本仓接缝受阻塞影响项 7 项：`A1`、`A2`、`A3`、`A6`、`A8`、`A10`、`A11`；本仓离线接缝已过但缺平台与模板真实联验项 4 项：`A4`、`A5`、`A7`、`A9`；全部 `A1`–`A11` 真实运行证据缺口单列于下节，未验项不记通过）
- 下一步　交回本仓原实施方按 `R01`–`R06` 在原范围内完成最小修复并补齐本仓定向回归证据，随后进入第 2 轮增量复审；待三仓实现评审均收敛后，由平台统一执行固定提交版组合联验。

## 问题记录

| 编号 | 等级 | 状态 | 依据与触发条件 | 影响 | 验证方法 |
|---|---|---|---|---|---|
| `R01` | P0 | 待修复 | `skills/biz-init/assets/templates/scripts/startup.py:27-30,66-68,91-104,393-400`；契约见工单 `04`–`06`、`design.md` 第 2–3 节及两模板仓全部 6 套组件的 `scripts/windows/common.ps1:4`、`project.ps1:4`。在真实 Windows PowerShell（`OS=Windows_NT`）运行派生项目 `setup.ps1`、`install.ps1`、`check.ps1` 或 `dev.ps1 start`，或仅通过 `JAVA_HOME` 提供 JDK 17 时触发。 | `tools_env()` 剥离了系统变量 `OS`，导致所有服务子进程（`install`/`check`/`prepare`/`start`）在 `common.ps1:4` 因 `$env:OS -ne 'Windows_NT'` 抛 `Use the Linux entrypoints on this operating system` 返回 1（`mvn.cmd` 亦依赖 `OS`）；`has_tool()` 忽略 `JAVA_HOME` 导致非 `PATH` JDK 17 被误判缺失或错版。 | 在 `TOOLS` 白名单补齐 `OS`（及无敏感 Windows 基础运行变量，保持白名单隔离），`has_tool()` 对 `java`/`javac` 优先解析 `JAVA_HOME/bin`。在 Windows 用含真实 `common.ps1` 的组件覆盖 `setup`、`install`、`check`、`prepare`、`start` 及仅设 `JAVA_HOME` 用例，同时断言私密变量不跨角色或向 `install` 泄露。 |
| `R02` | P0 | 待修复 | `skills/biz-init/scripts/project_init/light.py:98-126`（尤其 `115`、`121-125`）、`doctor.py:423`；契约见工单 `08`、`11`、`12` 与 `../docs/platform/contracts/project-startup.md`「模板升级与业务扩展」及「首建、升级和恢复」。使用当前 Agent 仓已提交版（已将业务扩展拆至 `app/business/light_extensions.py`、`api.py` 业务路由改为 `operation_id=query.name`）或含首管改造工作树（移除 `db/initialize_admin.sql`、`db/link_admin.sql`，改用 `app/bootstrap_admin.py`、`app/business/light/bootstrap_admin.py`、`app/business/light/db/versions/0003_reserve_member_id.py`）执行 `new --base react-frontend --capabilities agent`（含芯境与无芯境）、纯前端 `add agent` 或 `doctor` 时触发。 | `light.py:121-125` 强制正则统计 `api.py` 中 14 个字面量 `operation_id`（实际固定身份操作为 13 个），导致所有轻量应用新建、追加与体检报 `app/business/light/api.py 应提供 14 个独立应用操作` 失败（本次跨仓矩阵实测 9 处失败）；`light.py:115` 强制要求旧 `db/initialize_admin.sql`，将在 Agent 首管改动提交后继续阻断新版轻量项目装配与体检。 | 最小修复：区分新版启动项目（`"startup" in manifest`）与存量旧项目只读体检；新版核对 `app/business/light/api.py` 精确无重复提供 13 个固定身份管理 `operation_id`、保留名冲突拦截与 `operation_id=query.name` 动态扩展钩子，核对 `app/bootstrap_admin.py`、`app/business/light/bootstrap_admin.py`、`app/business/light/db/versions/0003_reserve_member_id.py` 及 `app/business/agent.py` / `light_extensions.py` 合法扩展接线（允许默认第 14 个台账操作或自定义扩展，不执行来源代码），存量项目保留原只读检查。用两模板仓提交版补跑 `test_light`、`test_xinjing`（含芯境与无芯境）及缺件负例。 |
| `R03` | P0 | 待修复 | `skills/biz-init/assets/templates/scripts/startup.py:247-279,347-349,435-437,456`、`skills/biz-init/scripts/project_init/common.py:13-18`、`skills/biz-init/assets/templates/project/gitignore:1-24`；契约见工单 `06`、`08`、`design.md` C2–C4 及 Agent 仓 `backend/startup.json`、`backend/app/framework/db/target.py:15-29`。在轻量应用或配置了 `POSTGRESQL_DATABASE_URL` 的 Agent 项目未手写 `DATABASE_TARGET_FILE` 时运行 `setup`、`check`、`dev start` 或 `setup --target compose` 触发。 | Agent 无公开 `.env.<E>`，其 `startup.json` 将 `DATABASE_TARGET_FILE` 声明为 `blocking` 且 `app.startup check` 要求该变量非空；根 `startup.py` 既未注入默认受忽略相对路径（如 `.startup/<env>.json`），又在 `collect()` 第 348 行跳过采集与落盘，随后 `self.installed()` 调用 `service.{ps1,sh} check` 被 `Blocked("DATABASE_TARGET_FILE")` 拒绝并返回 1（输出被吞为 `not_installed or service check failed`），容器模式亦缺该项；同时 `.startup` 未纳入 `common.py:BLOCKED` 与根 `.gitignore`。 | 为启用 PostgreSQL 的 `agent` 在未显式配置 `DATABASE_TARGET_FILE` 时提供一致的服务内受忽略默认路径（如 `.startup/<env>.json`，覆盖原生 `check`/`prepare`/`start` 及 `setup --target compose` 落盘），并将 `.startup` 加入 `common.py:BLOCKED` 与 `templates/project/gitignore`。验证全新轻量应用免手写 `DATABASE_TARGET_FILE` 可通过真实服务侧 `check`，且 `.startup/local.json` 被忽略、误跟踪时 `doctor` 报错。 |
| `R04` | P1 | 待修复 | `skills/biz-init/scripts/project_init/template_diff.py:187-196,199-202,288-303,344,648-656`；契约见工单 `11`、`spec.md` S24–S25、`design.md` 第 6 节与 `P0-5`、`AGENTS.md`。在以下任一升级路径触发：(1) 上游 Agent 新增任意轻量迁移或受管文件（如 `0004_*.py`）后执行 `template-diff`/`sync`；(2) 上游删除未改的 `light_managed` 普通文件后执行 `diff`/`sync`/`finalize`；(3) 保留已定制轻量文件或人工合并框架冲突并通过体检后执行 `template-finalize`；(4) 上游误改 Python 后端已发布修订 SQL `src/app/db/startup/*.sql`。 | (1) `_light_files()` 硬编码 v1 的 19 个文件名，新增任何轻量迁移都会抛 `ValueError` 使只读 `template-diff` 直接崩溃；(2) 第 289 行在 `target_entry is None` 时一律报 `light_ownership_changed`，无法自动删除未改旧文件，且手工删除本地文件后 `finalize_component` 重跑 `diff` 仍命中 `not target_entry` 永久死锁；(3) `finalize_component` 第 652 行要求 `comparison["conflicts"]` 为空，迫使用户必须抹除所有定制（`custom_light_file` / 人工合并后的 `modified_in_both`）才能推进 `source_commit`；(4) `_published()` 漏掉 Python 实际执行的 `src/app/db/startup/[0-9]+.sql`（及 `objects-[0-9]+.json`），`migration_additions` 漏计 Java `/db/framework/`。 | (1) `_light_files()` 改为校验 `app/business/light/` 下的精确相对文件路径（禁通配符、越界、目录和大小写碰撞），越界项在 `diff` 列为冲突并阻断写入而非崩溃；(2) 区分非修订受管文件的上游删除与归属变更，未改文件允许 `safe_sync["delete"]`，已删文件复查计为 `unchanged`；(3) `finalize_component` 阻断 `write_blocked`、未同步 `safe_sync`、未对齐 `startup.json`/`template.json`、`staged_change` 与未决归属异常，允许保留定制且通过 `doctor` 的项目完成收尾；(4) `_published()` 覆盖 `src/app/db/startup/` 已发布 SQL/对象清单，`migration_additions` 纳入 `/db/framework/`。补双提交三方测试逐项断言。 |
| `R05` | P1 | 待修复 | `skills/biz-init/assets/templates/scripts/startup.py:297,318-335,342-375,448-450,507`、`skills/biz-init/scripts/project_init/xinjing.py:21-26`；契约见工单 `08`、`09`、`design.md` C2 与第 3、5 节及 Agent `light/settings.py:106`。(1) `React + Agent + xinjing` 运行 `setup/check --target compose`；(2) 本机 `agent/.env.local` 含宿主回环 `OPENAI_BASE_URL` 时运行 `setup --target compose`，或在交互 `setup --target compose` 输入回环地址，或纯前端以 `FRONTEND_CONTAINER_API_PROXY_TARGET` 运行 `setup --target compose`；(3) Java/Python 在 `.env.<E>.local`、`.env.private` 或 `.env.local.compose.local` 设置 `XJ_FIRST_VISIT=base_role` 且未设 `XJ_BASE_ROLE_KEY` 时运行 `setup`/`check`。 | (1) `deploy/compose.dev.yaml` 不为 `agent` 设 `XJ_FIRST_VISIT`，而 `resolve()` 预先内存填入 `"pending"` 使 `collect()` 漏写 `.env.local.compose.local`，`check --target compose` 误报通过，容器启动即因缺 `XJ_FIRST_VISIT` 失败；(2) `collect()` 在 `compose` 模式未检查 `reachable()`，会将本机回环 `OPENAI_BASE_URL` 或交互误输回环地址写入 `.env.local.compose.local` 并在重跑时因 `invalid()` 为空跳过重问而锁死；纯前端仅传 `FRONTEND_CONTAINER_API_PROXY_TARGET` 时不创建 `.env.local.compose.local` 导致自检失败；(3) Java/Python `startup.json` 未声明 `XJ_FIRST_VISIT`，`resolve()` 仅读原生 `os.environ`，忽略私有文件中的 `XJ_FIRST_VISIT=base_role`，使 `XJ_BASE_ROLE_KEY` 阻塞校验失效。 | (1) 轻量芯境在 `compose` 模式未显式指定时确保写入或注入 `XJ_FIRST_VISIT=pending`；(2) `collect()` 在 `compose` 模式复用本机私有值前过滤 `not reachable()` 的地址，交互输入与既有容器来源均校验 `reachable()`，纯前端 `setup --target compose` 确保落盘 `.env.local.compose.local`；(3) `resolve()` 按当前 `target` 合法来源顺序解析并校验会话服务的 `XJ_FIRST_VISIT`（限 `pending`/`prelinked`/`base_role`）后再计算 `conditions()`。补 `test_startup_scripts.py` 对应负例与往返用例。 |
| `R06` | P1 | 待修复 | `skills/biz-init/assets/templates/scripts/startup.py:347-376`（`Service.collect`）；契约见工单 `06`、`spec.md` D5、`design.md` 第 4 节及 `../docs/platform/contracts/project-startup.md`「数据库生命周期」（「test 默认 validate，向导确认独立后才写 auto，无法确认的测试库只校验」）。在交互终端对含 PostgreSQL 服务的新项目首次执行 `setup.ps1 test` / `setup.sh test` 时触发。 | 三套模板服务在 `test` 环境未收到 `DATABASE_MIGRATION_MODE` 时均默认 `validate`；因 `DATABASE_MIGRATION_MODE` 在 `startup.json` 为 `optional`，`collect()` 直接跳过，从未询问测试库是否独立也未写入 `DATABASE_MIGRATION_MODE=auto`，导致独立空测试库按向导完成 `setup test` 后执行 `dev start test` 因 `validate` 阻塞且无引导入口。 | 在 `Service.collect()` 中，当 `env == "test"`、`target == "native"`、`storage == "postgresql"` 且未显式配置 `DATABASE_MIGRATION_MODE` 时：若有交互终端则询问确认是否为独立测试库，确认后写入 `DATABASE_MIGRATION_MODE=auto`，否认或无交互终端则保持默认 `validate`（不挂起）。在 `test_startup_scripts.py` 覆盖交互确认写入 `auto`、否认保留默认及非交互不等待三条路径。 |
| `R07` | P2 | 建议 | `skills/biz-init/assets/templates/scripts/startup.ps1:8-11`。Windows 存在系统 `py.exe` 启动器但 Python 3.13.x 仅通过 `uv`/便携目录配置在 `PATH`（未写入注册表）时运行根 `*.ps1` 脚本。 | `startup.ps1` 只要检测到 `py.exe` 就固定调用 `py.exe -3.13`，不会在 `py.exe -3.13` 找不到解释器时回退尝试 `PATH` 上的 `python.exe`（`startup.py` 首行本身已校验 3.13.x）。 | 可先探测 `py.exe -3.13` 可用性，不可用时回退 `PATH` 上的 `python.exe` 并交由 `startup.py` 校验 3.13.x。 |
| `R08` | P2 | 建议 | `skills/biz-init/assets/templates/scripts/startup.py:30,402-412`。对 `python-service` 或 `algorithm` 设置 `SERVICE_VENV` 或仅以 `cli` 模式安装后运行根 `check`。 | `TOOLS` 已保留 `SERVICE_VENV`，但 `Service.installed()` 仍固定检查 `.venv-windows` / `.venv` 且未核对 `.service-mode == "http"`，与 `dev.{ps1,sh}` 原有语义存在细微偏差。 | 在 `Service.installed()` 中对 `python-service` 兼容 `SERVICE_VENV` 并检查 `.service-mode` 为 `http`。 |
| `R09` | P2 | 建议 | `skills/biz-init/scripts/project_init/startup.py:48-54`、`skills/biz-init/scripts/project_init/cli.py:170-176`。对桥接/独立 SQLite `agent` 执行 `new --dry-run`，或执行 `add algorithm --dry-run`。 | `describe()` 未按当前装配常量过滤 `agent` 的 `inputs` 和 `database`（SQLite/桥接预览仍展示 `database: "postgresql"`）；`add algorithm --dry-run` 对无库算法服务仍输出通用登录与新增域迁移提示。 | 按 `plan` 确定的固定维度（`role`/`light`/`bridge`/`login_mode`/`session_owner`）过滤预览 `inputs` 与默认存储说明，`add` 预览仅在新增组件含数据库或影响会话时输出对应提示。 |

### 阻塞项最小修复与定位补充

- **`R01`（`skills/biz-init/assets/templates/scripts/startup.py`）**：
  - 位置：第 27–30 行 `TOOLS` 集合、第 91–104 行 `has_tool()`。
  - 最小修复：向 `TOOLS` 增补 `"OS"`（以及 Windows 工具链所需非敏感系统路径/架构变量 `"PROCESSOR_ARCHITECTURE"`、`"PROGRAMW6432"`、`"COMMONPROGRAMFILES"`、`"COMMONPROGRAMFILES(X86)"`、`"COMMONPROGRAMW6432"`，严禁改为继承全量 `os.environ`）；`has_tool()` 对 `java`/`javac` 在 `os.environ.get("JAVA_HOME")` 存在时优先检查 `Path(JAVA_HOME) / "bin" / name`（Windows 含 `.exe`）。
- **`R02`（`skills/biz-init/scripts/project_init/light.py`、`doctor.py`）**：
  - 位置：`light.py` 第 98–126 行 `check_service(backend, errors, *, startup=False)`，`doctor.py` 第 423 行调用处传入 `startup="startup" in m`。
  - 最小修复：
    1. 固定身份集合定义为 13 项：`{"login", "me", "logout", "changePassword", "members", "roleOptions", "createMember", "setRoles", "setStatus", "roles", "permissions", "createRole", "setPermissions"}`。
    2. 当 `startup=True`（或检测到动态扩展结构）时：校验 `app/business/light/api.py` 的应用路由区精确包含这 13 个无重复字面量 `operation_id`，且包含 `operation_id=query.name` 动态业务路由与保留操作名冲突校验；校验首管受控文件（兼容已提交的过渡态与 Agent S3 移除 `db/initialize_admin.sql`、`db/link_admin.sql` 后的正式态：当 `startup=True` 且存在新首管入口或不存在旧 SQL 时，核对 `app/bootstrap_admin.py`、`app/business/light/bootstrap_admin.py`、`app/business/light/db/versions/0003_reserve_member_id.py`；注意在 Agent S3 工作树尚未提交前，需留意两仓提交对齐时机，避免在旧提交上误拦或在正式提交上放行缺失首管模块）；同时静态校验 `app/business/agent.py` 与 `app/business/light_extensions.py`（若保留默认扩展则静态核对 `BusinessQuery` 声明，允许业务合法自定义扩展，绝不导入或执行项目代码）。
    3. 当 `startup=False`（存量无 `startup` 标记项目）时：保留原有 `db/initialize_admin.sql` 与 14 项字面量操作的只读体检兼容。
- **`R03`（`skills/biz-init/assets/templates/scripts/startup.py`、`common.py`、`templates/project/gitignore`）**：
  - 位置：`templates/scripts/startup.py` 第 247–286 行、第 347–350 行、第 435–437 行；`common.py` 第 13–18 行；`templates/project/gitignore`。
  - 最小修复：当 `self.role == "agent"` 且 `storage == "postgresql"` 且用户未在进程或私有文件提供 `DATABASE_TARGET_FILE` 时，使用默认相对路径 `f".startup/{self.env}.json"`（原生模式注入子进程并在 `setup` 时按需写入私有文件，`compose` 模式在 `setup --target compose` 写入 `.env.local.compose.local`）；在 `common.py:BLOCKED` 增加 `".startup"`，在 `templates/project/gitignore` 增加 `.startup/`。
- **`R04`（`skills/biz-init/scripts/project_init/template_diff.py`）**：
  - 位置：第 187–202 行、第 288–303 行、第 344 行、第 648–656 行。
  - 最小修复：`_light_files()` 改为校验精确相对路径位于 `app/business/light/` 下且无通配符（`*`/`?`/`[`）、无目录项；第 288–303 行对 `base_entry` 在 `old_light` 且 `target_entry is None`（非 `_published` 修订文件）按标准三方删除处理（本地已删为 `unchanged`、未改为 `safe_sync["delete"]`、已改为删除冲突）；`finalize_component` 不因保留定制（`custom_light_file` 或已完成人工合并的 `modified_in_both`）永久报错，仅阻断 `write_blocked`、未执行的 `safe_sync`、未对齐的 `startup.json`/`template.json`、`staged_change`、越界/归属不明冲突及 `doctor` 错误；`_published()` 增补 `re.fullmatch(r"src/app/db/startup/(?:[0-9]+\.sql|objects-[0-9]+\.json)", path)`，第 344 行 `migration_additions` 增补 `"/db/framework/" in f"/{inner}"`。
- **`R05`（`skills/biz-init/assets/templates/scripts/startup.py`、`xinjing.py`）**：
  - 位置：`templates/scripts/startup.py` 第 297、318–375、448–450、507 行；`xinjing.py` 第 21–26 行。
  - 最小修复：轻量芯境在 `compose` 下补齐默认 `XJ_FIRST_VISIT`（由 `xinjing.compose` 或 `setup --target compose` 写入 `.env.local.compose.local`）；`collect()` 在 `compose` 复用 `environment_private`/`private` 时跳过 `not reachable(key, value)` 的项，交互采集和既有容器来源均校验 `reachable()`，纯前端 `setup --target compose` 确保写入 `.env.local.compose.local`；`resolve()` 按当前 `target` 来源顺序从 `layers` 解析会话服务的 `XJ_FIRST_VISIT` 并校验其属于 `("pending", "prelinked", "base_role")`。
- **`R06`（`skills/biz-init/assets/templates/scripts/startup.py`）**：
  - 位置：第 347–376 行 `Service.collect()`。
  - 最小修复：在 `self.env == "test"`、`self.args.target == "native"`、`self.conditions()["storage"] == "postgresql"` 且 `"DATABASE_MIGRATION_MODE"` 未由任何来源显式设置时，若 `sys.stdin.isatty() and sys.stderr.isatty()` 则提示确认测试库是否为独立专库，确认后 `self.additions["DATABASE_MIGRATION_MODE"] = "auto"`；否认或非交互终端不挂起、不写入 `auto`。

## 验收缺口与跨仓核对

### 验收证据缺口（单列，未验不记通过）

1. **本仓需在修复后补齐的验证证据**：
   - Windows 真实模板脚本环境下的 `setup` / `install` / `check` / `dev start` 子进程调用验证（修复 `R01` 后结合真实模板 `common.ps1` 验证，替代仅使用无 `common.ps1` 的桩脚本）。
   - 两套模板仓对齐提交下的五种标准组合（尤其 `React + Agent` 轻量含芯境与无芯境）离线生成、追加与 `doctor` 复验（修复 `R02`、`R03` 后复跑 `test_light`、`test_xinjing`、`test_agent_composition`、`test_cli`）。
   - 轻量跨版增删文件、保留定制文件后 `template-finalize`、以及 Python 已发布 SQL 防改写三方升级单测（修复 `R04`）。
   - 开发容器回环地址隔离、轻量芯境容器 `XJ_FIRST_VISIT`、Java/Python 私有文件 `XJ_FIRST_VISIT=base_role` 校验及 `setup test` 独立测试库模式选择单测（修复 `R05`、`R06`）。
2. **平台与模板仓后续组合联验缺口（按平台计划在三仓代码评审后统一执行，不作为本次代码评审前置条件）**：
   - 原生 Linux Bash 环境下的派生项目 `setup.sh`、`check.sh`、`install.sh`、`dev.sh` 实测（当前本仓仅在 Windows PowerShell 与 Git Bash 下测试）。
   - Docker CLI / Docker Compose 可用环境下的 `deploy/compose.dev.yaml` 与 `deploy/compose.yaml` 构建、容器网络可达性、只读挂载及受控部署启动器实测（`A4`、`A5`、`A11`）。
   - 五种标准组合（`React+Java`、`React+Python`、`React+Java+Agent`、`React+Python+Agent`、`React+Agent` 轻量）连接真实 PostgreSQL 空库的首用登录、同版重启、第二位开发者接入、中断恢复、跨版本升级，以及三组带助手组合的「无模型提示/禁发」与「接通模型实际对话」验收（`A1`–`A11` 及 `P0-1`–`P0-5` 在线证据）。
   - 独立 Agent SQLite 持久化与业务后端 Oracle 既有 DBA 路径不受影响的联验（`A10`）。

### 跨仓契约核对结论

- 已只读交叉核对 `../docs/platform/contracts/project-startup.md`、`../docs/workflows/project-initialization.md`、`docs/startup.md`、`../app-project-templates/.scratch/project-startup/protocol-v1/` 及两个模板仓已提交公开声明：
  1. 本仓 `docs/startup.md`、`startup.schema.json`、`result.schema.json` 与平台契约及 `protocol-v1` 的角色职责边界一致（`project_meta` 双整数咨询锁、目标绑定与首管口令均由服务持有，根脚本仅离线检查并前台顺序调用 `service.{ps1,sh} prepare <E>`）。
  2. 影响本仓交付的跨仓接口失配已全部落入 `R01`–`R06`。
  3. 供平台主对话统筹参考的他仓只读观察（不计入本仓缺陷、不扩大本仓改动范围）：`app-project-templates` 当前 `HEAD`（`5e9fc2d`）中 `java-backend-template/startup.json` 与 `python-backend-template/startup.json` 在 `XJ_BASE_ROLE_KEY.when` 引用了 `"first_visit": ["base_role"]`，但未像 `agent-service-template/backend/startup.json` 那样将 `XJ_FIRST_VISIT` 本身声明进 `inputs[]`；此外 `java-backend-template/scripts/windows/project.ps1` 的 `check` 分支未像 Linux `service.sh` 那样校验 `.runtime/maven-inputs` 安装收据。

## 评审历史

### 第 1 轮 · 首次评审

- 比较基准与交付版本　目标分支 `main`（`66dc8e6cbbc01bc455769cae415fc9dfd57ed88e`），共同祖先 `66dc8e6cbbc01bc455769cae415fc9dfd57ed88e`，实施分支 `feat/project-startup` 提交 `a563c7c554a83308b2a169a4ec5ec9e683bff87b`（共 12 个提交，无未提交工作区改动）。
- 检查范围与证据　完整审阅 `.scratch/project-startup/{spec.md,design.md,tickets-draft.md,verification.md,issues/01..12}`、`AGENTS.md`、4 个 `biz-*` `SKILL.md`、`docs/{startup.md,cli.md,design.md}`、`docs/startup/*` 及全部 54 个变更文件（另关联核查未改但位于关键路径的 `light.py`、`common.py`、`manifest_exporter.py`）；只读交叉核对平台契约、改造计划、`protocol-v1` 及两模板仓当前已提交公开声明与脚本；在隔离临时目录运行离线标准库单测 35 项（通过）、Ruff 检查（除既有存量 `tests/test_cli.py` `F841` 外全过）、`git diff --check`（通过），以及基于两模板仓当前 `HEAD`（`5e9fc2d` / `a68c976`）的 `test_xinjing`、`test_dev_compose`、`test_light` 跨仓矩阵实测（复现轻量应用 9 处失败），并结合平台主对话同步的 Windows 真实装配与 Agent S3 首管改造证据逐项核实。
- 结论与依据　**评审未通过**（第 1 / 3 轮）。四个 CLI/模块入口的 Python 3.13.x 前置拦截（工单 01）、声明 Schema 校验与旧工程只读风险提示（工单 02）、受管字段身份定点派生与模板残留检测（工单 03）、桥接单次生成与双侧冲突检测（工单 07）、生产基础编排默认 `validate` 与迁移/首管凭据隔离（工单 09 静态部分）、Java/Python 追加助手保留身份与私有文件（工单 10）总体符合设计；但存在 3 项 P0（`R01`、`R02`、`R03`）和 3 项 P1（`R04`、`R05`、`R06`）阻塞缺陷，另有 3 项 P2 建议（`R07`–`R09`）及平台联验缺口（`A1`–`A11`）。交回实施方修复 `R01`–`R06`。


### 第 1 轮实施方补充 · 2026-12-29

下列 R01–R09 均为实施方修复证据，状态统一为**待复验**。保留 Carbon 首轮记录，独立复审与 A1–A11 平台验收未完成。

- **R01**　子进程白名单仅新增 OS，Java 与 javac 优先从 JAVA_HOME/bin 解析。Windows 的 test_windows_environment_and_native_common 从 Java 应用提交版取原始 common.ps1，配合记录动作的受控服务复验 install、setup、check、dev start 经 prepare 至 start，拒绝向安装及普通子进程传递无关秘密。test_java_home_without_path 用本机 JDK 17 且 PATH 不含 Java 验证。未据此声明六套组件均已真实启动。
- **R02**　用两仓提交版复现仅 API、抽屉入口的旧 14 项固定操作误报。新版静态核对 13 个固定路由、动态扩展及保留名检查、首管命令与 light_0003，旧版保留原只读规则。test_light、test_xinjing 与 test_cli.IntegrationTests.test_agent_services 一批运行 22 项，其中 20 项通过、2 项跳过。含普通与芯境五种组合、轻量追加、改名定制、重复操作、缺接线与缺文件负例，未执行扩展业务代码。
- **R03**　独立和桥接 Agent 无数据库输入或两个可选字段均为空时仍用 SQLite。选定 PostgreSQL 且没有指定路径时向服务提供 .startup/<环境>.json。原生与容器收集、显式覆盖、忽略规则和误跟踪拒绝已测。在独立临时目录生成真实 React + Agent，仅在该副本内以 UV_OFFLINE=true 用 service.ps1 install 按锁安装，向根 check.ps1 local -Services agent 提供不可达的测试地址，未指定目标文件。首次冷启动触发原 30 秒超时，仅将 Agent 检查时限调整为 180 秒，复验 32.1 秒返回 0，确认没有创建绑定文件。未访问数据库。
- **R03 开发编排**　测试核对 Java 与 Python 组件的 .runtime/targets → /app/.runtime/targets（UID 10001），以及 Agent 的 .startup → /service/backend/.startup。基础 Web 挂载只读，准备覆盖对相同目标只写一条读写挂载。镜像中的命令分别为 Java 入口参数 `prepare`、`sh scripts/container.sh /app/.venv prepare`、`.venv/bin/python -m app.startup prepare local`。部署方按实际容器路由核对 Agent 的 approved_routes，首次可省略 database_id。
  - 从派生项目根按实际服务依次执行 `docker compose -f deploy/compose.dev.yaml -f deploy/compose.prepare.yaml run --rm --no-deps backend` 和 `docker compose -f deploy/compose.dev.yaml -f deploy/compose.prepare.yaml run --rm --no-deps agent`。全部成功再执行 `docker compose -f deploy/compose.dev.yaml up -d`。禁止将准备覆盖用于常驻 up。
  - 独立或桥接 Agent 默认 SQLite，跳过 Agent 准备。若显式选 PostgreSQL，在上述各命令的基础文件后加入 `-f deploy/compose.agent-postgres.yaml`。芯境另加 `-f deploy/compose.xinjing.yaml`，只读挂载 XJ_PUBLIC_KEY_HOST_FILE 指定的单份公钥。准备文件始终最后加载。静态断言已过，本机无 Docker CLI，合并后挂载唯一性、权限、路由和跨容器持久性待平台实测。
- **R04**　双提交 Git 样例验证逐版精确清单、增量修订、未改文件删除、定制删除冲突、ledger 与非法清单拒绝、SQL 和对象清单不可变及 Java 修订提示。收尾重算三方差异，仅允许逐个用 `--verified-resolution <项目相对路径>` 声明确已处理并复验的定制冲突，拒绝冲突标记、未决路径及未合并声明。验收包含实际体检失败回滚，元数据成功路径使用受控体检结果。真实业务升级及恢复待平台联验。
- **R05**　验证首访策略按进程、私有来源和容器覆盖解析，base_role 激活必要输入，缺省轻量芯境策略写入容器文件。拒绝交互与容器回环地址，避免把宿主回环复制进容器，纯前端可将已校验的公开代理地址写入本地容器文件。
- **R06**　测试模拟交互同意、否认、非交互与显式模式。仅明确确认独立测试专库才写 auto，未确认时保留服务默认 validate。实际数据库目标确认由服务 prepare 完成。
- **R07**　用返回失败的临时 py.exe 模拟注册表无可用解释器，验证回退到 PATH 上的 Python 3.13，未改系统安装。
- **R08**　自定义 SERVICE_VENV 测试同一虚拟环境的 cli 标记被拒，http 标记通过。
- **R09**　追加预览核对默认 SQLite 与无库算法服务，不再给无库算法服务附加登录变更和迁移提示。

定向复验包括 test_startup_scripts 19 项通过，三方升级与预览、挂载和独立 Agent 5 项通过，各批有重叠。差异空白检查通过，Ruff 除 tests/test_cli.py 原有 F841 外无新增报告。

**工单 05 补充，待 Carbon 复核。** 平台联验发现 Java 首次配置只有密码提示。test_java_confirm_public_suggestions_before_password_and_rerun 先复现密码前 0 次分字段提示，改为逐项确认主机、端口、库名及账号后复验。确认非默认目标和角色仅写入私有覆盖、原公开文件不变、重跑不重置，进程与私有值优先，含认证和查询参数的地址不回显。非交互与 Java + React 提交版导出定向检查通过。实际库身份仍由服务在 prepare 核准。

**全量与补测。** Windows、Python 3.13.9、PowerShell、Git Bash，使用两个本地 Git 源的已提交内容。全量 `python -B -m unittest discover -s tests` 运行 156 项，150 通过、2 失败、4 跳过。两项 Git 镜像测试使用旧 main，缺少 startup.json，改用当前提交版测试源后与缺声明负例一起复验，3 项通过。补设 PROJECT_INIT_DEVELOPMENT_SOURCES，并用前端提交快照提供独立目录夹具，补跑 test_dev_compose 和 test_light 原跳过项，4 项通过。工单 05 新增交互用例、目标空值和附加负例另行复验。没有把分批结果计成一次全量重跑。未验证真实 Linux、Docker 运行、实际 PostgreSQL 和 Oracle、首管开通恢复、跨版本数据升级、生产身份交接、实际登录和对话，仍由平台协调。
