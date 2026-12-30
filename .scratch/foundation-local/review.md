# 评审记录

## 评审摘要

- 已完成第 2 轮，共 3 轮。对 03F 和 03F2 的同一工作树合并两方增量复审。
- 代码评审与约定范围内的组合验收均通过。R01–R05、R10 已通过复验。待修复、待复验和重新打开的阻塞项均为 0。
- 非阻塞建议共 4 项。R06–R08 已采纳。R09 已在第六批修正并通过镜像实测。
- A1–A5 均通过。A5 的提交版导出与运行见末尾补证。
- 平台负责最终组合验收，工作树预验与已提交版本分开记录。

## 问题记录

| 编号 | 等级 | 状态 | 依据与触发条件 | 影响 | 验证方法 |
| --- | --- | --- | --- | --- | --- |
| R01 | P1 | 复验通过 | A2。导出器改了 POM 的 finalName 与启动脚本，遗漏 `scripts/linux/toolchain.sh` 的 compile_jar 检查。 | 派生名与模板名不同时，Linux 打包或 Docker 构建在 Maven 产出正确文件后仍报找不到 JAR。 | 新建项目后比对 POM、toolchain、Linux 与 Windows 入口和 Dockerfile，保护升级时的本地合并。 |
| R02 | P1 | 复验通过 | A2、A3。导出器略过已缺失的环境配置，doctor 也未检查。Vite 在启动或构建时读取指定环境的 JSON。 | 无法启动或构建的交付项目仍可能通过。 | 分别删除 local、test、production 配置，验证 new 拒绝且不落盘、doctor 指明缺少的文件。 |
| R03 | P1 | 复验通过 | A2–A4。体检未核对标准 Vite、Nginx 通用代理与重写、子路径下 MCP 转发和 Java 开发网页源。 | 改错代理目标或来源的项目仍被放行，访问失败或代理到未选择的服务。 | 逐一改错标准模板的两套目标、去掉 Vite 重写、在 BASE 下加 MCP 路由、改错 local/test 网页端口。新建与体检均应指出错误，标准原件和空的可选插槽通过。 |
| R04 | P1 | 复验通过 | A2。自定义宿主端口时导出器同步改了 Dockerfile 内部探针，根 Compose 仍用固定容器端口。 | Java 在容器内监听 15011，改成 15211 的健康探针会失败。 | 对比默认及 15210/15211 下的前后端 Dockerfile、组件与根 Compose，保留内部端口，宿主映射按选择变化。 |
| R05 | P1 | 复验通过 | A2。根 dev 脚本只接受退出码 3 或单词 Stopped。两套原生入口还会成功返回 Windows service is stopped. 或 Service is stopped. | 已停止服务显示 Unknown，甚至把其他进程的 HTTP 应答当成应用状态。 | Windows 和 Bash 补实际停止输出与未启动场景，保留独立的 HTTP 探测和进程归属判断。 |
| R06 | P2 | 已采纳 | 前端 HTTP 端口选 80 时浏览器省略默认端口，生成的回环来源含 `:80`。 | 精确匹配可能阻止正常登录。 | 两个回环源分别测 80 与非默认端口，生成与体检使用同一规则。 |
| R07 | P2 | 已采纳 | `docs/cli.md` 对追加组件时同源提交变化的描述与 `source.resolve` 和 biz-add 不一致。 | 使用者误判可追加条件。 | 用两次本地夹具提交预览追加，核对原有与新组件的版本字段及说明。 |
| R08 | P2 | 已采纳 | Linux 根检查仍使用旧前端安装回执且漏查工具。 | 安装后可能仍告警。 | 核对现代 React 的 `node_modules/.linux-dependencies` 和 flock、curl。 |
| R09 | P2 | 复验通过 | 根开发 Compose 传入 local，Java 镜像入口仅接受 production。 | 开发容器预检失败，Windows 原生路径独立。 | 开发显式按 development 目标构建，生产默认入口保留。缺失、注释、移位及错误目标均有测试。 |
| R10 | P1 | 复验通过 | A2、A5。Windows `dev.ps1` 的 `Test-Component` 将单个 `service.ps1` 作为标量返回，后续 `+=` 把多个必需文件名拼接。 | 完整项目也误报 `service.ps1.env.localpom.xml` 等缺失，操作指引中的首次 `check.ps1` 在安装前即失败。 | Windows PowerShell 5.1 和 PowerShell 7 生成 Java + React 后从根目录运行 `check.ps1 -Services backend,frontend`。文件齐备时应成功，未安装依赖只告警。逐个移去真实必需文件时仅报告对应缺项。保留多入口文件原有行为。 |

## 评审历史

### 第 1 轮 · 首次评审

- 2026-12-26，目标为平台子模块 `project-initializer` 的 `main`。共同祖先为本轮 `origin/main`，该分支与 HEAD 双向差异为零。交付为 03I 未提交工作树，含 32 个跟踪文件的差异、未跟踪的 `frontend.py`、`tests/template_sources.py` 和本目录材料。
- 对照[规格](spec.md)、[设计](design.md)、[工单](issues/01-java-react-local.md)与[验收记录](verification.md)，追查 CLI 选择、来源、导出、锁、升级分区、代理、脚本与文档。独立 MCP 工程退出以平台装配契约与 ADR 0030 为依据。
- V1 原双源通过 61 项，单来源通过 54 项，补测最终定向双源 25 项和单来源 23 项。平台另在 Windows 用本地回环模拟端点单跑 `test_runtime_scripts.ScriptTests.test_status_distinguishes_http_from_process_ownership` 通过。各轮不相加。Java 目前仍使用 TOKEN_SECRET。
- 两方均确认 JAR 名称问题。主审比对了服务入口、镜像探针、Vite 读取及两份代理配置。默认选择和独立工程退出路径符合预期，仍需修正 R01–R05。

### 03F 自验与首批平台预验 · 补证据

- 2026-12-26，03F 已交回[修复自验](verification.md)。V1 双源首轮 71 项通过，仅 app 最新 63 项通过、9 项依赖 Agent 跳过，双源定向补验 9 项通过。当前登记交付及新发现，修复合并后再做增量代码复审。
- Windows 使用内嵌应用仓 master 公开 HEAD，限于 Java、React、认证契约、Java 和数据库规范，覆盖当前 J1 与 R1 第一段的 86 份跟踪差异和 27 份新增文件。按上游清单独立核对共 525 份，未发现缺项或多余文件。快照无 Git 元数据，未含私有覆盖和运行产物。
- 仅提供 app 目录，用当前初始化器分别预览、生成并体检默认根路径与 `/tools/`、前端 15210 和后端 15211。两次均为 0 错误、2 个预期的基线缺失提示，来源为 directory，提交为空。无 Agent 和独立 MCP。对应包声明和完整锁图的 525 项均仅有约定身份差异。核对了 Java 产物名、容器端口、网页来源、Cookie 路径、SQL、OpenAPI、源码及测试映射。Java 仅排除规定的派生指南，前端与公共规范无意外缺项。两个项目的真实根脚本均正确判定前后端已停止。
- V2 的运行预检在原始根路径和子路径项目均发现 R10。仅在隔离项目里复制一份诊断脚本，明确将文件列表绑定为数组后，两版 PowerShell 都正确识别文件和 Java 工具链。缺少本机运行设置及未装前端依赖为预期提示。此结果不代表交付脚本已修复。按验证步骤未继续该项目的安装、构建或启停。待从修复后的初始化器重新生成。未覆盖正式页面、已提交组合导出和 V4。

### 03F2 补证据 · 本地派生

- 同一份应用输入重新预览和生成两份项目。分别核对 542 份交付文件，对应前次的交付差异只有 Windows 检查脚本的一行。两版 PowerShell、两条路径共四次真实检查均通过。前后端在子路径项目经根脚本安装完成并复查。未启动服务或触碰数据库。
- 子路径项目通过 Java verify、production 打包与产物名检查。用本次导出的 Springdoc 首次比对 React 快照，发现应用改名使标题和会话 Cookie 名改变。经前端原生 `api:sync` 更新后，JSON 与 Java 一致，两份生成类型与同步前相同。前端 verify 通过 52 个 Node 测试与 136 个 Vitest 测试，production 构建及预算通过，全程锁文件字节未变。派生后应在使用外部来源比对之前同步，见[平台预验](https://github.com/VictorW-peng/ai-agent-platform/blob/7cc36614600cab2e11c3cccc2d7c35bcd0bd6cb1/docs/planning/application-foundation.md#首批工作树预验)。
- 这里的应用内容为 J1 初版和 R1 非视觉部分。用户其后要求精简本地登录。实际网页、精简登录后的新版派生、已提交组合及正式联验仍待完成。

### 第 2 轮 · 03F 与 03F2 增量复审

- 2026-12-26，目标仍为内嵌 main 的未提交工作树，HEAD 与 origin/main 双向零差异。以首审问题和实际修复为范围。
- Codex 复验 R01–R04、R06、R07 均通过。JAR 引用与升级保护一致。三套运行时配置逐一缺失均有失败测试。六种标准代理错误已在内存复验被拒。镜像内部端口与自定义宿主端口分离，80 端口来源和追加来源说明符合实际。上述范围无新增阻塞。
- Antigravity 复验 R04、R05、R08、R10 通过。核对容器探针、宿主映射、PowerShell 与 Bash 的服务停止信息、真实安装回执和 Windows 单文件检查。R09 已在生成说明和操作指南明确开发镜像的限制，未修复。两方均未发现新增阻塞。
- 目前结论只适用于上述代码与测试范围。最终派生和浏览器验证执行[验收步骤](verification.md)，不以临时目录的来源信息替代已提交版本。

### 12 月 27 日 · V2、V4 新版实测补证据

- 使用含 R1 实际页面、J1 精简登录和修订后审计的 540 份公开工作树文件。两套应用分别生成于根路径和 `/tools/`，仅提供 app 来源，两套体检均为零错误，各有两项未提交来源提示。完整 525 项锁图与预期一致。两套项目在 PowerShell 5.1 与 7 的检查均通过。安装前后锁字节未变。
- 子路径组合的 Java 和 React 原生验证、生产构建、前端预算检查通过。根路径另跑定向接口导出。两套均按派生名同步接口并通过实际浏览器、Vite 和 PostgreSQL 登录、台账、角色与成员、返回、重开、双登录、撤权、停用以及根脚本启停。另在根路径关闭跨重启保留，真实等待一分钟测试到期。详见[应用实测](../../../app-project-templates/.scratch/foundation-local/platform-verification.md)。
- 本次只补证据。V3 需要受审的应用提交。生产网关、Linux、容器和替换业务示例后复验仍未执行，A5 尚未计为通过。

### 第六批提交版补证 · R09 与 A5

两个后端均使用 `deploy/development/container.sh`。复核发现入口复制行被注释或移入其他阶段仍能通过。修正阶段与目标路径检查后，正常组合 22 种、新建落位前和体检共 12 个反例通过。生产环境不启用开发入口。

Windows 核验 Java 普通版根路径和 `/tools/` 端口 15210、15211 的预览、实际导出、清单与组件来源、体检、升级差异。两套前端各 270 个文件，后端各 304 个文件。前端无漏项，Java 按设计不带模板项目指南。两端均增加 application.json，核对命名、说明和部署输入，前端依赖图与锁内容一致。Docker 按锁安装、类型检查、网页生产构建和 Java 打包通过。生产 Nginx、开发后端及 PostgreSQL 登录、管理往返、权限不足和退出通过，替换业务首页后复验通过。见[平台组合记录](https://github.com/VictorW-peng/ai-agent-platform/blob/7cc36614600cab2e11c3cccc2d7c35bcd0bd6cb1/docs/planning/application-foundation.md#第六批提交版联验)。
