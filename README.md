# 业务项目生命周期 Skills 套件（`biz-*`）

本仓库提供一套**零 `pip install`、纯 Python 3.13.x 标准库 + Git** 的标准 Agent Skills，位于 [skills/](skills/) 下，拆分为 4 个职责独立的 Skill：

| Skill | 目录 | 职责 |
| --- | --- | --- |
| **`biz-init`** | [skills/biz-init/](skills/biz-init/) | 对话式新建业务项目（带选项介绍与序号表格，含共享确定性底座 `scripts/` 与 `assets/`） |
| **`biz-add`** | [skills/biz-add/](skills/biz-add/) | 向已有 `monorepo` 单仓追加 `agent` 或 `algorithm` |
| **`biz-upgrade`** | [skills/biz-upgrade/](skills/biz-upgrade/) | 通用上游模板升级（影响面评估与回归清单 → 暂不升/先沉淀/按模板对齐框架 → 独立分支验收） |
| **`biz-doctor`** | [skills/biz-doctor/](skills/biz-doctor/) | 只读离线项目体检与排查 |

> 导出与升级均采用**黑名单排除模式**，并自动兼容模板的统一脚本（`service.sh`/`service.ps1`）与传统脚本（`start.sh`/`windows/start.ps1`），新项目要求所选模板提交具备匹配的公开启动声明。

## 安装与更新

推荐直接**对话自动安装/更新**：克隆本仓库后，用 Coding Agent 打开本仓库根目录，发送“安装本仓库的 skills”或“拉取最新变更并更新本机 skills”，Agent 会按 [AGENTS.md](AGENTS.md) 自动执行 `git pull --ff-only`，并将 [skills/](skills/) 下的 4 个 `biz-*` 目录删旧拷新到 `~/.agents/skills/`（**无需 `pip install`**）。

也可在本仓库根目录手动执行以下命令完成安装或更新：

```powershell
# Windows PowerShell
git pull --ff-only
New-Item -ItemType Directory -Force -Path "$HOME\.agents\skills" | Out-Null
foreach ($name in 'biz-init','biz-add','biz-upgrade','biz-doctor') {
  if (Test-Path "$HOME\.agents\skills\$name") { Remove-Item -Recurse -Force "$HOME\.agents\skills\$name" }
  Copy-Item -Recurse "$PWD\skills\$name" "$HOME\.agents\skills\$name"
}
```

```sh
# Linux / macOS / WSL
git pull --ff-only
mkdir -p "$HOME/.agents/skills"
for name in biz-init biz-add biz-upgrade biz-doctor; do
  rm -rf "$HOME/.agents/skills/$name"
  cp -R "skills/$name" "$HOME/.agents/skills/$name"
done
```

> `biz-add`、`biz-upgrade`、`biz-doctor` 复用同级 `../biz-init/scripts/cli.py`，因此 4 个目录需成套安装在 `~/.agents/skills/` 下。电脑需要 Python 3.13.x 和 Git。

## 日常使用

1. **新建项目（`/biz-init`）**：新建空工作目录并用 Coding Agent 打开，调用 `biz-init`，按带序号的三层模块化配置表确认前端基座（默认 `react-frontend`）、业务后端（默认 `java-backend`）、AI 与专项能力（默认无附加能力）及顺延端口（`15010–15016`）即可完成初始化（默认 `monorepo` 布局下各组件统一置于 `services/` 目录，兼容存量顶层目录项目）。
2. **追加能力（`/biz-add`）**：打开已有单仓业务项目，调用 `biz-add` 追加 `agent` 或 `algorithm`。
3. **模板升级（`/biz-upgrade`）**：打开已有业务项目，调用 `biz-upgrade` 先输出含影响面、框架沉淀检查与回归清单的决策单到 `docs/upgrades/<role>-<标识>/upgrade-plan.md`（SDD 项目可指定 `.scratch/...`），再从「暂不升级 / 先沉淀再升级 / 按新版模板对齐升级」中选择出口。
4. **离线体检（`/biz-doctor`）**：打开业务项目，调用 `biz-doctor` 执行离线静态检查。

普通 `java-react` 与 `python-react` 只需 `app` 来源。所选后端负责登录、成员与授权，默认不装聊天模块。Python 应用须选用提供认证和 `--scope application` 的模板版本，见[本机配置和快照同步](docs/cli.md#python-react)。明确要创建智能体时选择 `agent`。业务页默认提供助手侧栏，需要独立页、内嵌、悬浮或仅 API 时使用 [`--agent-entry`](docs/cli.md#助手入口与运行绑定)。Agent 内置工具服务与外部工具消费由 Agent 管理。明确需要[轻量应用](docs/cli.md#轻量应用)时选择 React、无业务后端和 Agent，登录与助手由同一服务负责。单选 React 仍只生成前端。

直接命令行调用方式见 [docs/cli.md](docs/cli.md)。

网页登录默认使用本地账号。Java、Python 应用及轻量应用可在新建时明确选择 [`--login-mode xinjing`](docs/cli.md#按应用选用芯境)，首访默认待授权。上线前需为唯一会话服务配置验签并核实首管通道。

## 自定义模板来源（可选）

内置默认配置位于 [skills/biz-init/assets/sources.json](skills/biz-init/assets/sources.json)（默认 `source_mode: "git"`，拉取各模板 `main` 分支）。如需切换本地模板目录或私有镜像，建议配置在**仓库外部**，避免 `git pull` 冲突。

按优先级从高到低合并：

1. 命令行 `--sources <path>`
2. 环境变量 `PROJECT_INIT_SOURCES`
3. 用户级配置 `~/.project-initializer/sources.json`
4. 内置默认 `skills/biz-init/assets/sources.json`

## 运行生成后的新项目

新项目可以脱离本 Skill 套件独立运行。在**生成的业务项目根目录**执行：

| 操作 | Windows PowerShell | Linux / WSL |
| --- | --- | --- |
| 首次补配置、按锁安装并检查 | `.\scripts\setup.ps1 local` | `bash scripts/setup.sh local` |
| 只读检查 | `.\scripts\check.ps1` | `bash scripts/check.sh` |
| 安装项目依赖 | `.\scripts\install.ps1` | `bash scripts/install.sh` |
| 本地启动 | `.\scripts\dev.ps1 start local` | `bash scripts/dev.sh start local` |
| 查看状态 | `.\scripts\dev.ps1 status` | `bash scripts/dev.sh status` |
| 停止 | `.\scripts\dev.ps1 stop` | `bash scripts/dev.sh stop` |

首次先执行 setup，日常直接 dev start。install 可单独执行。四个 Skill 不替用户运行这些命令。只有启动阶段才会调用数据库服务的 prepare，先确认实际目标，按需开通首管。旧项目沿用原入口，无归属或迁移历史的库需先单独评估。详见[启动契约](docs/startup.md)与派生项目 `deploy/README.md`。

例如，只开发 Web 前后端时，可在命令末尾加 `-Services backend,frontend` 或 `--services backend,frontend`。详见生成的 `README.md` 与 `docs/STATUS.md`。

## 验证

在仓库根目录运行标准库测试：

```powershell
$env:PYTHONPATH = "$PWD/skills/biz-init/scripts"
python -B -m unittest discover -s tests -v
```

```sh
PYTHONPATH=skills/biz-init/scripts python3 -B -m unittest discover -s tests -v
```

指定含应用和助手两套受审公开来源的配置文件 `PROJECT_INIT_PAIRED_SOURCES` 可验证轻量组合。验证可选登录时，用 `PROJECT_INIT_XINJING_SOURCES` 指定同时包含芯境接线的受审来源，运行 `python -B -m unittest discover -s tests -p test_xinjing.py`。用 `PROJECT_INIT_DEVELOPMENT_SOURCES` 指向同时提供两端 `development` 阶段、芯境和助手的公开来源，运行 `python -B -m unittest discover -s tests -p test_dev_compose.py` 检查构建上下文与编排，不调用 Docker。目录夹具不能含私有配置。

集成测试按用例读取配置的本地 Git 源，只导出已提交内容。设置 `PROJECT_INIT_SOURCES` 可指定来源配置。只有 `app` 时仍执行 React + Java 导出与锁图比对，缺少 `agent` 时仅跳过依赖该来源的测试。升级对比/同步测试完全离线，使用本机临时 Git 仓库。Windows 下可将 `TEST_BASH` 指向本机 Git Bash 的 `bash.exe`，同时验证生成的 Bash 停止状态和 React 依赖检查。首版验证范围见[验收记录](.scratch/mvp/spec.md)。
