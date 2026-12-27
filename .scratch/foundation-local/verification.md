# 03 · 生成与派生项目验收清单

已执行 V0、V1。V2–V4 由平台对 01、02 新组合分阶段执行。命令按 Windows PowerShell 编写。用新会话、独立临时目录，先读本机临时清理约定，确认输出路径未占用，完成后仅清理本次自建且已无用的产物。每条正例要求退出码 0，任一步失败即停止该用例，保留脱敏错误和未测项。

## V0 · 实施前只读基线

初次只读调查时，平台内嵌 `project-initializer`，`main`，启动时工作树干净，Windows、Python 3.13.9。阅读仓内规则、设计、历史规格和评审、CLI、清单、脚本及现有测试。仅执行内存预览，未读取平台配置或应用模板，也未验证上游实际文件。

| 输入 | 实测 | 改后期望 |
| --- | --- | --- |
| `--base java-react` | frontend、backend，来源 app，`wiring.agent=false` | 保持 |
| `--interactive` 四次回车 | 多出 agent、来源 agent 和 15016 | 与上一行一致 |
| `--base java-react --capabilities agent` | frontend、backend、agent | 保留显式选择 |
| `--base none --capabilities mcp` | 成功，来源 app、mcp，端口 15017 | 非零，目标不存在 |

复现命令在初始化器根目录执行。禁用个人来源，禁止调用 Git，`git` 模式预览不会拉取远端。仅列出角色和来源键。

```powershell
@'
import contextlib, io, json, os, sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, "skills/biz-init/scripts")
from project_init import cli, source
os.environ.pop("PROJECT_INIT_SOURCES", None)
dst = Path(".scratch/foundation-local/preview-never-created")
assert not dst.exists()
base = ["--base", "java-react"]
with patch.object(source, "_user_sources_path", return_value=None), patch.object(source, "git", side_effect=AssertionError):
    for flags in (base, ["--interactive"], base + ["--capabilities", "agent"], ["--base", "none", "--capabilities", "mcp"]):
        with patch("builtins.input", side_effect=[""] * 4), contextlib.redirect_stdout(io.StringIO()) as out:
            code = cli.main(["new", str(dst), "--name", "Foundation", "--source-mode", "git", "--dry-run", "--no-commit", *flags])
        print(flags, code)
        if not code:
            p = json.loads(out.getvalue())
            print(list(p["components"]), list(p["sources"]["repos"]), p["wiring"]["agent"])
        assert not dst.exists()
'@ | python -B -
```

## V1 · 初始化器回归与反例

**实施记录**　Windows、Python 3.13.9，本仓 CLI 和平台内嵌 Git 源的已提交 HEAD。应用仓有未提交改动，测试只验证已提交版本及受控夹具。仅在本次专用临时目录测试导出，隔离用户配置，Git 传输限本地 file 协议。

| 03R | 失败证据 | 修复与验证 |
| --- | --- | --- |
| 1 锁 | 错误顶层版本、锁根名称或依赖能被覆盖或放行，doctor 对错误锁根仍报零错误。 | 导出前和体检共用 `read_package`。核对名称、版本和四组直接依赖。缺锁、错误锁根阻断且源文件不变。仅受管的 react-markdown 单项缺失可以待同步，其他分组漂移仍失败。 |
| 2 来源 | 原来按三个仓的存在性整组跳过，部分测试直接复制工作树。 | 每项检查实际依赖的配置源。仅 app 和平台双源均跑真实 Java + React CLI 导出和完整锁图比对。确认注册表、Vite、Nginx 保真，清单不含本机路径。私有哨兵、缺锁、缺源和追加冲突在隔离副本构造。 |
| 3 代理和原生入口 | 错误 Compose 目标、Agent 注册、Vite/Nginx 转发、子路径 Cookie 未拦截或未同步。首轮回归暴露 Nginx 模板变量干扰，归一化变量后通过。 | 根与 /tools/ 区分宿主与容器端口，保留可选插槽，拦截实际挂载和直接转发。核对 local/test 回环来源及生产不注入域名。V4 按两份已提交 service.ps1 与 Windows 分派脚本校正。 |

初始 6 个定向用例复现 17 处失败（含子用例）。按 [README](../../README.md#验证) 发现用例，仅在本次运行跳过会监听 HTTP 的状态探针。其余脚本测试使用替身，锁同步测试使用本地 npm 替身。各轮单独计数。

| 轮次 | 发现 | 通过 | 跳过 | 失败 |
| --- | ---: | ---: | ---: | ---: |
| 平台双源 | 62 | 61 | 1 个 HTTP 探针 | 0 |
| 仅 app，补充两项离线用例后 | 64 | 54 | 9 个依赖 agent，1 个 HTTP 探针 | 0 |
| 最终定向复验，含补充用例 | 仅 app 23，双源 25 | 23 和 25 | 0 | 0 |

定向复验覆盖 test_assets、CommandTests、普通应用导出与完整锁图、锁和代理反例、认证配置与源锁错误。双源额外复验增量追加及 Agent finalize 回滚。保留 Agent 内部与外部 MCP 文件哨兵、浏览器代理检查和设计文档历史章节。未改 AGENTS.md。未验证任意定制代理语法，未变更显式 Agent 的注册表接线策略，P1 已知类型声明和聊天依赖风险仍待后续 Agent 专项验证。

**03F 复现 V1**　初始化器根目录，新开 PowerShell，按清理约定分配唯一临时目录。双源使用平台配置。仅 app 时把环境变量改为临时配置文件路径，app 指向同一应用 Git 源，agent.local_path 指向不存在的受控路径以覆盖内置默认。

```powershell
$run = Join-Path $PWD ('.codex-temp/' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run -ErrorAction Stop | Out-Null
$env:TEMP = $env:TMP = $env:TMPDIR = $run
$env:USERPROFILE = Join-Path $run 'clean'
$env:GIT_ALLOW_PROTOCOL = 'file'
$env:GIT_CONFIG_GLOBAL = 'NUL'
$env:GIT_OPTIONAL_LOCKS = '0'
$env:PROJECT_INIT_SOURCES = (Resolve-Path ../sources.workspace.json).Path
$env:PYTHONPATH = "$PWD/skills/biz-init/scripts;$PWD/tests"
# Windows 使用 Git Bash。HTTP 探针只使用本机随机回环端口与替身。
$env:TEST_BASH = Join-Path (Split-Path (Split-Path (Get-Command git.exe).Source)) 'bin/bash.exe'
if (-not (Test-Path -LiteralPath $env:TEST_BASH)) { throw 'Set TEST_BASH to Git Bash' }
python -B -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw 'V1 failed' }
rg -ni 'mcp|15017|demo-tools|definition_version|APP_SERVICE_VERSION' skills tests README.md docs
```

### 03F · 首轮修复自验，待平台复审

2026-12-26，Windows，Python 3.13.9，Windows PowerShell 5.1 与 Git Bash 5.2。平台来源由 `../sources.workspace.json` 指定，Git 源仅读已提交 HEAD。临时根隔离来源、用户目录、依赖回执、Git 夹具和测试产物。首轮 7 项定向测试出现 23 个失败断言（含子项），另有 3 项脚本测试出现 5 个失败断言，生成说明测试失败 1 项。自审追加的两个边界用例也先复现失败。各轮独立计数。

| 编号 | 失败或原行为 | 修复及自验要点 |
| --- | --- | --- |
| R01 | Maven 派生名与 Linux 编译后检查不一致，升级可覆盖本地脚本 | `test_bases` 核对 POM、toolchain、Linux 和 Windows 入口、Dockerfile。`test_template_diff` 两个提交间保留本地合并区，即使选择采用模板也不覆盖。 |
| R02 | 逐一缺少三环境 runtime-config 仍能交付 | `test_missing_runtime_config_prevents_delivery_and_fails_doctor` 分别从来源和产物删除文件。新建拒绝且无目标目录，体检指出缺失文件，公开运行时副本保持可选。 |
| R03 | 通用代理错误被健康检查规则掩盖，前缀下 MCP 转发和错误回环源可通过 | `test_check_local_routing_and_lock` 和 `test_default_http_origin_and_invalid_template_routes` 检查 Vite 目标变量与通用重写、Nginx 精确和前缀路径、模板变量边界、MCP 转发及 Java local/test 来源。包含错误模板新建不落盘、合法子路径与可选分支。只识别标准声明，任意定制语法需另审。 |
| R04 | 宿主端口改写误入镜像探针和内部端口 | `test_web_container_ports_are_independent_of_host_ports` 对默认、自定义及互换端口逐文件比较两份 Dockerfile 和组件 Compose，仅保留 JAR、宿主映射、前端访问宿主目标的预期差异。CLI 检查两份根 Compose 的 15210/15211 映射与 backend:15011。 |
| R05 | 原生脚本成功输出明确已停止却被判为 Unknown | 两端替身覆盖精确停止句、成功退出、非零退出和附加行。PowerShell 覆盖无退出码。保留退出码 3、Stopped、HTTP 可达、未就绪与未知状态测试。 |
| R06 | 80 端口网页来源仍带端口 | Java 回环来源和 React 本机消息来源使用同一规则，保留无关来源。验证 80、默认及自定义端口。生产域名由部署者提供。 |
| R07 | 旧说明声称同源提交变化一律拒绝 | `test_add_preview_keeps_existing_component_source` 修复前已通过。两个提交的追加预览保留原仓与原组件基线，新组件记录新提交，原清单未写入。修订命令说明。 |
| R08 | 现代 React 安装成功仍报告缺依赖 | Git Bash 替身识别 `node_modules/.linux-dependencies`，记录对 `flock`、`curl` 的工具查找。未在真实 Linux 安装或调用应用。 |
| R09 | 开发 Compose 和 Java 镜像的运行环境冲突 | 生成说明测试核对 `TOKEN_SECRET` 和生产要求。按已提交 `scripts/linux/container.sh`、`runtime.sh`，镜像强制 production，开发 Compose 传入 local 会在环境检查失败。仅披露限制，未修改认证、镜像环境或部署路线。 |

**03F 实测结果**　平台双源首轮 V1 发现并通过 71 项，0 跳过。补入生成说明测试和自审边界后，仅 app 的 V1 发现 72 项，通过 63 项，跳过 9 项需要 Agent 来源的测试。最后用双源定向复验 9 项全通过，覆盖上述补充、追加和显式 Agent 根路径与子路径。三轮均无失败。两次完整发现都运行了本机回环 HTTP 替身。`git diff --check`、Python AST、模板清单 JSON、PowerShell 语法和 `bash -n` 均通过。

最终双源定向复验沿用上面的临时目录与来源设置。

```powershell
python -B -m unittest test_cli.IntegrationTests.test_default_http_origin_and_invalid_template_routes test_cli.IntegrationTests.test_check_local_routing_and_lock test_assets test_cli.IntegrationTests.test_incremental test_cli.IntegrationTests.test_frontend_routes -v
```

**待验**　此轮只验证初始化器导出、静态体检及脚本替身。未安装应用依赖、构建、执行真实原生服务、访问数据库或部署容器。V2–V4、新版模板、登录成员业务实测、生产 HTTPS 和真实 Origin 由平台另验。R09 容器运行前提尚未解决。复审结论以平台后续记录为准。

### 03F2 · R10 Windows 首次检查自验，待平台复审

2026-12-26，Windows PowerShell 5.1 与 PowerShell 7.6.11。沿用 V1 的隔离配置，单独指定内嵌应用 Git 源，核对派生清单来源为已提交 HEAD。三个全新临时项目均无 Agent、依赖目录、构建产物与私有覆盖。

- **修复前**　先运行新增回归测试，两版 PowerShell 的统一入口子项均失败，传统入口正常。再用原脚本从已提交模板生成根路径项目。两版均退出 1，后端误报 `service.ps1.env.localpom.xml`，前端误报 `service.ps1.env.localpackage.json package-lock.json .npmrc`。
- **修复**　`if` 只有一个输出时，PowerShell 会将该值解包成字符串，后续 `+=` 便会拼接文件名。将 `Test-Component` 的 `$files` 显式声明为 `[string[]]`。前后两次根路径导出的 `scripts/dev.ps1` 仅此一行变化。
- **修复后**　用 V3 的 `new` 参数分别重新生成 `/` 默认端口和 `/tools/` 端口 15210、15211 两个项目。在各自根目录用两版 PowerShell 执行下列检查。四次退出码均为 0，前后端各有一次文件和工具齐备提示，Java 与 Maven 工具链通过，未安装的前端依赖提示 WARN，Maven 依赖提示 NOT CHECKED。

```powershell
foreach ($engine in 'powershell.exe','pwsh.exe') {
    & $engine -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command '.\scripts\check.ps1 -Services backend,frontend'
    if ($LASTEXITCODE -ne 0) { throw 'First check failed' }
}
```

在初始化器根目录按 V1 设置临时目录和模块路径后运行下列 4 项定向测试，全部通过。新测试用工具占位文件隔离本机依赖。两版 PowerShell 下分别验证统一入口与传统入口，逐个移除前后端环境文件、POM、包声明、锁、npm 配置及传统安装、启动、停止入口时，失败行只指出对应角色和实际缺项。输出未包含设置值哨兵。另复验平铺项目只读检查和原有状态判断。`git diff --check` 通过。

```powershell
python -B -m unittest -v test_runtime_scripts.ScriptTests.test_windows_java_react_first_check test_runtime_scripts.ScriptTests.test_flat_checks_are_read_only test_runtime_scripts.ScriptTests.test_windows_native_stopped test_runtime_scripts.ScriptTests.test_unified_service_entrypoint_auto_detection
```

未重跑无关全套回归。未安装依赖、构建、启动真实服务或接库。J1 与 R1 开发版重新生成、完整运行验收及 R01–R10 增量复审由平台安排。

## V2 · 未提交开发的隔离预验

由平台或应用仓负责人准备。Git 本地源按 HEAD 做 `git archive`，即使有暂存或未跟踪文件也不带入。预览只检查路径和版本。单改 `ref`、指定另一个索引或 `--no-commit` 均不会让工作树进入这份快照。

1. 在平台根用 `git -C app-project-templates --no-optional-locks status --short --untracked-files=all` 只核对文件名。固定 HEAD，按 01、02 清单确认公开基线、增改、删除及重命名。只取两模板与所需规范，拒绝链接、重解析点、越界、私有配置、未审文件和构建目录。
2. 在独立目录准备**不带 .git** 的 `app/`。从受审的公开 HEAD 用下列命令导出基础树，再仅按审定清单覆盖公开代码、锁、测试和契约等新增或修改项。删除和改名只在副本反映。标准配置使用审核过的公开占位版，绝不递归复制开发工作树。执行前后核对原仓状态，不执行 add、stash、commit 或切分支。

```powershell
# 平台根目录，首次使用新目录。后续 V3 共用这些变量
$run = Join-Path $PWD ('.codex-temp/foundation-' + [guid]::NewGuid().ToString('N'))
$cli = 'project-initializer/skills/biz-init/scripts/cli.py'
$app = 'app-project-templates'
$rev = git -C $app rev-parse --verify HEAD
if ($LASTEXITCODE -ne 0 -or (Test-Path -LiteralPath $run)) { throw 'Check baseline and output' }
New-Item -ItemType Directory -Path $run -ErrorAction Stop | Out-Null
$env:PYTHONPATH = "$PWD/project-initializer/skills/biz-init/scripts"
@'
from pathlib import Path
import sys
from project_init.source import snapshot
snapshot(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), [
    "react-frontend-template", "java-backend-template",
    "standards/auth-contract.md", "standards/java", "standards/database"])
'@ | python -B - $app $rev "$run/app"
if ($LASTEXITCODE -ne 0) { throw 'Snapshot failed' }
# 交付方完成逐项覆盖后
'{"source_mode":"local","app":{"local_path":"app"}}' | Set-Content -Encoding utf8 -LiteralPath "$run/sources.json"
```

3. 使用 V3 的命令，换成 `$src = "$run/sources.json"` 和另一个全新目标。应显示 `ref=directory`、`commit=null`，允许缺基线提示。记录基线版本、覆盖路径、删除项及示例文件内容核对结果。该副本仅用于提前检查装配和构建，不能证明 Git 版本、升级基线或真实组合通过。因复用了过滤器，须额外用独立的上游文件清单检查误裁剪。

## V3 · 平台已提交版本真实导出

平台根目录，沿用 V2 的 `$run`、`$cli`、`$app` 初始化行，独立执行时无需生成快照。01、02 已进入同一受审 HEAD，确认平台工作区来源指向内嵌仓。使用单独的 PowerShell 进程隔离个人来源，仅在生成检查阶段设置以下环境，结束后退出该进程。

```powershell
$env:USERPROFILE = "$run/empty-profile"
$env:PROJECT_INIT_SOURCES = $null
$src = 'sources.workspace.json'
$out = "$run/official"
$opts = @('--name','Foundation','--project-id','foundation','--base','java-react','--sources',$src,'--source-mode','local','--no-commit')
$sources = python -B $cli sources --sources $src | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $sources.repos.mcp) { throw 'Unexpected sources' }
$expected = if ($src -eq 'sources.workspace.json') { $app } else { "$run/app" }
if ($sources.repos.app.local_path -ne (Resolve-Path -LiteralPath $expected).Path) { throw 'Unexpected app path' }
python -B $cli new $out @opts --dry-run
if ($LASTEXITCODE -ne 0 -or (Test-Path -LiteralPath $out)) { throw 'Preview failed' }
python -B $cli new $out @opts
if ($LASTEXITCODE -ne 0) { throw 'Export failed' }
python -B $cli doctor $out --json
if ($LASTEXITCODE -ne 0) { throw 'Doctor failed' }
```

- [x] 核对预览、生成清单 `sources.repos.app.commit`、两组件 `source_commit` 及各自 `application.json` 的基线与受审 HEAD 一致。新项目仅初始化自身 Git，无提交。另用新目标及 `--public-path /tools/ --port frontend=15210 --port backend=15211` 重跑预览、生成与体检。
- [x] 将 `git -C $app ls-tree -r --name-only HEAD -- react-frontend-template java-backend-template standards` 与派生文件逐项映射。按[导出边界](design.md)解释排除和改写。核对公开的注册表、登录与管理代码、示例前后端、SQL、OpenAPI 和测试无意外差异。完整 JSON 比较包和锁，身份以外无依赖图差异。脚本先后端再前端，根与子路径的宿主端口及容器目标均正确。

## V4 · 平台运行验收

本单只验本机原生服务。开发 Compose 与 Java 生产镜像环境冲突，容器另行处理。仅在平台获准的派生项目根目录和正常工具链会话执行。按 01、02 交付说明准备 PostgreSQL、缓存、管理员与运行配置。先核对端口和已有进程。根安装脚本会在各组件目录调用 `service.ps1 install` 并保留安装回执。单独重试时在对应组件目录调用该原生入口。前端 verify 含类型检查，Java verify 走原生测试流程。任一步失败即停止后续步骤。

```powershell
$ErrorActionPreference = 'Stop'
$lockPath = Join-Path $PWD 'services/frontend/package-lock.json'
$before = [Convert]::ToBase64String([IO.File]::ReadAllBytes($lockPath))
.\scripts\check.ps1 -Services backend,frontend
.\scripts\install.ps1 -Services backend,frontend
.\scripts\check.ps1 -Services backend,frontend
foreach ($role in 'backend','frontend') {
    Push-Location "services/$role"
    try {
        .\service.ps1 verify
        .\service.ps1 build production
    } finally { Pop-Location }
}
if ($before -cne [Convert]::ToBase64String([IO.File]::ReadAllBytes($lockPath))) { throw 'Lock changed' }
.\scripts\dev.ps1 start local -Services backend,frontend
.\scripts\dev.ps1 status -Services backend,frontend
```

- [ ] 打包不代表 Java 测试通过，另附 01 的认证和业务测试证据。用平台提供的管理员本地登录，根路径和子路径均核对 Origin、自定义头、Cookie 及 Java 收到的 /api 请求。同源 HttpOnly Cookie 下 `/api/auth/me` 恢复正确成员，Bearer 客户端独立验证。无芯境、模型、聊天或独立 MCP 请求。开发与生产代理分别验证，未部署环境单列未测。
- [ ] 管理员经用户菜单创建成员、分配角色，返回原业务页。普通成员能使用示例业务，管理入口隐藏且直接调用受拒。仅有成员管理权限时不能修改角色定义。撤权后下一次访问受拒。按模板说明替换示例后验证登录、管理仍可用，并区分无内容和无权。
- [ ] 同一成员在隔离浏览器 A、B 登录。退出 A 后仅 B 有效，A 再登录后停用成员，两端均失效，重新启用不能恢复旧会话。用 01 的受控时钟测试确认第 71 小时恢复不续期，满 72 小时失效，再测配置的短时长。仅缩短配置不能证明默认时长。
- [ ] 验收后用 `.\scripts\dev.ps1 stop -Services backend,frontend` 停止本次启动的进程。平台记录子仓版本组合、系统、工具版本、部署方式、每步结果、跳过原因与脱敏证据。禁止记录密码、Cookie、Bearer、私有路径或环境值。

## R09 开发容器跟进

本节更新第一批的开发容器前提。范围为根编排与离线校验，保留原生运行方式和生产镜像最后的 `runtime` 阶段。

- 红测最初 3 项共 9 个子场景失败。现代后端开发编排缺构建目标，助手缺显式容器监听与独立探针，模拟旧来源去掉构建阶段后未提示。上游最终拆出独立开发目录后，再次导出两种后端都被旧的中间路径挡住。现已按两端最终 `deploy/development/container.sh` 与 `!deploy/development/container.sh` 核验。
- 新建和体检对无 `development` 的来源明确警告开发 Compose 不可用。开发编排仍显式指定目标，禁止默用生产阶段。配套来源若缺入口、白名单、正确目标或覆盖顺序则报错。两端 Dockerfile 的开发入口仅在 development 中 COPY。两端 `scripts/release.py` 原生包仅取 `deploy/source`，开发脚本未放入 `scripts/linux`。
- 离线使用本机两仓 main 工作树公开文件的独立目录副本。按公开路径与排除规则筛选，未复制私有文件。将该来源配置同时设为 `PROJECT_INIT_DEVELOPMENT_SOURCES`、`PROJECT_INIT_PAIRED_SOURCES`、`PROJECT_INIT_XINJING_SOURCES`。另以 `PROJECT_INIT_SOURCES` 指向本机已提交 Git 来源。测试临时根和 HOME 独立，禁止远程 Git。仓根设 `PYTHONPATH` 包含 `skills/biz-init/scripts`、`tests` 后执行。

```text
python -B -m unittest -v test_dev_compose test_assets
python -B -m unittest -v test_xinjing.LoginDeliveryTests.test_matrix test_xinjing.LoginDeliveryTests.test_dev_override test_light.LightPlanTests.test_runtime test_light.LightDeliveryTests.test_chat_and_doctor
python -B -m unittest -v test_bases test_cli.IntegrationTests.test_java_react_app_only test_cli.IntegrationTests.test_python_application_settings_and_doctor
```

最终三组分别通过 10、4、8 项，共 22 项，无跳过。第三组核对已提交来源，不能据此判定其具备新版开发阶段。登录矩阵覆盖普通、独立助手的两种后端及轻量，逐一切换芯境。另用最终公开输入对 Java、Python 分别执行 `new --layout flat` 加自定义端口及 `doctor`，均通过。检查生成 Dockerfile 的本地 COPY 来源、后端入口白名单与就绪探针、前端生产构建和只读覆盖、轻量保段和独立去段探活。用临时哨兵文件校验体检不输出私有参数。服务 `env_file` 为公开 `.env.local` 后接可选私有 `.env.local.local`，助手独立取私有 `.env.local`。插值变量由 Compose 进程或私有 `--env-file` 提供。

平台待验实机 Compose 解析与运行时供参、镜像构建和启动、DB 与缓存、HTTPS 信任链和服务绑定、浏览器登录及实际探活。独立助手必须能通过受信 HTTPS 到达同一应用的后端。本轮未调用 Docker、安装、连接服务、打包或发布。不要将含敏感值的展开配置写入验收日志。

### R09 复审跟进 · 开发阶段入口

- 将 `PROJECT_INIT_DEVELOPMENT_SOURCES` 指向内嵌应用仓、助手仓本地 Git 的 HEAD，使用上述隔离环境。仅改测试临时项目和新建暂存副本中的 Dockerfile，不读取上游未提交配置。
- 修复前运行 `python -B -m unittest -v test_dev_compose.DevelopmentComposeTests.test_development_entry_required_at_creation_and_doctor`。将两端入口 COPY 注释、移入 runtime 或改为错误目标，新建与体检共 12 个反例均误返回成功。
- 修复后执行 `python -B -m unittest -v test_dev_compose`，5 项通过，无跳过。上述反例均被拒绝，新建失败时目标不存在。两种标准后端及带助手和芯境的组合可正常导出。缺 development 的旧来源继续警告。
- 校验按当前模板的普通 COPY 指令和继承的 `WORKDIR /app` 处理，限 development 到下一条 FROM。Java 落点为 `/app/container.sh`，Python 为 `/app/scripts/container.sh`。夹具还核对了 RUN 文本、工作目录改变、目录目标和等价绝对路径。本轮仅离线校验，未构建镜像、启动服务或接库。

## 平台最终验证

V3 使用配对提交和 Ledger 项目标识，根路径和自定义端口子路径的来源、锁与导出边界均复核通过。V4 原生运行证据与第六批实测分别记录。R09 开发镜像冲突已修复，实际容器验证及替换示例的结果见[评审补证](review.md)。
