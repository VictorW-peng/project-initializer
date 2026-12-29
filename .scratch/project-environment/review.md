# 评审记录

## 评审摘要

- 当前轮次　1 / 3（无用户授权追加轮次）
- 本次操作　首次评审（完整评审）
- 评审结论　**评审未通过**（适用分支 `feat/project-environment` 提交 `d9211b19ea52d6c2eb77c8fe7dc6a46d4ab5f5be`，对比本地 `main` `918097a1352757efe69243a1f7fe0e593eee7e54`）
- 未解决阻塞项　5 项（`R01`、`R02`、`R03`、`R04`、`R05`），其中待复验 0 项
- 非阻塞建议　3 项（`R06`、`R07`、`R08`）
- 必要验收　0 / 8 张工单可在当前提交 `d9211b1` 宣告最终闭环（`01`、`05` 本仓离线范围已满足但仍受 `08` 固定版本与交付层验收约束；`02`、`03`、`04`、`06`、`07` 受代码阻塞 `R01`–`R05` 影响；`08` 另有固定版本重验与跨仓组合证据缺口 `R09`、`R10`；明确取消项 0 项）
- 下一步　交接本仓实施方修复阻塞项 `R01`–`R05` 并跑通全量标准库单测后提交第 2 轮增量复审；待三仓固定目标提交后按 `R09`、`R10` 补齐最终版验收证据（禁止将早期阶段提交的分项证据合并充当最终版验收）

## 问题记录

| 编号 | 等级与类别 | 状态 | 依据与触发条件 | 影响 | 验证方法 |
|---|---|---|---|---|---|
| R01 | P1 · 代码阻塞 | 待修复 | `cli.py:280` 仅放行 `type(exc) is ValueError`，把 `GitBoundaryError` 子类拦截为通用读写错误 | 五个 Skill 共用的 `cli.py env` 入口丢失 Git 四态诊断与已知违规路径 | `cli.py env <root> [--apply] --json` 覆盖四类 Git 异常断言 |
| R02 | P1 · 代码阻塞 | 待修复 | `environment.py:75` 对不在固定文件白名单内的 `.startup/*` 隐藏目录前缀，直接中断 `doctor` | 本仓既有回归用例 `test_cli.IntegrationTests.test_agent_services` 双布局失败，用户无法定位误暂存的 `.startup`/`.runtime` 目录 | 重跑 `test_agent_services` 与未知 `.env*` 文件名脱敏单测 |
| R03 | P1 · 代码阻塞 | 待修复 | `environment.py:268` 在只读 `apply=False` 时令 `prepare=False`，跳过同库/桥接 `share()` 却继续比对默认值 | 跨克隆拉取 `add agent` 后，只读 `cli.py env . --json` 误报 `DATABASE_HOST`/`DATABASE_NAME` 等 `conflict`（退出码 `1`），阻断 `biz-update` | 乙端自定义连接拉取追加后先跑只读 `env --json` 再跑 `--apply` 对照断言 |
| R04 | P1 · 代码阻塞 | 待修复 | 生成工程 `scripts/startup.py:507-509` 局部执行时仅向 `sync()` 传选中子集，且 `collect()`（`385-430`）向未初始化对端写空基线 `{}` | `-services` 局部 `update`/`start` 静默回退手改端口联动项；空克隆首次局部交互启动永久破坏同库对端 `sync-local.json` 派生基线 | 双端改端口后局部 `update`/`start` 回归 + 空克隆局部交互启动后改端口联动单测 |
| R05 | P1 · 代码阻塞 | 待修复 | 生成工程 `scripts/startup.py:168-180,196-200,351` 在 `login_mode=local` 下未剔除父进程继承的 `AUTH_LOGIN_MODE` 与 `XJ_*` | 本地登录项目被宿主残留芯境环境变量污染，`dev check`/`start` 误报缺 `XJ_PUBLIC_KEY_FILE` 或向后端透传半套芯境参数 | 注入 `AUTH_LOGIN_MODE=xinjing` 与 `XJ_*` 分别验证 `local` 与 `xinjing` 模式隔离 |
| R06 | P2 · 改进建议 | 建议（非阻塞） | 生成工程 `scripts/startup.py:391-425` 在 `DATABASE_USERNAME` 无 `derive` 时先外层提问、再在 `DATABASE_PASSWORD` 分支二次确认 | 采用契约允许的无 `derive` 账号声明（如 `inputs.example.json`）时同一账号字段连续询问两次 | 基于无 `derive` 声明运行 `collect()` 单测核对提问次数 |
| R07 | P2 · 改进建议 | 建议（非阻塞） | `startup_contract.py:175-181` 未按 `application`/`agent` 校验契约表其余必需框架键；`assets/templates/` 残留 6 个无引用旧文件 | 上游模板漏声明桥接/认证/模型必需键时无法在 `parse()` 首道拦截；死模板文件增加维护噪音 | 补充角色必需键反例并清理无引用旧模板后跑全量单测 |
| R08 | P2 · 改进建议 | 建议（非阻塞） | `cli.py:31-39` 的 `add` 未暴露 `--separate-agent-db`；`template_diff.py:810` 本机冲突抛错未返回已落盘的 `finalize` JSON | 追加 `agent` 无法在 CLI 显式指定分库；`template-finalize` 公开收尾成功遇本机冲突时缺少结构化 JSON 输出 | 按需补充 `add --separate-agent-db` 与 `finalize` 冲突输出测试 |
| R09 | 验收缺口 | 待补证据 | 已有联验分散在 `0f3fbdf`、`b70c423`、`fedca29`、`ec1d43d`、`54537ce`、`713ce6c` 等阶段提交，且修复 `R01`–`R05` 将产生新提交 | 分阶段证据不可合并替代最终版验收；本仓 25 项依赖配对/芯境/开发阶段来源的条件单测及 Linux 原生八命令尚未在固定提交全量复跑 | 三仓固定提交后在本仓最终提交重跑全量离线套件 + 三组条件来源套件 + 双平台根八命令 |
| R10 | 验收缺口 | 待补证据 | 工单 `08-integration.md`（A1、A3、A5、A6 及 R2-1、R2-4）若干交付与交互边界仍为替身或预置文件验证，纯前端首次探针偶发失败未定位 | 容器镜像层无秘密、根入口内网交互核准/取消、双克隆同机并跑、真实 IDE 共存与纯前端首启探针稳定性尚无最终版实证 | 按父仓 `docs/workflows/project-environment.md` 第七节在固定版本逐项补齐实测记录 |

### R01 · P1 · 代码阻塞

- **依据**：父仓 `docs/workflows/project-environment.md` §二（“已跟踪、未忽略、Git 执行失败分别给出路径与处理建议”）、父仓 `docs/platform/contracts/project-startup.md`（“已跟踪、未忽略和 Git 故障分开报告，不改索引规避失败”）、工单 `03-sync.md` / `07-skills.md`（A4、A5、A7）及 `skills/biz-update/SKILL.md` 步骤 2（要求先执行 `cli.py env . --json` 识别 Git 未忽略或已跟踪并停止写入）。
- **触发**：提交 `713ce6c` 将 `skills/biz-init/scripts/project_init/environment.py:28-39,42-82` 中的 Git 边界异常改为 `class GitBoundaryError(ValueError)`，但 `skills/biz-init/scripts/project_init/cli.py:280-283` 仍保留 `if args.command == "env" and not (isinstance(exc, ValueError) and type(exc) is ValueError):`。当在 `tracked_private`、`not_ignored`、`git_unavailable` 或 `git_root` 任一状态下执行 `python -B skills/biz-init/scripts/cli.py env <target> [--apply] [--json]` 时，`type(exc) is ValueError` 为 `False`，命中兜底分支。
- **影响**：五个 `biz-*` Skill 统一调用的 `cli.py env` 入口将全部四类 Git 保护诊断抹平为 `ERROR 私有配置读取或写入失败，请核对编码、权限和同步记录`，丢失违规相对路径（如 `services/backend/.env.local`）及修复指引，无法区分 Git 泄露风险与普通文件编码/权限故障。
- **最小修复**：在 `skills/biz-init/scripts/project_init/cli.py:280` 显式放行 `environment.GitBoundaryError`（例如改为 `type(exc) in (ValueError, environment.GitBoundaryError)`），同时继续拦截 `UnicodeDecodeError`、`json.JSONDecodeError` 等可能携带私有文件原文的子类异常。
- **复验**：在 `tests/test_environment.py` 中针对 `cli.py env <root> --json` 与 `cli.py env <root> --apply --json` 分别构造 `git_unavailable`、`git_root`、`not_ignored`、`tracked_private`（含已知路径回显与未知 `.env*` 文件名脱敏）四类场景，验证退出码为 `1`、输出包含对应受控诊断与已知路径且不泄露秘密值。

### R02 · P1 · 代码阻塞

- **依据**：`sdd-review` P1 阻塞准则（相关回归失败）、本仓 `README.md#验证` 标准库全量测试要求、父仓 `docs/workflows/project-environment.md` §二（已跟踪私有路径需给出路径与处理建议）、工单 `02-public.md`（A7）。
- **触发**：向项目的 `.startup/` 或 `.runtime/` 目录强制暂存不在 `environment.py:59-69` 固定文件清单内的文件（例如本仓既有测试 `tests/test_cli.py:523-529` 执行 `git add -f <service>/.startup/local.json`），随后运行 `cli.py doctor`。`skills/biz-init/scripts/project_init/environment.py:70-75` 因 `name not in paths` 传入 `None`，抛出 `私有路径 已跟踪，请核查索引与历史后人工处理`，并在 `doctor.py:315,359` 直接中断后续 `doctor.files()` 检查。
- **影响**：本仓标准库测试套件 `test_cli.IntegrationTests.test_agent_services`（`flat=False` 与 `flat=True` 两个子项）在 `d9211b1` 上稳定失败（`AssertionError: '.startup' not found in 'ERROR 项目检查失败 私有路径 已跟踪...'`）；实际工程误暂存 `.startup/` 或 `.runtime/` 下的其他运行/绑定文件时，体检与根命令均无法指出问题所在的受管目录。
- **最小修复**：在 `skills/biz-init/scripts/project_init/environment.py:70-75` 中，当已跟踪私有路径位于已知组件或根的 `.startup` / `.runtime` 目录内但未命中具体文件白名单时，回显安全的受管目录相对路径（如 `services/agent/.startup` 或 `.startup`）；仅对未知 `.env*` 文件名维持 `私有路径` 脱敏，不回显未知文件名本身。
- **复验**：执行 `python -B -m unittest test_cli.IntegrationTests.test_agent_services test_environment.Generated.test_root_git_diagnostics_are_actionable_and_redacted -v`，确认双布局均通过且未知 `.env.0never-log-this` 文件名仍不外泄。

### R03 · P1 · 代码阻塞

- **依据**：父仓 `docs/workflows/project-environment.md` §一/§二/§三（拉取后通过 `biz-update` 先看脱敏计划；“本地已有有效连接时，新增同库模块只补未配置部分”）、`skills/biz-update/SKILL.md` 步骤 2–3（先跑只读 `cli.py env . --json`，遇共享冲突停止相关写入，无冲突再执行 `--apply`）、工单 `03-sync.md` / `04-lifecycle.md` / `07-skills.md`（A4、A5）。
- **触发**：双人协作中，乙端已在 `services/backend/.env.local` 配置了异于模板默认值的 Infra 专库连接（如 `DATABASE_HOST=10.20.30.40`、`DATABASE_NAME=infra_db`、`DATABASE_USERNAME=infra_user`、`DATABASE_PASSWORD=...`）；甲端执行 `add agent` 提交后，乙端拉取并运行只读 `cli.py env . --json`（`apply=False`）。`skills/biz-init/scripts/project_init/environment.py:268` 调用 `link(records, plan, prepare=apply and env == "local")` 时 `prepare=False`：此前 `rec.compare()` 已在内存中为尚无 `.env.local` 的 `agent` 填入默认建议值（`127.0.0.1`、`<project>_local`），而 `share()`（`environment.py:410-421`）因 `prepare=False` 跳过从 `backend` 复制已持久化连接，随即在 `len({r.value(key) ...}) > 1` 处判定 `backend` 与 `agent` 冲突并置 `blocked=True`。
- **影响**：只读 `cli.py env . --json` 返回退出码 `1` 并误报 `DATABASE_HOST`、`DATABASE_NAME` 等字段 `status: "conflict"`（同时将本可共享或本地生成的 `DATABASE_PASSWORD`、`AGENT_BRIDGE_TOKEN`、`TOKEN_SECRET` 报为 `missing`），导致预览计划失真，且直接使遵循 `biz-update/SKILL.md` 的 Coding Agent 在步骤 2 误判存在共享冲突而中止同步（尽管直接运行 `--apply` 实际可零冲突完成共享）。
- **最小修复**：`plan_local()` 本身纯内存计算不写盘（写盘仅由 `sync()` 在 `if apply:` 分支调用 `commit()` 执行），将 `skills/biz-init/scripts/project_init/environment.py:268` 改为 `link(records, plan, prepare=env == "local")`，使只读计划与 `--apply` 采用一致的共享和本地密钥生成推导且保持零写盘。
- **复验**：在 `tests/test_environment.py` 与 `tests/test_environment_integration.py` 增加用例：乙端自定义 `DATABASE_HOST`、`DATABASE_NAME`、`DATABASE_USERNAME`、`DATABASE_PASSWORD` 并拉取 `add agent` 后，先调用只读 `cli.py env <clone> --json` 验证退出码 `0`、无 `conflict`、包含 `shared` 计划且磁盘未建 `services/agent/.env.local`，再调用 `--apply` 验证落盘结果一致。

### R04 · P1 · 代码阻塞

- **依据**：父仓 `docs/workflows/project-environment.md` §二/§四（“端口、代理、桥接、Cookie 路径和 CORS 等只在仍能证明是原派生值时联动更新”、“支持只选部分模块”）、父仓 `docs/platform/contracts/project-startup.md`（“同库凭据本地只填一次，工具按目标和服务复用”）、工单 `03-sync.md` / `06-dev.md`（A5、A6）。
- **触发**：生成项目根调度器 `skills/biz-init/assets/templates/scripts/startup.py` 存在两处局部作用域失配：
  1. `startup.py:507-509` 仅将当前 `records` 子集 `writable` 作为 `declarations` 传给 `sync(ROOT, PLAN, writable, apply=True, process=os.environ, selected=roles)`。当开发者手改 `services/backend/.env.local` 的 `SERVER_PORT=16700` 或 `services/frontend/.env.local` 的 `SERVER_PORT=16010` 并完成全量同步后，后续只要局部执行 `dev update --services frontend`、`dev update --services backend` 或 `dev start --services backend`，未进入 `writable` 的组件不会被 `environment.py:262-266` 读取手改端口，`ports` 退回清单默认端口 `15011`/`15010`，进而把选中组件 `.env.local` 中上次联动写入的 `API_PROXY_TARGET`、`AUTH_WEB_ORIGINS` 等误判为“未手改原派生值”并覆盖回默认端口。
  2. 新克隆多服务项目在交互终端首次局部启动（如 `dev start --services backend`）时，`sync(..., selected=["backend"])` 不会初始化同库对端 `services/agent/.startup/sync-local.json`（`records["agent"].previous == {}`），随后 `collect()`（`startup.py:397,427-430`）向同库 `peers` 写入数据库字段并执行 `rec.state = dict(rec.previous)`，把空对象 `{}` 写入 `services/agent/.startup/sync-local.json`，丢失 `agent` 全部 `derived` 与 `generated` 基线。
- **影响**：日常使用 `-services` / `--services` 局部更新或启动会静默回退跨组件端口派生配置，造成前端代理或后端 `AUTH_WEB_ORIGINS` 校验失效；首次克隆若先局部交互启动后端，同库 `agent` 的派生基线被永久置空，后续后端改端口再同步时 `AGENT_BRIDGE_BASE_URL` 永远停留在旧端口。
- **最小修复**：
  1. `skills/biz-init/assets/templates/scripts/startup.py:507-509` 向 `sync()` 传入全部组件的 `docs` 以采集完整持久化 `SERVER_PORT`，仅用 `selected` 过滤允许落盘的无外部文件组件；
  2. 当交互 `collect()` 会连带写入同库 `peers` 时，确保无外部文件覆盖的同库 `peers` 先通过完整 `plan_local`/`sync` 建立含 `derived` 与 `generated` 的基线状态，禁止将空 `rec.previous`（`{}`）直接落盘为 `sync-local.json`。
- **复验**：在 `tests/test_environment.py` 或 `tests/test_startup_scripts.py` 新增两项单测：① 修改 `backend` 与 `frontend` 端口并同步后，分别执行局部 `dev update --services frontend` 与 `dev update --services backend`，验证 `API_PROXY_TARGET`、`AGENT_BRIDGE_BASE_URL`、`AUTH_WEB_ORIGINS` 保持手改联动端口不变；② 空克隆执行交互式 `dev start --services backend` 补录数据库口令后，核验 `services/agent/.startup/sync-local.json` 含完整 `derived` 基线，且修改后端端口再次同步后 `AGENT_BRIDGE_BASE_URL` 随之更新。

### R05 · P1 · 代码阻塞

- **依据**：本仓 `docs/cli.md:86`（“根原生脚本在本地登录模式下从组件进程移除继承的 `AUTH_LOGIN_MODE` 和 `XJ_*`。显式接入后仅会话服务保留这些部署输入，独立助手和网页仍隔离”）、对比 `main` 分支原 `scripts/dev.ps1` / `scripts/dev.sh` 环境变量隔离行为、工单 `05-compose.md` / `06-dev.md`（A4、A6）。
- **触发**：在默认 `--login-mode local` 生成的 `java-react`、`python-react` 或独立后端工程中，因后端模板 `startup.json` 内 `AUTH_LOGIN_MODE`、`XJ_ENTRY_ENABLED`、`XJ_LOCAL_MEMBER_IDS` 的 `when` 为 `{}`，它们在本地登录项目下仍属于 `Local.items`。当调用方终端环境残留 `AUTH_LOGIN_MODE=xinjing` 或 `XJ_*` 时，`skills/biz-init/assets/templates/scripts/startup.py:175,199,351` 直接基于原始 `os.environ` 解析并向子进程透传。
- **影响**：本地登录项目受宿主环境中的 `AUTH_LOGIN_MODE=xinjing` 污染，在 `dev check` / `dev start` 时被 `blockers()` 拦截报缺 `XJ_PUBLIC_KEY_FILE`（且因 `XJ_PUBLIC_KEY_FILE` 受 `when.login_mode=["xinjing"]` 过滤不在 `rec.items` 中，即使宿主同时设置了公钥路径也会在 `invoke()` 时被剥离），破坏本地登录模式隔离契约。
- **最小修复**：在 `skills/biz-init/assets/templates/scripts/startup.py` 的 `resolve()` 中按项目清单过滤传入 `Local` 的进程环境变量：仅当 `PLAN["wiring"].get("application", {}).get("login_mode") == "xinjing"` 且 `role == PLAN["wiring"]["application"].get("session_owner")` 时保留 `AUTH_LOGIN_MODE` 与 `XJ_*`，其余情况一律过滤。
- **复验**：在 `tests/test_startup_scripts.py` 中向 `os.environ` 注入 `AUTH_LOGIN_MODE=xinjing`、`XJ_ENTRY_ENABLED=true`、`XJ_PUBLIC_KEY_FILE=...`，分别对 `login_mode="local"` 与 `login_mode="xinjing"` 项目校验 `blockers()` 和 `invoke()` 子进程 `env`，确认本地模式完全剔除、芯境模式仅 `session_owner` 保留。

### R06 · P2 · 改进建议

- **依据**：`docs/startup/contract.md`（“`DATABASE_USERNAME` 默认留待 Infra 提供，允许派生 `database_user` 作建议”）、`docs/startup/inputs.example.json`（`DATABASE_USERNAME` 未设 `derive`）、`skills/biz-init/assets/templates/scripts/startup.py:391-425`。
- **触发**：若组件 `startup.json` 采用契约允许的无 `derive` 形式声明 `DATABASE_USERNAME`（`defaults: {}`，如 `inputs.example.json`），首次交互启动进入 `collect()` 时，外层循环先因 `DATABASE_USERNAME` 缺失提示输入一次，随后走到 `key == "DATABASE_PASSWORD"` 分支（`startup.py:398-411`）时因 `rec.value("DATABASE_USERNAME")` 刚被填入非空值，又以 `[刚输入的账号]` 再次提示确认 `DATABASE_USERNAME`。
- **影响**：当前三套含库模板均声明了 `derive: "database_user"` 故未触发双重提问，但使用无派生账号声明时存在重复交互体验瑕疵。
- **最小修复**：在 `collect()` 的 `DATABASE_PASSWORD` 关联字段确认循环中跳过本轮刚写入 `rec.edits` 的字段（`if field in rec.process or field not in rec.items or field in rec.edits: continue`）。
- **复验**：使用 `docs/startup/inputs.example.json` 声明运行 `collect()` 单测，验证 `DATABASE_USERNAME` 仅提问一次（非阻塞，不要求本轮强制修复）。

### R07 · P2 · 改进建议

- **依据**：`docs/startup/contract.md` 输入表（登录负责方、应用桥接、Agent 必需框架输入定义）、`skills/biz-init/scripts/project_init/startup_contract.py:175-181`、仓库静态资产整洁性。
- **触发**：① `validate_inputs()` 目前仅校验通用四键、数据库九键和前端三键，未按 `application` 与 `agent` 角色核对 `AUTH_LOGIN_MODE`、`AUTH_WEB_ORIGINS`、`AUTH_COOKIE_PATH`、`FIRST_ADMIN_FILE`、`AGENT_ID`、`AGENT_BRIDGE_*`、`OPENAI_*` 等契约表列出的必需框架键；② `skills/biz-init/assets/templates/legacy/{dev.ps1,dev.sh,README.md}` 与 `skills/biz-init/assets/templates/deploy/{agent.yaml,external.yaml,nginx.conf}` 共 6 个历史模板文件在全仓代码、文档与测试中已无任何引用。
- **影响**：不影响现有六套合规模板运行，但补齐角色必需键校验可防止上游模板回归漏键，清理无引用模板可避免分发冗余资产。
- **最小修复**：在 `validate_inputs()` 中按 `template` / `profile` 补齐契约表必需框架键校验，并移除上述 6 个无引用旧模板文件。
- **复验**：运行全量 `unittest` 确认契约正反例与导出测试全部通过（非阻塞，不要求本轮强制修复）。

### R08 · P2 · 改进建议

- **依据**：`docs/cli.md:191`（分库显式传 `--separate-agent-db`）、`skills/biz-upgrade/SKILL.md`（`template-finalize` 衔接本机同步并分别报告模板版本与本机待办）、`skills/biz-init/scripts/project_init/cli.py:25,31-39`、`template_diff.py:803-811`。
- **触发**：① 先新建单后端应用（此时禁止传 `--separate-agent-db`），后续执行 `cli.py add agent` 时无 `--separate-agent-db` 参数可选，固定配置为同库；② `template-finalize` 在 `project-manifest.json` 与 `application.json` 已更新且 `doctor` 通过后，若 `.env.local` 存在 `rename_conflict` 等本机冲突，`startup.synchronize()` 在构造返回值时抛出 `ValueError`，使 CLI 只打印错误提示而未输出已完成的公开元数据更新 JSON。
- **影响**：默认同库符合主推约定，且 `finalize` 报错文案已明确“公开变更已完成，本机配置存在冲突，请用 dev update 核对”，未破坏文件一致性，但分库追加能力与结构化收尾输出可更完备。
- **最小修复**：按需为 `add` 子命令补充 `--separate-agent-db`（仅追加 `agent` 且存在 PostgreSQL 应用后端时生效），并在 `finalize_component()` 中将本机同步冲突记录到返回 JSON 字段后再按需返回非零状态码。
- **复验**：补充 `add agent --separate-agent-db` 与 `template-finalize` 本机冲突场景单测（非阻塞，不要求本轮强制修复）。

### R09 · 验收缺口

- **依据**：父仓 `docs/workflows/project-environment.md` §六阶段 6（“平台固定三个子仓提交，分别记录真实、模拟和未验范围；评审问题逐项复验，完成下表后才声明对应支持范围”）、§八分阶段实测版本记录、工单 `08-integration.md`（`Blocked by: 07、两仓固定提交`）。
- **触发**：对照父仓 `docs/workflows/project-environment.md` §八与本仓 `.scratch/project-environment/verification.md`：
  - 十组项目生成、WSL Compose 合并、UID 10001 只读/准备挂载探针及 `Java 17 + React + Agent` 空库启动/Chromium 登录/缺模型 503 禁发基于初始化器早期提交 `fedca29`（配应用 `b6f49ae`、Agent `6bf1c34`）；
  - `Python + React + Agent` 与 `React + Agent` 轻量应用空库启动/Chromium 登录/禁发及双克隆终端输入替身基于 `ec1d43d`（配应用 `f3de5ad`、Agent `6bf1c34`）；
  - 纯 React `/tools/` PowerShell 模块隔离基于 `54537ce`；
  - 三类 Git 异常与 Linux 容器内 Bash 缺 Git 基于 `713ce6c` 平铺 Python 项目（且提交前仅针对性复验 12 项单测，未重跑全量套件，遗漏了 `R01` 与 `R02`）；
  - 默认 `unittest discover` 中依赖 `PROJECT_INIT_PAIRED_SOURCES`、`PROJECT_INIT_XINJING_SOURCES`、`PROJECT_INIT_DEVELOPMENT_SOURCES` 的 25 项条件集成测试在最终提交上未在固定来源配置下留下同一版本的完整重跑记录。
- **影响**：各阶段提交之间存在实质脚本与 Git 边界代码变更（并引入了 `R01`、`R02` 回归），且修复 `R01`–`R05` 后将产生新提交，早期分阶段证据不能合并视作最终交付版本的验收通过证明。
- **最小修复**：无需扩写功能范围；待 `R01`–`R05` 修复且平台固定三仓提交后，在最终提交上统一重跑全量标准库测试及三组条件来源测试套件，并在 Windows PowerShell 与 Linux/WSL Bash 下复核根入口命令。
- **复验**：在 `verification.md` 记录固定三仓 SHA 下的完整测试命令、通过总数（0 失败、条件套件零跳过）及双平台执行结果，与历史阶段版本严格分列。

### R10 · 验收缺口

- **依据**：父仓 `docs/workflows/project-environment.md` §七跨仓验收清单（A1–A7）与二轮补充（R2-1 至 R2-4）、本仓 `.scratch/project-environment/verification.md#08`「仍需独立验证」与「复验与限制」、`self-review.md#未决风险`、工单 `02`/`05`/`06`/`07`/`08`。
- **触发**：核对本仓负责的生成产物与根入口在跨仓验收清单中尚未覆盖或仍以替身代替的环节：
  1. **A1（发布与部署）**：尚缺真实构建镜像逐层假秘密扫描、无私有文件干净标签/归档构建（`/` 与 `/tools/`）及真实容器（含外部 `*_ENV_FILE` 覆盖与生产只读目标挂载）启停实测（当前仅 WSL `docker compose config` 合并及 Python 基础镜像挂载权限探针）；
  2. **A3 / R2-1 / R2-4（目标交互核准与路由切换）**：此前专库实测均使用预置目标批准文件与一次性 `FIRST_ADMIN_FILE`，尚未从生成项目根入口实测交互终端直通内网库首次核准（显示 `server_addr`、`server_port`、`database_oid` 并输入 `yes` 或取消零写库）以及本机原生与开发 Compose 间切换路由重新核准；
  3. **A5 / 07（双克隆并跑与五 Skill 同步路径）**：尚缺两份克隆在同机不同端口同时启动运行验证，以及修复 `R01`、`R03` 后经 `biz-update` 只读计划到落盘的完整复验；
  4. **A6 / R2-4（IDE 共存、Linux 原生与纯前端首启探针）**：IDE 复用与拒停目前仅用回环 HTTP 替身验证，Linux 原生尚未跑通完整服务安装启停（仅容器内测 `help`/错误码），且 `verification.md:48` 记录的纯 React 项目首次安装后一次根健康探针失败尚未复现定位。
- **影响**：上述环节不构成当前已审离线逻辑的额外代码阻塞，但在补齐对应固定版本实测或由用户明确取消/接受具体风险前，按 `sdd-review` 规则不能判定“正式评审通过”。
- **最小修复**：不扩写本仓工具实现范围；在三仓固定版本联验阶段按本仓与平台/模板仓职责逐项补齐实测记录，并定位或连续复验纯前端首次安装后的健康探针表现。
- **复验**：逐项核对 `verification.md` 与父仓 `docs/workflows/project-environment.md` 中固定版本下的实测条目、方法与结果（或记录经用户明确确认的风险决定）。

## 评审历史

### 第 1 轮 · 首次评审

- **比较基准与交付版本**
  - 目标分支：`main`（`918097a1352757efe69243a1f7fe0e593eee7e54`，亦为 `git merge-base main d9211b1` 共同祖先）
  - 交付分支与提交：`feat/project-environment`（`d9211b19ea52d6c2eb77c8fe7dc6a46d4ab5f5be`，共 19 个提交，88 个文件变更，评审前工作区干净无未提交改动）
- **检查范围与证据**
  - 交叉核对文档：本仓 `AGENTS.md`、`docs/agents/{issue-tracker,triage-labels}.md`、`.scratch/project-environment/{spec,design,verification,self-review}.md` 与 `issues/01..08.md`、`docs/{startup.md,cli.md,design.md}`、`docs/startup/*`、`skills/biz-*/SKILL.md`，父仓 `docs/workflows/project-environment.md`、`docs/platform/contracts/project-startup.md`、`docs/adr/0001-versioned-database-migrations.md`，以及应用仓 `.scratch/project-environment/protocol-v2/*` 和六套现代模板 `startup.json`。
  - 本机离线实测证据：在 Windows + Python 3.13.9 执行全量标准库单测 `python -B -m unittest discover -s tests -v`（158 项：其中 `test_cli.IntegrationTests.test_agent_services` 双布局因 `R02` 失败，跳过 25 项条件来源测试；首次并发运行时因兄弟应用仓提交推进引发的 `test_java_react_app_only` 瞬态差异经单独重跑确认为通过），并在隔离临时目录离线复现核实了 `R01`、`R03`、`R04`、`R05`、`R06`。所有临时探针与缓存已清理。
  - 八张工单与关键专题核对摘要：

| 工单 | 核对专题（五 Skill / 根命令 / Git / 同步 / 冲突 / 单账号 / 首启 / 升级） | 代码与离线核对结果 | 验收状态 |
|---|---|---|---|
| `01-startup` | `startup.json` v2 校验器、单账号禁用 `DATABASE_MIGRATION_CREDENTIAL_FILE`、环境文件无插值精确加载与引号双射 | schema 与文档副本一致，正反例及编码/特殊字符用例通过；建议补齐角色专属必需键校验（`R07`） | 本仓离线通过（跨端加载随 `08` 固定版联验） |
| `02-public` | 平铺与单仓公开 `.env.example` 生成、`.dockerignore` 保护、Git 四态检查与历史无秘密 | 构建上下文保护与新建暂存检查到位，但 `environment.py:75` 引发 `test_agent_services` 回归失败（`R02`） | 阻塞（待修 `R02`） |
| `03-sync` | 三环境隔离渲染、同库七字段与桥接密钥共享、派生联动、改名迁移、手改保护、丢失密钥阻断、中断恢复 | 落盘事务锁、中断重算、改名冲突与丢失密钥阻断正确；但 `cli.py env` 吞没 Git 四态（`R01`），只读 `env --json` 漏算共享引发假冲突（`R03`） | 阻塞（待修 `R01`、`R03`） |
| `04-lifecycle` | `biz-add` 跨克隆接线重建、`biz-upgrade` 保护 `business_inputs`/已发布修订/轻量受管白名单/旧项目只读 | `business_inputs` 继承、`immutable_revision` 阻断、`light_managed` 来源校验均到位；受跨克隆拉取后只读 `env --json` 假冲突（`R03`）波及，另有 `R08` 非阻塞建议 | 阻塞（待修 `R03`） |
| `05-compose` | 开发 `development` 阶段与生产镜像隔离、`compose.prepare.yaml` 可写目标挂载与常驻只读、芯境公钥挂载、桥接地址文件/进程透传、清理旧双账号交接 | 已彻底移除旧交接脚本与迁移凭据挂载，单账号目标文件按服务隔离挂载，离线检查通过 | 本仓离线通过（真实容器与镜像层见 `R10`） |
| `06-dev` | `dev.ps1`/`dev.sh` 八命令、Python 3.13 校验、按锁安装收据、进程身份与 IDE 拒停、日志脱敏、首次启动终端收集 | 八命令协议、依赖顺序、回环空闲端口修复与 `FIRST_ADMIN_FILE` 仅传 `session_owner` 的 `prepare` 正确；存在 `-services` 局部执行端口派生回退与对端空基线破坏（`R04`）、本地登录未隔离宿主芯境变量（`R05`）及 `R06` 建议 | 阻塞（待修 `R04`、`R05`） |
| `07-skills` | 五个 `biz-*` Skill 流程、离线与脱敏红线、新增 `biz-update` 与生成项目 `AGENTS.md` 业务配置维护约束 | 五份 `SKILL.md` 与项目模板职责边界清晰，零旧脚本残留；但 `biz-update` 依赖的 `cli.py env . --json` 受 `R01`、`R03` 阻塞 | 阻塞（待修 `R01`、`R03`） |
| `08-integration` | 固定版本三仓联验、双平台验证、分阶段证据边界与开发自审核对 | 分阶段实测已覆盖单账号参考 SQL 与早期版本空库启动，但尚未在修复阻塞项后的固定版本重跑全套测试及补齐容器/内网交互/IDE/Linux 原生等实证（`R09`、`R10`） | 待补固定版验收证据（`R09`、`R10`） |

- **结论与依据**
  - 按 `sdd-review` 结论判定顺序，当前存在 5 项证据确凿的 P1 代码阻塞项（`R01`、`R02`、`R03`、`R04`、`R05`），判定为 **评审未通过**。待阻塞项修复并复验通过后，再进入“代码评审通过，验收待完成 / 正式评审通过”阶段的证据核对（`R09`、`R10`）。

## 实施方回归记录（初审后，待独立复审）

以下为实施方取证，不更新上面的初审结论、编号或工单状态。统一复验版本为初始化器 `41b847b`、应用 `cfab952`、Agent `df15655`。完整执行条件见[验证记录](verification.md#初审后固定版本复验)。

| 编号 | 实施与回归证据 |
| --- | --- |
| R01 | `f7678ad`。环境 CLI 仅转发 GitBoundaryError，其余异常统一脱敏。test_env_git_diagnostics_and_untrusted_names 覆盖预览和应用两条路径上的 Git 故障、根目录错误、未忽略、已跟踪，以及无效编码。 |
| R02 | `f7678ad`。固定路径按白名单显示，其他受管文件最多显示组件下的 .startup 或 .runtime，未知 .env 文件名隐藏。test_agent_services 双布局先失败后通过，根命令和环境 CLI 均复验。 |
| R03 | `f7678ad`。只读计划在内存中比较持久化同库项和桥接值，仅报告待生成密钥。test_shared_target_and_secret_lifecycle 禁止预览调用随机生成，验证真实冲突及丢失保护。test_add_and_pull 两种后端用自定义连接分别验证乙端预览无落盘、变更清单与应用一致。 |
| R04 | `b4e67e0`。test_scoped_updates_preserve_peer_ports、test_scoped_update_compares_partial_peer_without_touching_it 和 test_first_interactive_scope_records_peer_baseline_once 覆盖选择范围、手改值、空克隆首次录入与后续改端口。未选服务不启动，局部同步保留已有对端文件。 |
| R05 | `b4e67e0`。test_login_inputs_follow_session_owner_only 复验两种登录模式。只给已启用芯境的会话负责方保留继承输入，检查阻断项与子进程参数。真实芯境生成矩阵通过。 |
| R06 | `b4e67e0`。无 derive 账号的交互替身先复现两次提问，修复后仅一次。 |
| R07 | 保留建议。固定来源的两种应用后端与 Agent 均包含契约列出的角色字段。另在内存删除 Java AUTH_LOGIN_MODE 或 Agent OPENAI_MODEL，现有 parse 仍可接受。未变更公共校验器或清理旧资产，新增强制约束须先协调模板副本。 |
| R08 | `41b847b`。test_finalize_reports_committed_metadata_on_local_conflict 验证元数据已更新、本机原值不动、返回非零及带脱敏 local_changes、local_error 的 JSON。未扩大追加命令选项，文档注明显式分库限新建组合。 |
| R09 | 本仓完整离线、真实配对、开发阶段和芯境来源复验见验证记录。Linux 原生全套八命令及平台最终版本联验仍待平台确认。 |
| R10 | 仅补双人克隆的预览到应用。未连接真实数据库、启动生产或执行镜像层、IDE、真实内网交互与整组服务验证。前端首次探针偶发失败仍待定位。 |
