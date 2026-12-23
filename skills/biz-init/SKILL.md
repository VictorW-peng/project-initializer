---
name: biz-init
description: 对话式初始化新的业务系统项目（支持 Java/Python 全栈、独立服务、Agent 智能体、算法服务、MCP 工具服务及多服务单仓组合）。当用户在新建的工作目录中想要初始化、创建或搭起一个新业务项目时使用本 Skill。
---

# 初始化新业务项目（biz-init）

通过简洁的对话确认业务需求，调用自带的确定性脚本完成项目装配。无需 `pip install`，直接执行：

```sh
python -B "<skill_dir>/scripts/cli.py" new ...
```

（`<skill_dir>` 为本 `SKILL.md` 所在目录；Windows 仅装有 `py` 启动器时可将 `python` 替换为 `py -3`。）

## 执行流程

### 1. 检查工作目录与当前默认模板来源（不废话、不抛多任务菜单）

1. 检查当前目录：
   - **当前目录为空**：默认直接在 `.` 原地初始化，并用目录名作为英文标识候选。
   - **当前目录非空**（例如打开的是总目录 `D:\Projects` 或含隐藏文件）：告知用户目录非空，默认在其下新建 `<英文标识>` 子目录，或询问用户是否先自行清理；**绝不静默覆盖或删除已有文件**。
2. 先静默查询当前生效的默认模板来源（用于下一步展示给用户核对，不拉取任何仓库）：
   ```sh
   python -B "<skill_dir>/scripts/cli.py" sources
   ```

### 2. 介绍选项并用带序号表格收集需求

**让用户选择前，先给出简明中文介绍**，不要只列英文代号：

- **项目类型（单选）**：
  - `java-react`：Java 全栈应用（React 前端 + Java 后端，适合管理系统、业务平台）
  - `python-react`：Python 全栈应用（React 前端 + Python 后端，适合数据分析平台、AI 应用）
  - `java-service`：Java 独立后端服务（纯接口、无页面，适合独立 Java 业务服务）
  - `python-service`：Python 独立后端服务（纯接口、无页面，适合数据处理等 Python 服务）
  - `none`：仅创建专项服务（不含业务前后端，只开发智能体、算法或 MCP）
- **扩展能力（可多选）**：
  - `agent`：AI 智能体服务（智能问答、知识库助手或业务智能体；搭配 React 时自动接入 `/chat/*` 聊天页）
  - `algorithm`：独立算法服务（把预测、分类、图像识别等 Python 算法封装为独立接口）
  - `mcp`：AI 工具服务（把业务查询或操作封装为智能体可调用的 MCP 工具）

**只把需要用户决策的核心项放进带序号表格**（每项必须带明确序号，方便用户按序号回复，不要把低频内部开关堆进主表）：

| 序号 | 配置项 | 推荐默认 | 说明 |
| --- | --- | --- | --- |
| 1 | 项目显示名 | `<推导值>` | 中文或英文显示名，例如「质量管理系统」 |
| 2 | 英文标识 | `<目录名推导>` | 小写字母、数字与短横线（`kebab-case`） |
| 3 | 项目类型（单选） | `java-react` | 从上方 5 种类型中选一项 |
| 4 | 扩展能力（可多选） | 无 | 从 `agent` / `algorithm` / `mcp` 多选；选 `none` 时至少选一项 |
| 5 | 端口与访问路径（可选） | 默认端口、`/` | 需自定义时直接说起始端口或 `角色=端口`；Web 子路径如 `/tools/` |
| 6 | 模板来源（拉取方式与地址） | `<当前默认 source_mode>` | 可选 `git`（拉取远端仓库）或 `local`（读取本机目录）；可在此直接修改仓库地址、分支或本地路径 |

表格下方附上当前默认来源摘要（例如默认 `git` 模式对应的各仓库 URL 与 `ref`，或 `local` 模式的本地路径）以及一行默认行为附注：
> 默认在 `<目标目录>` 使用 `monorepo` 布局创建（各组件统一放在 `services/` 目录下），并在体检通过后自动 `git init` 与初始提交；若只需单一无前端服务平铺（`flat`）或暂不提交（`--no-commit`），回复时一并说明。

引导用户直接按序号回复要修改的项（例如：`1 质检平台，3 java-react，4 agent,algorithm，5 端口从 14010 顺排，6 改用 git 地址 https://...`），或回复「用默认」。若用户在首句已给出完整需求，直接跳过询问进入预览（但**拉取前仍必须让用户确认模板来源与地址**）。

### 3. 只读预览与来源核对 → 确认 → 正式创建

1. 若用户修改了模板来源（切换 `git`/`local`、修改仓库 Git 地址、分支或本地目录），**不要让用户手动去改配置文件**：
   - 若用户仅想本次生效：在系统临时目录写入临时 `sources.json`，通过 `--sources <tmp>` 传入（创建完成后清理临时文件，绝不留在业务仓）；
   - 若用户希望以后默认复用：征得同意后代为更新 `~/.project-initializer/sources.json`。
2. 先运行 `--dry-run`（不拉取远端、不写盘）：
   ```sh
   python -B "<skill_dir>/scripts/cli.py" new "<target_dir>" \
     --name "<显示名>" --project-id "<id>" --base "<base>" \
     [--capabilities agent algorithm mcp] [--layout monorepo|flat] \
     [--public-path /tools/] [--port frontend=14010 --port backend=14011 ...] \
     [--no-commit] [--source-mode git|local] [--sources <path>] --dry-run
   ```
3. 将预览结果整理为清晰的中文确认清单展示给用户，**必须明确列出拉取前的项目来源详情**：
   - 项目名/标识、目标目录、各组件目录与端口、是否自动初始提交；
   - **模板来源核对**（只列本次所选组件实际用到的上游仓库）：
     - 若为 `git` 模式：逐个列出仓库键（`app`/`agent`/`mcp`）、**完整 Git 地址（`url`）**与**分支（`ref`）**，明确请用户核对 Git 地址无误；
     - 若为 `local` 模式：逐个列出仓库键及**本地目录路径（`local_path`）**（并标明本机目录是否存在）。
4. **获得用户明确确认（含来源与地址无误）后**，去掉 `--dry-run` 执行正式创建。

### 4. 交付后引导

创建完成后：
1. 提炼新项目 `docs/STATUS.md` 中的关键待办（私有配置、依赖锁、外部镜像、认证接入等）。
2. 给出新项目根目录的本地运行顺序：
   - Windows PowerShell：`.\scripts\check.ps1` → `.\scripts\install.ps1` → `.\scripts\dev.ps1 start local`
   - Linux / WSL：`bash scripts/check.sh` → `bash scripts/install.sh` → `bash scripts/dev.sh start local`
   - 只开发前后端可追加 `-Services backend,frontend` 或 `--services backend,frontend`。
3. 提示可选步骤：如需 SDD 工程技能，可在业务仓根目录运行 `$setup-matt-pocock-skills`。

## 配置优先级与红线

- 模板源合并顺序：`--sources` > `PROJECT_INIT_SOURCES` > `~/.project-initializer/sources.json` > `<skill_dir>/assets/sources.json`（默认 `git` 模式拉取各模板 `main` 分支）。
- **严禁**修改上游模板仓；**严禁**在初始化阶段安装应用依赖、刷新锁、启动服务或访问数据库；**严禁**将本机绝对路径或私有凭据写入业务项目清单。
