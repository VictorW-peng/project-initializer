# 复现与交回清单

## 02 · 2026-12-27 本仓离线自验

先执行 [02](issues/02-python.md)，平台续派后再执行 01。Windows 内嵌初始化器 main 工作树，沿用既有未提交更改。按 V1 隔离用户目录、临时目录与 Git 配置，来源只配内嵌 app-project-templates main，Agent 路径不可用。未使用安装版技能。

| 输入 | 核验与边界 |
| --- | --- |
| 已提交 app HEAD | 版本标题为「refactor: 仓库更名为 app-project-templates，Java 模块 platform-* 改为 app-*，前端基座 src/platform 迁至 src/base」。临时导出普通 Python 与 Java，核对根路径 15010/15012、宿主覆盖、HTTP 80、镜像端口、项目改名、锁图与无 Agent。该版本无 PY1 会话字段及应用范围导出，体检提示核对版本。原认证规范无引用，未强求额外样例。 |
| 合成输入 | 在临时 HEAD 公开副本叠加 PY1 三环境默认值、组件 Compose 同名透传，独立测试 `/tools/` 与 15210/15212、React 和 uv 锁图、双库 SQL 与外置 SQL 原样保留。另以最小相对文档链覆盖两种后端，缺件拒绝交付或体检报错。私有覆盖只用哨兵，PowerShell 5.1、7 和 Git Bash 验证有值、空值覆盖及输出不含值。临时 Git 夹具验证 `--adopt-template` 保留业务部署设置。 |
| PY1 开发工作树 | 平台告知 PY1 已交付，静态比对公开 `compose.yaml` 空键及 `scripts/export_openapi.py` 选项、身份锚点，确认新标准文档的两个相对链接。未从工作树导出、未执行上游脚本。开发版派生、提交后复验与 V3 归平台，不能用夹具替代。 |

**失败与修复。** 首轮 4 项测试出现 12 个断言失败，另 3 项出现 16 个断言失败与 1 个应用归属缺键错误。修复应用接线、容器端口、私有覆盖和规范链接后 7 项通过。升级保护在改动前即通过，沿用现有分区。追加导出选项、无效时长与持久化开关反例，先出现 3 个失败，修复后定向 10 项通过。随后按 PY1 公开组件格式复现空键透传误报，体检现区分组件透传与根编排必填引用，拒绝本机来源和错误环境。测试自身曾将插值中的同名变量重复计为键，已改为按行断言。

**最终结果。** V1 单来源 10 项 88.931 秒，退出码 0，无失败或跳过。关联回归 14 项 146.809 秒，退出码 0，无失败或跳过，覆盖根资产、Java 普通应用、路由和锁、隔离配置、runtime-config、Python 锁图、容器端口、Windows 首检与平铺只读检查。两组有重合。`git diff --check`、11 个 Python 文件语法和本单 Markdown 本地链接通过。

**01 接续。** 保留 `wiring.application` 的会话负责方、业务入口和通用目标，沿用 `auth_references`。服务选择、UI 挂载、成对资产、桥接和专用代理优先级归 01。无 Agent 的 Python 和 Java 必须继续在单 app 来源下通过。不在本轮安装、同步快照、构建、启服、连库或访问模型。浏览器身份与授权、生产网关、真实容器、Linux 原生、PG 和 Oracle 均未测。开发编排 local 与镜像 production 入口冲突独立保留。

## 01 · 2026-12-27 本仓离线自验

平台在 02 后同一派发中续派 01。初始化器、应用和 Agent 三个内嵌仓均为 main。只运行标准库用例及生成脚本的临时命令替身，未使用已安装技能。下列结果相互有重合。

| 阶段 | 结果 |
| --- | --- |
| 首轮红测 | 4 项中 2 失败、2 错误。复现 `AppModule[agent]`、入口配置和清单缺失。首轮隔离交付两项失败，原体检强制页面并要求 API 模式带模块。按 R2 真实 `rewriteAgentPath` 和路径白名单核对后通过。 |
| 附加反例 | 升级原先漏掉测试宿主和组件外锁，预览误把工作树组合当作 HEAD，均先复现再修正。侧栏默认不注册路由，旧的页面和安装时刷新锁断言已更新。 |
| 已提交 Git | app 同 02，Agent 标题为「fix(framework): harden mcp-service contracts, integration lifecycle, and tests (#40)」。本地预览已检出 app HEAD 缺 `combinations/react-agent`，拒绝用未提交内容代替。Agent 单服务、无版本目录隔离与普通 Java、Python 仍跑。 |
| 受控目录预验 | 临时归档上述 HEAD 的应用公开模板、规范、Agent 后端和前端模块。只叠加已核对的组合声明与锁、R2 模块契约、注册表、业务槽、路由与代理相关文件、J2 公开应用配置与权限 SQL、标准文档、PY1 导出脚本及 Compose、Agent 业务适配与前端入口等公开文件。单独取 `test-host/package.json`，未复制测试宿主到产物。不读私有环境。这个混合夹具用于初始化器预验，无正式发布基线。 |
| 主轮 | 47 项 151.277 秒，退出码 0。43 通过，4 跳过，无失败。跳过的是依赖已提交组合锁的 `test_committed_host_pair_when_available`、`test_frontend_routes`、`test_incremental` 与 `test_git_sources`。独立受审目录测试全部实际运行，含侧栏新建与追加、根路径独立页、子路径 API 和多入口、错锁与路由冲突、交付后失败回滚、代理和绑定篡改。PowerShell 5.1、7 和 Git Bash 只调用临时替身检查子进程变量。 |
| Escape 增量 | 新增静态断言先失败，修复后 `AgentPlanTests` 7 项通过。更新公开组件副本后再跑 `test_drawer_and_append` 和 `test_python_multiple`，2 项 37.466 秒均通过，退出码 0。只给 panel 绑定键盘处理，检查作用域、已消费事件、输入法与连按，侧栏与悬浮窗复用上游 `useChatOverlay`。真实确认框、历史浮层、收起与焦点顺序由平台浏览器复验。 |

同版公开入口和依赖核对见[设计](design.md)。静态比对 Agent 模块导入与测试宿主，复用宿主 React/DOM，缺口为 11 项运行依赖与 2 项类型依赖。生成后除根身份外的组合锁逐项一致。未生成密钥。实际运行先按部署环境提供 `AGENT_ID`、两端共享的 `AGENT_BRIDGE_TOKEN` 与数据库、模型设置，授权和登录复核由业务后端负责。未做上游全工作树导出、真实安装或构建、启服、接库、模型、SSE、浏览器、生产部署及独立复审。PY2 实际应用端接线由平台核对。平台报告的五组实际导出与 R2 预算不计作本仓实测。

### 复跑 01

沿用下方 V1 的隔离设置，`PROJECT_INIT_SOURCES` 指向两份已提交 Git 来源。另将 `PROJECT_INIT_PAIRED_SOURCES` 指向受审公开 app、agent 目录的来源配置，指定 `TEST_BASH`。运行 `python -B -m unittest -v test_agent_composition test_lock_sync test_assets test_cli.CommandTests test_template_diff.TemplateDiffTests.test_chat_dependency_changes_outside_the_component_are_manual test_runtime_scripts.ScriptTests.test_scoped_agent_start_environment`。主轮另含上述三个 CLI 组合用例、普通 Java 与 Python、交互本地来源与目录隔离、脚本顺序中断、升级分区和回滚。公开副本和 Git 结果分别记录。

## V1 · 本仓离线

1. 先读 `~/.codex/references/temp-cleanup.md`。用独立 PowerShell 会话在初始化器根执行，使用本仓 CLI。下面的路径按内嵌布局解析。确认平台 `sources.workspace.json` 只指向受审的 app 与 agent。需要预验未提交版本时，由平台将 `$src` 换成仅指向同版公开副本的隔离配置。副本须包含应用模板、规范、所选组合目录，以及 Agent 后端与按需前端模块。按[首批隔离步骤](../foundation-local/verification.md)排除工作区、私有文件、缓存和链接。目录来源没有提交基线，不证明升级及正式版本兼容。
2. Git 本地来源按提交导出，未提交工作树不随 `--no-commit` 带入。用本地 Git 夹具固定版本，分别测同版追加、HEAD 前进、原基线缺失与升级回滚。先在只配 app 时跑普通 Java 和 Python，再在双源下跑完整 01 范围，核对跳过原因。用替身拦截包管理器、模型、数据库、安装和启动调用。

```powershell
$ErrorActionPreference = 'Stop'
$run = Join-Path $PWD ('.codex-temp/' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run -ErrorAction Stop | Out-Null
$env:TEMP = $env:TMP = $env:TMPDIR = $run
$env:USERPROFILE = Join-Path $run 'clean'
$env:GIT_ALLOW_PROTOCOL = 'file'
$env:GIT_CONFIG_GLOBAL = 'NUL'
$env:GIT_OPTIONAL_LOCKS = '0'
$env:PYTHONPATH = "$PWD/skills/biz-init/scripts;$PWD/tests"
$src = (Resolve-Path ../sources.workspace.json).Path
$env:PROJECT_INIT_SOURCES = $src
$cli = (Resolve-Path skills/biz-init/scripts/cli.py).Path
python -B -m unittest -v test_cli.IntegrationTests.test_java_react_app_only test_cli.IntegrationTests.test_frontend_routes test_cli.IntegrationTests.test_incremental test_bases.BaseExportTests.test_python_web_swaps_ports_and_keeps_the_dependency_graph test_template_diff.TemplateDiffTests.test_template_finalize_agent_and_rollback
if ($LASTEXITCODE) { throw 'Targeted tests failed' }
```

上述双来源命令留给 01。02 在 V1 设置环境后单独运行以下命令，`TEST_BASH` 指向已安装的 Git Bash。CLI 预览只说明选择和来源。

```powershell
$config = @{source_mode='local'; app=@{local_path=(Resolve-Path ../app-project-templates).Path}; agent=@{local_path="$run/missing"}}
$src = $env:PROJECT_INIT_SOURCES = "$run/app.json"
[IO.File]::WriteAllText($src, ($config | ConvertTo-Json))
$gitRoot = Split-Path -Parent (Split-Path -Parent (Get-Command git.exe).Source)
$env:TEST_BASH = Join-Path $gitRoot 'bin\bash.exe'
$cases = @(
    'test_assets.RootAssetsTest.test_python_application_and_snapshot_instructions'
    'test_bases.BaseExportTests.test_python_web_container_and_lock'
    'test_runtime_scripts.ScriptTests.test_windows_python_private_settings'
    'test_runtime_scripts.ScriptTests.test_bash_python_private_settings'
    'test_cli.IntegrationTests.test_python_host'
    'test_cli.IntegrationTests.test_python_application_settings_and_doctor'
    'test_cli.IntegrationTests.test_auth_standard_relative_references'
    'test_template_diff.TemplateDiffTests.test_python_application_preserves_deployment_on_adopt'
    'test_cli.IntegrationTests.test_missing_runtime_config_prevents_delivery_and_fails_doctor'
    'test_cli.IntegrationTests.test_java_react_app_only'
)
python -B -m unittest -v @cases
if ($LASTEXITCODE) { throw '02 targeted tests failed' }
```

## V2 · 最短派生路径

沿用 V1 隔离会话，先用单 app 来源执行两条 Python 路径。01 另用新目录与双来源运行 Java 路径。任何正例失败只停止该用例，先定位来源或接线问题。

```powershell
function Invoke-FoundationCli {
    python -B $cli @args
    if ($LASTEXITCODE) { throw 'Initializer command failed' }
}
$local = @('--source-mode','local','--sources',$src)
$common = @('--name','Ledger','--project-id','ledger','--no-commit') + $local
$site = @('--public-path','/tools/','--port','frontend=15210','--port','backend=15211')

Invoke-FoundationCli new "$run/python" --base python-react @common
Invoke-FoundationCli doctor "$run/python" --json
Invoke-FoundationCli new "$run/python-tools" --base python-react --public-path /tools/ --port frontend=15210 --port backend=15212 @common
Invoke-FoundationCli doctor "$run/python-tools" --json

# 01 另开双来源会话，重建上面的公共参数。
Invoke-FoundationCli new "$run/direct" --base java-react --capabilities agent @common --dry-run
if (Test-Path -LiteralPath "$run/direct") { throw 'Preview wrote files' }
Invoke-FoundationCli new "$run/direct" --base java-react --capabilities agent @common
Invoke-FoundationCli doctor "$run/direct" --json

Invoke-FoundationCli new "$run/added" --base java-react @site @common
Invoke-FoundationCli doctor "$run/added" --json
Invoke-FoundationCli add agent --target "$run/added" @local --dry-run
Invoke-FoundationCli add agent --target "$run/added" @local
Invoke-FoundationCli doctor "$run/added" --json

```

- **01**　换全新目标对调根和子路径，比较同路径新建与追加。先核对默认右侧栏，再按最终选项复跑仅 API、独立页、内嵌、悬浮及多入口。仅 API 删除夹具中的聊天模块与组合锁，仍须成功；同样输入选 UI 应失败。校验完整锁图、DEV 与生产分支、密钥缺席、公开配置和路径优先级。对原型、注册表、包锁和代理分别制造冲突，比较前后字节，检查清单未提前推进。
- **02**　只配 app，核对 Python 实际端口与同一前端、包锁及快照导出入口。测试同时覆盖普通 Java，防止按 Python 键改写 Java。两单的预验都须在受审 Git 版本上另起新目录重做，临时输出只按创建记录清理。

## V3 · 平台单独运行

仅在平台获准的派生项目中进行。先按各服务交付说明配置外部依赖，按新建或追加指引由 DBA 处理数据。按首批流程用根 `scripts/check.ps1`、`scripts/install.ps1` 和各服务原生 `service.ps1` 检查、安装、验证与构建。核对依赖锁前后不变。运行、浏览器和部署测试由平台分配，完成后逆序停本次进程。

- **01**　用应用仓 J2 样例与 Agent 05 确定性替身。先看原成员和台账，再问在用工装，换数据复问。测试权限四组合、只撤台账仍能看本人已交付回答但禁止复用、撤助手后历史不可读、超时不答空集。两次登录单退、停用全撤、同人重登与换号不能接管原运行。断流重连核对最后事件位置、无重复交付，网页和 API 凭据互斥。生产网关与 Vite 分别测路径和服务头隔离。对照上游构建预算，不放宽门槛。
- **02**　平台在派生 `services/backend` 按 PY1 用 `.\.venv-windows\Scripts\python.exe scripts/export_openapi.py --scope application --output <临时绝对路径>`。仅在对应派生前端会话显式设 `OPENAPI_SOURCE`，运行 `npm run api:sync`、`npm run api:check` 后再验证与生产构建。核对没有重复 `/api`、内部操作或 local 演示混入。按 PY1 使用获准独立空库和固定 `app` schema，不能照搬 Java 临时 schema。核对 `/health/readiness` 后实测登录、管理、业务和撤销。
- 未覆盖的真实模型、生产网关、Linux、容器、Oracle 分列。首批已知 Java 开发 Compose 与生产镜像环境冲突不能据静态体检销项。工作树、正式版本、运行验收和评审分别报告。

## 首轮评审修复

2026-12-27，内嵌 main，按[首轮意见](review.md)自验，待平台复审。沿用 01 隔离目录、无提交模式、仅本地来源与临时命令替身。普通 Java 与 Python 用已提交 Git HEAD。助手使用 01 的受审混合夹具，另叠加 PY2 的 `src/app/{api/agent_access.py,system/agent_access.py,bootstrap/init_app.py,core/config.py}` 和 R2 的公开代理及模块文件。三个环境的公开桥接开关用 `false`，编号和鉴别值用空声明。未复制真实开发配置、未读私有覆盖。此夹具只验交付接线，不能运行完整应用。

| 评审项 | 修复前 | 本仓复验 |
| --- | --- | --- |
| R01 | 反引号业务路由未拦截，新增同路径后体检也放行。API 模式的专用变量改接通用变量或以它兜底仍通过。 | 新增独立页前、体检时检查清单字面量和代理声明。覆盖单引、双引、反引号、路径常量、子路由、注释、相近路径与错误回退。公共项目树逐文件比对，冲突时内容保持不变。 |
| R02 | 两种基座 121 字符标识都能预览成功。 | `python-backend` 和 `python-react` 的 120 字符标识通过。受控派生环境实查服务名为 128 字符。121 字符在生成前与篡改后体检均失败。Java 未加此限制。 |
| R03 | 缺失效后暂停机制，原页面每次重挂都会重新挂载聊天。 | Node 内置 TypeScript 直接执行身份模块，用内存 location 与 history 模拟根路径和 `/tools/`。按原逻辑及本轮模板各模拟最多六次助手 401、宿主复核成功后重挂，复核从 6 次降至 1 次。切换后地址从 `/chat/S` 与 `/tools/chat/S` 分别回到各自入口。覆盖首访、旧订阅、重复通知与手动重开，断言页面分支与回调接线。模拟未挂载真实 React。 |
| R04 | 两种 PowerShell 与 Git Bash 中，缺编号、空白共享值均无提示。 | Windows PowerShell 5.1、PowerShell 7、Git Bash 的 check 只提醒启用桥接的后端和助手。输出不含测试值。未选桥接与算法角色不报警，原启动替身的角色隔离通过。 |
| R05 | 缺访问实现仍能交付，缺桥接开关会被自动补齐，带实现时仍显示旧占位警告。 | 启用前核对 Python 模板的访问实现、挂载、配置字段及三个环境的声明。缺项新建无目标，追加冲突原树不变，已生成工程删注册后体检指向相应文件。未选助手不要求 PY2，已配对来源无旧提示。 |

### 复跑范围

沿用 V1 环境并配置 `PROJECT_INIT_PAIRED_SOURCES` 与 `TEST_BASH`。身份模块测试使用 Node 24.18 的 `--input-type=module-typescript`，无该能力时仅此项跳过。初始化器仍只用 Python 标准库。

```powershell
python -B -m unittest -v test_agent_composition test_runtime_scripts.ScriptTests.test_bridge_check test_runtime_scripts.ScriptTests.test_scoped_agent_start_environment test_bases.BaseExportTests.test_python_web_swaps_ports_and_keeps_the_dependency_graph test_cli.IntegrationTests.test_java_react_app_only
python -B -m unittest -v test_agent_composition.AgentPlanTests.test_chat_routes test_agent_composition.AgentDeliveryTests.test_conflicts_no_write test_agent_composition.AgentDeliveryTests.test_root_page_and_postcheck_rollback
```

主轮 21 项用时 234.891 秒，20 通过，1 失败，无跳过。唯一失败为 `test_java_react_app_only` 在较深的 Windows 临时目录解包 `FileNameLengthLimitExceededException.java` 报 Errno 2。仅缩短本次临时目录到仓内 `.codex-temp/e9a3` 后单项复跑 17.552 秒通过。全部 21 个用例均有通过记录。补入路径常量后的第二条命令 3 项用时 78.822 秒，均通过，覆盖与主轮重叠。

未安装或构建应用，未启动真实进程、访问服务、数据库或模型。待平台用完整新版来源复审，真实挂载页面复验持续拒绝、同人聚焦、换号、跨标签、手动重开和历史链接。暂未验证正式提交版组合、Linux 原生、部署代理与后端权限运行结果。

## R03 · 路由变体增量

2026-12-27 核对宿主 `create-module-router.tsx` 的默认匹配。`python -B -m unittest -v test_agent_composition.AgentPlanTests.test_identity_reset_and_manual_resume` 使用 Node 内存地址模拟。修复前 `/Chat` 和 `/tools/Chat` 各触发 6 轮，两个子用例失败。`identity.ts` 改为按段解码，编码斜杠保留在当前段，匹配忽略大小写。复跑 1 项通过（0.682 秒）。两种前缀各验 `Chat`、`CHAT/S`、`%63hat/S`、`ch%41t/`、`%43%68%61%74/S`，均只复核一次并停在标准入口。相邻路径、额外前缀、编码斜杠、坏转义、普通 `/app` 保持原地址，不暂停。真实路由与宿主挂载由平台复验。

## 第六批 · 聚焦复核期间的身份失效

宿主聚焦复核时 Suspense 隐藏子树，布局效果先清理，助手请求仍在进行。原先 Provider 的 watchChat 与槽的 onChatReset 都已退订。仅这两处改用 useEffect，与请求存活周期对齐。真实卸载继续 dispose 并取消订阅，内嵌面板键盘监听保留布局效果。身份协议和路径处理未改。

- 红测 `test_suspense_keeps_identity_subscriptions` 在两个模板各失败一次。旧绑定在真正卸载后收到通知的反例补到 `test_identity_reset_and_manual_resume`。
- 临时离线对照使用 React 19.2.5、jsdom 27.3.0 与内存转译的实际模板，挂载独立页和抽屉，聊天组件与宿主复核用替身。先挂起 Suspense 下的读取，再分别于遮挡中和恢复后发出 viewer_changed。原模板两种入口在遮挡期间均为 0 次额外复核，恢复后均为 1 次。修复后四组均为 1 次复核、1 次重置，旧界面关闭，独立页清地址并暂停。手动重开后重放旧通知、卸载后再通知均没有额外复核。
- 本地应用和助手 Git HEAD 经 PROJECT_INIT_PAIRED_SOURCES 提供，隔离临时根、HOME 与 Git 配置。下列 6 项 108.363 秒通过，无跳过。包含新建、追加、根与子路径、失效与换人、轻量纯聊和体检。

```text
python -B -m unittest -v test_agent_composition.AgentPlanTests.test_suspense_keeps_identity_subscriptions test_agent_composition.AgentPlanTests.test_identity_reset_and_manual_resume test_agent_composition.AgentPlanTests.test_escape_is_owned_by_the_active_layer test_agent_composition.AgentDeliveryTests.test_drawer_and_append test_agent_composition.AgentDeliveryTests.test_root_page_and_postcheck_rollback test_light.LightDeliveryTests.test_chat_and_doctor
```

平台和应用前端已收到两个模板的接法。前端方另报轻量抽屉临时副本两种顺序通过。本仓未执行浏览器、真实请求、构建或服务启动，实际派生组合由平台复验。
