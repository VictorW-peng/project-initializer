# 评审记录

## 评审摘要

- 当前轮次　3 / 3（无追加授权轮次，终轮增量复审）
- 本次操作　增量复审
- 评审结论　**代码评审通过，验收待完成**（适用于提交 `1636fb62325142ce0cbf2472058b96acb87407ee`，比较基准 `main` `66dc8e6cbbc01bc455769cae415fc9dfd57ed88e`，本轮增量复审范围 `23f98ded91b333bab547bbdc78af2d90082daf9c..1636fb62325142ce0cbf2472058b96acb87407ee` 共 1 个提交，全分支累计 17 个提交，评审前工作区干净）
- 未解决阻塞项　0 项（首轮 `R01`–`R06`、工单 05 Java 公开建议确认补充项，以及第 2 轮后平台联验暴露的工单 04 / `R01` 关联根向导 Node 版本解析项 `R10` 均已修复并复验通过；待复验 0 项）
- 非阻塞建议　0 项待处理（首轮 3 项 P2 建议 `R07`–`R09` 已采纳并复验通过）
- 必要验收　0 / 11（`A1`–`A11` 跨平台全矩阵完整通过数 / 总数；明确取消项 0 项；失败项 0 项；本仓离线生成物、双端脚本探测及五组合 `new` / `doctor` 已通过，平台已在 Windows 对 `Python + React + Agent` 完成复用离线依赖后的根 `dev.ps1 start local -Services frontend` 与真实 Chromium 登录、抽屉开通、无模型提示、草稿保留及禁发实测，但根向导 `npm ci` 初次安装、原生 Linux 与正式容器镜像及 `A1`–`A11` 其余在线联验缺口仍未完成，单列于下节，未验项绝不记通过）
- 下一步　结束本仓全部代码评审（3 / 3 轮已收官且无未决代码阻塞项）；由平台继续统筹补齐根向导 `npm ci` 初次安装、原生 Linux / 正式镜像容器与 `A1`–`A11` 其余跨仓在线验收证据（后续仅核对验收证据不计代码评审轮次）。

## 问题记录

| 编号 | 等级 | 状态 | 依据与触发条件 | 影响 | 验证方法 |
|---|---|---|---|---|---|
| `R01` | P0 | 复验通过 | `skills/biz-init/assets/templates/scripts/startup.py:27-30,66-68,91-104,393-400`；契约见工单 `04`–`06`、`design.md` 第 2–3 节及两模板仓全部 6 套组件的 `scripts/windows/common.ps1:4`、`project.ps1:4`。在真实 Windows PowerShell（`OS=Windows_NT`）运行派生项目 `setup.ps1`、`install.ps1`、`check.ps1` 或 `dev.ps1 start`，或仅通过 `JAVA_HOME` 提供 JDK 17 时触发。 | `tools_env()` 剥离了系统变量 `OS`，导致所有服务子进程（`install`/`check`/`prepare`/`start`）在 `common.ps1:4` 因 `$env:OS -ne 'Windows_NT'` 抛 `Use the Linux entrypoints on this operating system` 返回 1（`mvn.cmd` 亦依赖 `OS`）；`has_tool()` 忽略 `JAVA_HOME` 导致非 `PATH` JDK 17 被误判缺失或错版。 | 在 `TOOLS` 白名单补齐 `OS`（保持白名单隔离），`has_tool()` 对 `java`/`javac` 优先解析 `JAVA_HOME/bin`。第 2 轮核验提交 `7cd4767` 已修复，Windows 下结合 Java 模板真实 `common.ps1` 与无 `PATH` 仅设 `JAVA_HOME` 单测实测通过，且私密变量不跨角色或向 `install` 泄露。 |
| `R02` | P0 | 复验通过 | `skills/biz-init/scripts/project_init/light.py:98-126`（尤其 `115`、`121-125`）、`doctor.py:423`；契约见工单 `08`、`11`、`12` 与 `../docs/platform/contracts/project-startup.md`「模板升级与业务扩展」及「首建、升级和恢复」。使用当前 Agent 仓已提交版（已将业务扩展拆至 `app/business/light_extensions.py`、`api.py` 业务路由改为 `operation_id=query.name`）或含首管改造版本（移除 `db/initialize_admin.sql`、`db/link_admin.sql`，改用 `app/bootstrap_admin.py`、`app/business/light/bootstrap_admin.py`、`app/business/light/db/versions/0003_reserve_member_id.py`）执行 `new --base react-frontend --capabilities agent`（含芯境与无芯境）、纯前端 `add agent` 或 `doctor` 时触发。 | `light.py:121-125` 强制正则统计 `api.py` 中 14 个字面量 `operation_id`（实际固定身份操作为 13 个），导致所有轻量应用新建、追加与体检报 `app/business/light/api.py 应提供 14 个独立应用操作` 失败；`light.py:115` 强制要求旧 `db/initialize_admin.sql`，阻断移除手工 SQL 后的新版轻量装配与体检。 | 第 2 轮核验提交 `f141737` 已按 `startup` 区分新版与存量：新版通过 `ast.parse` 静态核对 `build_router` 的 13 个无重复固定身份 `operation_id`、保留名拦截及 `operation_id=query.name` 动态扩展路由，并核对 `app/bootstrap_admin.py`、`app/business/light/bootstrap_admin.py`、`0003_reserve_member_id.py` 与 `light_extensions.py` 接线（不执行业务代码）；存量保留原只读规则。跨仓提交版 `test_light`、`test_xinjing`（含芯境与无芯境）及负例复验全部通过。 |
| `R03` | P0 | 复验通过 | `skills/biz-init/assets/templates/scripts/startup.py:247-279,347-349,435-437,456`、`skills/biz-init/scripts/project_init/common.py:13-18`、`skills/biz-init/assets/templates/project/gitignore:1-24`、`root_assets.py`；契约见工单 `06`、`08`、`09`、`design.md` C2–C4 及 Agent 仓 `backend/startup.json`、`backend/app/framework/db/target.py:15-29`。在轻量应用或配置了 `POSTGRESQL_DATABASE_URL` 的 Agent 项目未手写 `DATABASE_TARGET_FILE` 时运行 `setup`、`check`、`dev start` 或 `setup --target compose` 触发。 | Agent 无公开 `.env.<E>`，其 `startup.json` 将 `DATABASE_TARGET_FILE` 声明为 `blocking` 且 `app.startup check` 要求该变量非空；原实现既未注入默认路径又在 `collect()` 跳过落盘，导致服务侧 `check` 拒绝并返回 1，容器模式亦缺该项与持久挂载分离；同时 `.startup` 未纳入 `common.py:BLOCKED` 与根 `.gitignore`。 | 第 2 轮核验提交 `f141737`、`7cd4767` 已为启用 PostgreSQL 的 `agent` 提供默认 `.startup/<env>.json`（原生与容器 `setup` 按策略落盘，SQLite 模式不误注入，冷启动 `agent` `check` 超时放宽至 180s），将 `.startup` 加入 `common.py:BLOCKED` 与根 `gitignore`；同时生成 `deploy/compose.prepare.yaml`（仅前台 `prepare` 以 `:rw` 挂载 `.runtime/targets` 或 `.startup`），`deploy/compose.dev.yaml`（及可选 `compose.agent-postgres.yaml`）Web 常驻服务仅以 `:ro` 只读挂载，`compose.xinjing.yaml` 单公钥只读挂载。单测与跨仓检查通过（真实 Docker 合并运行留平台联验）。 |
| `R04` | P1 | 复验通过 | `skills/biz-init/scripts/project_init/template_diff.py:187-196,199-202,288-303,344,648-656`；契约见工单 `11`、`spec.md` S24–S25、`design.md` 第 6 节与 `P0-5`、`AGENTS.md`。在以下任一升级路径触发：(1) 上游 Agent 新增任意轻量迁移或受管文件（如 `0004_*.py`）后执行 `template-diff`/`sync`；(2) 上游删除未改的 `light_managed` 普通文件后执行 `diff`/`sync`/`finalize`；(3) 保留已定制轻量文件或人工合并框架冲突并通过体检后执行 `template-finalize`；(4) 上游误改 Python 后端已发布修订 SQL `src/app/db/startup/*.sql`。 | 原实现硬编码 v1 的 19 个文件名、在 `target_entry is None` 时死锁报 `light_ownership_changed`、`finalize_component` 拒绝一切保留定制冲突、且 `_published()` 漏保 Python `src/app/db/startup/[0-9]+.sql` 与 `objects-[0-9]+.json`、`migration_additions` 漏计 Java `/db/framework/`。 | 第 2 轮核验提交 `f141737` 已改为按 `app/business/light/` 受信路径模式与版本树实际存在性校验（排除 `ledger`、`light_extensions`，异常记为 `untrusted_light_manifest` 并阻断写入而非崩溃），支持未改旧受管文件安全删除，`template-finalize` 增加 `--verified-resolution <path>` 仅放行无冲突标记且非已发布修订的 `custom_light_file`/`modified_in_both` 并强制复跑 `doctor`，`_published()` 与 `migration_additions` 已补齐。双提交三方测试复验通过。 |
| `R05` | P1 | 复验通过 | `skills/biz-init/assets/templates/scripts/startup.py:297,318-335,342-375,448-450,507`、`skills/biz-init/scripts/project_init/xinjing.py:21-26`；契约见工单 `08`、`09`、`design.md` C2 与第 3、5 节及 Agent `light/settings.py:106`。(1) `React + Agent + xinjing` 运行 `setup/check --target compose`；(2) 本机 `agent/.env.local` 含宿主回环 `OPENAI_BASE_URL` 时运行 `setup --target compose`，或在交互 `setup --target compose` 输入回环地址，或纯前端以 `FRONTEND_CONTAINER_API_PROXY_TARGET` 运行 `setup --target compose`；(3) Java/Python 在 `.env.<E>.local`、`.env.private` 或 `.env.local.compose.local` 设置 `XJ_FIRST_VISIT=base_role` 且未设 `XJ_BASE_ROLE_KEY` 时运行 `setup`/`check`。 | 原实现在轻量芯境容器漏写 `XJ_FIRST_VISIT=pending`，在 `compose` 模式会把回环地址拷入或录入 `.env.local.compose.local` 并锁死（纯前端容器进程变量不落盘），且忽略 Java/Python 私有文件中的 `XJ_FIRST_VISIT=base_role`。 | 第 2 轮核验提交 `7cd4767` 已在 `resolve()` 过滤 `compose` 继承层的不可达回环地址并按 `SOURCE_ORDER` 解析和校验 `XJ_FIRST_VISIT` 枚举，在 `collect()` 为 `compose` 落盘 `XJ_FIRST_VISIT`、校验交互与既有容器地址 `reachable()`、支持纯前端可达 `API_PROXY_TARGET` 落盘，并在 `check()` 强制核查 `agent` 容器私有文件必含 `DATABASE_TARGET_FILE`/`XJ_FIRST_VISIT`。定向单测复验通过。 |
| `R06` | P1 | 复验通过 | `skills/biz-init/assets/templates/scripts/startup.py:347-376`（`Service.collect`）；契约见工单 `06`、`spec.md` D5、`design.md` 第 4 节及 `../docs/platform/contracts/project-startup.md`「数据库生命周期」（「test 默认 validate，向导确认独立后才写 auto，无法确认的测试库只校验」）。在交互终端对含 PostgreSQL 服务的新项目首次执行 `setup.ps1 test` / `setup.sh test` 时触发。 | 原实现跳过 `optional` 的 `DATABASE_MIGRATION_MODE`，交互 `setup test` 从未确认测试库是否独立也未写入 `auto`，导致独立空测试库随后 `dev start test` 固定处于 `validate` 阻塞。 | 第 2 轮核验提交 `7cd4767` 已在 `Service.collect()` 对 `env == "test"`、`target == "native"`、`storage == "postgresql"` 且未显式配置模式的交互终端增加独立测试库确认，仅明确输入 `y`/`yes` 才写 `DATABASE_MIGRATION_MODE=auto`，否认或无终端保持默认 `validate`。单测复验通过。 |
| `R07` | P2 | 已采纳 | `skills/biz-init/assets/templates/scripts/startup.ps1:8-15`。Windows 存在系统 `py.exe` 启动器但 Python 3.13.x 仅在 `PATH`（未写入注册表）时运行根 `*.ps1` 脚本。 | 原 `startup.ps1` 检测到 `py.exe` 即固定使用 `-3.13`，不回退 `PATH` 上的 `python.exe`。 | 提交 `7cd4767` 已先探测 `py.exe -3.13` 退出码，不可用时清空并回退 `PATH` 上的 `python.exe`，`test_unavailable_py_falls_back_to_path` 复验通过。 |
| `R08` | P2 | 已采纳 | `skills/biz-init/assets/templates/scripts/startup.py:30,455-469`。对 `python-service` 或 `algorithm` 设置 `SERVICE_VENV` 或仅以 `cli` 模式安装后运行根 `check`。 | 原 `Service.installed()` 未消费 `SERVICE_VENV` 且未核对 `.service-mode == "http"`。 | 提交 `7cd4767` 已对 `python-service` 支持 `SERVICE_VENV` 并校验 `.service-mode` 为 `http`，`test_python_service_custom_http_receipt` 复验通过。 |
| `R09` | P2 | 已采纳 | `skills/biz-init/scripts/project_init/startup.py:48-61`、`skills/biz-init/scripts/project_init/cli.py:170-180`。对桥接/独立 SQLite `agent` 执行 `new --dry-run`，或执行 `add algorithm --dry-run`。 | 原预览对桥接/独立 `agent` 仍展示 `postgresql` 与不适用条件项，对无库 `algorithm` 追加仍输出会话和迁移提示。 | 提交 `f141737` 已按装配固定维度裁剪预览 `inputs`、默认 `sqlite` 存储及权限，并仅在追加 `agent`（及启用 PostgreSQL）时输出会话与迁移提示，`test_add_preview_lists_only_new_requirements` 复验通过。 |
| `R10` | P1 | 复验通过 | `skills/biz-init/assets/templates/scripts/startup.py:73-75,104-113`；关联工单 `04` 与 `R01` 根向导工具探测路径、前端组件 `startup.json`（`node` `>=22 <25`）及 `react-frontend-template` `project.ps1:7` / `project.sh:6`。第 2 轮后平台在 Windows PowerShell 5.1 运行含前端派生项目的根 `check` / `setup` / `dev.ps1 start local -Services frontend`（`node --version` 输出 `v24.18.0` 或 `v20.22.0`）时触发。 | 原 `has_tool()` 将 `node --version` 带 `v` 前缀的输出直接交给 `matches()` 的 `\b(\d+)`，`v` 与主版本号之间无单词边界，导致跳过主版本号而误取次版本号比较，使合规的 `v24.18.0`、`v22.5.1` 被误拒（报 `tool_version node >=22 <25`），而不合规的 `v20.22.0` 与非标准输出 `unknown 22.5.1` 被误放行。 | 第 3 轮核验提交 `1636fb6` 已在 `has_tool()` 对 `name == "node"`（含 `nodejs` 归一化）强制 `re.fullmatch(r"v([0-9]+\.[0-9]+\.[0-9]+)", output.strip())` 精确提取 `主.次.补丁` 后再走范围比较，保留退出码、`tools_env()` 白名单隔离及其他工具规则。本机 PowerShell 与 Git Bash 双端单测 `test_node_version_uses_major_after_v` 及平台 Windows `Python + React + Agent` 派生项目 `dev.ps1 start local -Services frontend` 实测均通过。 |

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
- **`R10`（工单 04 / `R01` 关联路径，`skills/biz-init/assets/templates/scripts/startup.py`）**：
  - 位置：第 104–113 行 `has_tool()`。
  - 最小修复：对归一化后的 `name == "node"` 要求 `output.strip()` 完整匹配 `r"v([0-9]+\.[0-9]+\.[0-9]+)"`，不匹配立即返回 `False`，匹配后以 `version[1]` 调用 `matches()` 并保持 `not probe.returncode` 判定，不改动其他工具（`python`、`npm`、`java`、`mvn`、`uv` 等）既有探测行为。

## 验收缺口与跨仓核对

### 验收证据缺口（单列，未验不记通过）

1. **本仓离线接缝与回归证据（已在第 2–3 轮全部补齐并独立复验通过）**：
   - Windows 结合真实模板 `common.ps1` 的 `setup` / `install` / `check` / `dev start` 子进程环境隔离、无 `PATH` 仅设 `JAVA_HOME`，以及根向导 `node --version` 带 `v` 前缀主版本号精确解析（PowerShell 与 Git Bash 双端验证 `v24.18.0` / `v22.5.1` 放行、`v20.22.0` / `v25.0.0` / `unknown 22.5.1` 阻断）均验证通过（`R01`、`R10`）。
   - 两套模板仓对齐提交下的五种标准组合（含 `React + Agent` 轻量普通登录与芯境登录、追加与定制保留、本地 Git 镜像拉取）跨仓离线装配与 `doctor` 检查通过（`R02`）。
   - Agent PostgreSQL 默认 `.startup/<env>.json` 落盘与忽略规则、`deploy/compose.prepare.yaml` 仅 `prepare` `:rw` 与 `deploy/compose.dev.yaml`（及 `compose.agent-postgres.yaml`）Web 常驻 `:ro`、`compose.xinjing.yaml` 单文件只读挂载静态契约验证通过（`R03`）。
   - 轻量跨版增删文件、`--verified-resolution` 保留定制后 `template-finalize` 及体检失败回滚、Python `src/app/db/startup/*.sql` 与 `objects-*.json` 已发布修订防改写验证通过（`R04`）。
   - 开发容器回环地址隔离、轻量芯境容器 `XJ_FIRST_VISIT` 落盘、Java/Python 私有文件 `XJ_FIRST_VISIT=base_role` 条件激活、`setup test` 独立测试库交互确认及工单 05 Java 首次密码前确认/替换公开建议库地址与账号验证通过（`R05`、`R06`、工单 `05`）。
2. **平台已完成的阶段性 Windows 真实组合实测证据（局部已验，不折算为全矩阵通过）**：
   - 平台已验证五种标准组合 `new` 与 `doctor` 通过。
   - 修复 `1636fb6` 后，平台在 Windows 本机使用应用模板 `f1cea6d`、Agent 模板 `d195f86` 全新生成 `Python + React + Agent` 项目（前端复用同次测试中同包名、同锁文件及同 `.npmrc` 的离线 `npm ci` 依赖），全新运行根 `dev.ps1 start local -Services frontend` 返回 `0`，并通过真实 Chromium 完成登录、助手抽屉开通、无模型提示、草稿保留及禁发验证（覆盖 `A1`、`A10` 与「模型状态」在该组合 Windows 侧的部分实测）。
3. **剩余平台与模板仓组合联验缺口（未验不记通过）**：
   - **根向导前端 `npm ci` 初次安装联验**：不复用既有 `node_modules` 时，通过派生项目根向导 `setup.ps1` / `install.ps1`（尤其 Windows PowerShell 5.1 环境）首次从零执行前端 `npm ci` 安装与收据落盘的完整端到端验证。
   - **原生 Linux 与正式容器镜像/编排联验**：原生 Linux Bash 环境下的派生项目 `setup.sh`、`check.sh`、`install.sh`、`dev.sh` 全流程实测；Docker CLI / Docker Compose 环境下的正式镜像与开发编排（`deploy/compose.dev.yaml`、`compose.prepare.yaml`、`compose.xinjing.yaml`、`compose.agent-postgres.yaml`、`deploy/compose.yaml`）实际构建、合并后挂载唯一性、容器 UID `10001` 对 `.runtime/targets` 及 `.startup` 的写权限与跨容器持久性、容器内 `approved_routes` 目标确认及生产 `validate` / 短时 `auto` 凭据隔离实测（`A4`、`A5`、`A11`、`P0-2`）。
   - **其余组合及数据库/首管/模型对话/升级全矩阵在线联验**：其余四种标准组合（`React+Java`、`React+Python`、`React+Java+Agent`、`React+Agent` 轻量）及跨系统的真实 PostgreSQL 空库首用登录、同版重启、第二位开发者接入、首管中断恢复、跨版本数据迁移与受管文件升级，三组带助手组合接通真实模型后的对话与权限边界实测，以及独立 Agent SQLite 持久化与业务后端 Oracle 既有 DBA 路径不受影响联验（`A1`–`A11`、`P0-1`–`P0-5` 其余未验项）。

### 跨仓契约核对结论

- 已只读交叉核对 `../docs/platform/contracts/project-startup.md`、`../docs/workflows/project-initialization.md`、`docs/startup.md`、`../app-project-templates/.scratch/project-startup/protocol-v1/` 及两个模板仓当前已提交公开声明（`app-project-templates` `0f41b97`、`agent-service-template` `b27416f`）：
  1. 本仓 `docs/startup.md`、`startup.schema.json`、`result.schema.json`、生成的根脚本与 `deploy/compose*.yaml` 同平台契约、`protocol-v1` 及两模板仓当前提交的 Dockerfile / `container.sh` / `startup.json` / 轻量首管及动态扩展结构完全对齐。
  2. 首轮影响本仓交付的跨仓失配（`R01`–`R06`）及工单 05 Java 交互确认缺口均已消除。
  3. 首轮附带报告主对话的两处 `app-project-templates` 只读观察（`java-backend`/`python-backend` 的 `startup.json` 补充 `XJ_FIRST_VISIT` 输入声明，以及 Windows Java `check` 核验 Maven 安装）亦已在 `app-project-templates` `56d292b` 中同步对齐，本仓 `startup.py` 与更新后的模板声明兼容无冲突。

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

### 第 2 轮 · 增量复审

- 比较基准与交付版本　保留比较基准 `main`（共同祖先 `66dc8e6cbbc01bc455769cae415fc9dfd57ed88e`），增量核对首轮提交 `a563c7c554a83308b2a169a4ec5ec9e683bff87b` 至当前 `HEAD` `23f98ded91b333bab547bbdc78af2d90082daf9c` 的 4 个提交（`f141737`、`7cd4767`、`00d33ed`、`23f98de`，全分支累计 16 个提交），评审前工作区无未提交改动。
- 检查范围与证据　按增量复审规则逐行核对 19 个变更文件对 `R01`–`R09`、工单 05 Java 首次密码前确认或替换公开建议库地址与账号、`R03` `.startup` 持久化与开发容器双编排读写挂载分离的修复及回归路径；只读交叉核对两模板仓当前已提交 `HEAD`（`app-project-templates` `0f41b97`、`agent-service-template` `b27416f`）的 `Dockerfile`、`deploy/development/container.sh`、`startup.json` 与轻量首管/动态扩展实现。在隔离临时目录独立实测：(1) `git diff --check main...HEAD` 与变更 Python 文件 Ruff 检查（除既有存量 `tests/test_cli.py` `F841` 外全过）；(2) 启动单元与脚本测试 30 项全部通过（含真实 `common.ps1`、无 `PATH` 仅设 `JAVA_HOME`、`py.exe` 回退、Java 公开建议分字段确认与防回显/幂等、`setup test` 独立库确认、`compose.prepare.yaml` `:rw` 与 `compose.dev.yaml` `:ro` 分离、回环过滤、三方升级与 `--verified-resolution`）；(3) 基于两模板仓当前已提交 `HEAD` 的 `test_light`、`test_xinjing`、`test_dev_compose` 及 `test_cli`（`test_agent_services`、`test_git_sources`、`test_interactive_git_confirm`）共 29 项，27 项通过、2 项仅面向目录夹具的探测按设计跳过，零失败。
- 结论与依据　**代码评审通过，验收待完成**（轮次 2 / 3）。首轮全部阻塞项 `R01`–`R06`、建议项 `R07`–`R09` 与工单 05 补充项均已在原范围内完成最小修复并复验通过，未引入新阻塞回归；结束本仓代码评审，剩余平台三仓组合联验与原生 Linux / Docker 实测缺口（`A1`–`A11`）保留单列，待平台统筹补证。

### 第 2 轮后平台联验补充 · 工单 04 / R01 Node 版本解析（实施方记录，待复验）

- 平台在已安装依赖的 Windows 派生项目中运行 `dev.ps1 start local -Services frontend` 时，根检查误报 `tool_version node >=22 <25`。原匹配从单词边界开始，跳过了紧邻 `v` 的主版本号。修复前在 PowerShell 和 Git Bash 上均复现 `v24.18.0`、`v22.5.1` 误拒与 `v20.22.0` 误放，未知输出 `unknown 22.5.1` 也被放行。
- 仅在 Node 的版本探测中要求完整的 `v主.次.补丁` 数字格式，再将数字部分交给原范围比较逻辑。保留探测退出码和其他工具约束。新增 `test_node_version_uses_major_after_v` 在两种入口实测本机 `node --version` 的 `v24.18.0`，并验证前两项通过、后两项及 `v25.0.0` 阻断。连同 `test_tool_range_and_special_inputs`、`test_java_home_without_path` 共 3 项通过，变更 Python 文件的 Ruff 检查通过。
- 从本地已提交的应用模板临时派生 Java + React 项目，安装前 `./scripts/check.ps1 local -Services frontend` 返回 1，只提示 `not_installed`。首次 Windows PowerShell 离线安装尝试出现命令无法识别，受控收据检查单独验证。另用 PowerShell 7 在新副本中不继承外层 PSModulePath，以离线缓存运行前端 `./service.ps1 install` 完成真实 `npm ci`，随后根目录 `./scripts/check.ps1 local -Services frontend` 和 Git Bash 的 `bash scripts/check.sh local --services frontend` 均返回 0。临时副本已清理。
- 此项不在上方第二轮评审基线内。未运行构建、实际服务启动或原生 Linux，待平台复验与 Carbon 第三轮增量复审，工单保持原状态。

### 第 3 轮 · 增量复审（终轮）

- 比较基准与交付版本　保留比较基准 `main`（共同祖先 `66dc8e6cbbc01bc455769cae415fc9dfd57ed88e`），仅增量核对第 2 轮通过提交 `23f98ded91b333bab547bbdc78af2d90082daf9c` 至当前 `HEAD` `1636fb62325142ce0cbf2472058b96acb87407ee` 的 1 个提交（`1636fb6`，共修改 `.scratch/project-startup/review.md`、`skills/biz-init/assets/templates/scripts/startup.py`、`tests/test_startup_scripts.py` 3 个文件，全分支累计 17 个提交），评审前工作区干净。
- 检查范围与证据　逐行核查 `skills/biz-init/assets/templates/scripts/startup.py:68-115`（`matches`、`has_tool`、`tools_env`）及 `Service.check()` 在 `setup`/`check`/`dev start` 中的调用链，交叉核对全部 6 套组件 `startup.json` 的 `tools` 声明与 `react-frontend-template` `scripts/windows/project.ps1`、`scripts/linux/project.sh` 的 Node 22–24 版本校验规则。确认 `has_tool()` 对归一化后的 `node`（含 `nodejs`）通过 `re.fullmatch(r"v([0-9]+\.[0-9]+\.[0-9]+)", output.strip())` 精确提取 `v` 后完整三段数字版本号再进入范围比较，保留探测进程退出码校验、`tools_env()` 白名单隔离（不含 `NODE_OPTIONS` 等外部干扰变量）及 `python`、`npm`、`java`、`mvn`、`uv` 等其他工具探测路径，无新增标准库外依赖与回归风险。在隔离临时 `HOME`/`USERPROFILE` 下独立实测：(1) `git diff --check main...HEAD` 与变更 Python 文件 Ruff 检查（除既有存量 `tests/test_cli.py` `F841` 外全过）；(2) 启动测试套件 `test_startup_scripts`（含 `test_node_version_uses_major_after_v` 在 PowerShell 与 Git Bash 双端对本机 `v24.18.0` 及受控 `v24.18.0`、`v22.5.1`、`v20.22.0`、`v25.0.0`、`unknown 22.5.1` 实测）、`test_python_version`、`test_startup_contract`、`test_startup_cli` 共 31 项全部通过。同步登记平台在 Windows 使用应用 `f1cea6d`、Agent `d195f86` 生成 `Python + React + Agent` 项目（复用同锁离线 `npm ci` 依赖）后 `dev.ps1 start local -Services frontend` 返回 `0` 及真实 Chromium 登录、抽屉开通、无模型提示、草稿保留与禁发通过的证据，以及五组合 `new`、`doctor` 通过结果。
- 结论与依据　**代码评审通过，验收待完成**（轮次 3 / 3，终轮）。`R10`（工单 04 / `R01` 关联根向导 Node 版本解析误判）已在原范围内完成最小修复并复验通过，历轮阻塞项（`R01`–`R06`、`R10`）全部清零，无新引入回归；结束本仓代码评审，根向导前端 `npm ci` 初次安装、原生 Linux 与正式容器镜像编排及 `A1`–`A11` 其余跨仓在线验收缺口保留单列，待平台补齐。
