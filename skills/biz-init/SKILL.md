---
name: biz-init
description: 对话式初始化新的业务系统项目（按可插拔 React 前端基座、Java/Python 业务后端与独立服务、AI 智能体 Agent、算法服务模块化装配）。当用户在新建的工作目录中想要初始化、创建或搭起一个新业务项目时使用本 Skill。
---

# 初始化新业务项目（biz-init）

通过简洁的对话确认业务需求，调用自带的确定性脚本完成项目装配。使用 Python 3.13.x 和 Git，无需 `pip install`，直接执行：

```sh
python -B "<skill_dir>/scripts/cli.py" new ...
```

（`<skill_dir>` 为本 `SKILL.md` 所在目录；Windows 仅装有 `py` 启动器时请按共用入口提示选择匹配的解释器。）

## 执行流程

### 1. 检查工作目录与当前默认模板来源（不废话、不抛多任务菜单）

1. 检查当前目录：
   - **当前目录为空**：默认直接在 `.` 原地初始化，并用目录名作为英文标识候选。
   - **当前目录非空**（例如打开的是总目录 `D:\Projects` 或含隐藏文件）：告知用户目录非空，默认在其下新建 `<英文标识>` 子目录，或询问用户是否先自行清理；**绝不静默覆盖或删除已有文件**。
2. 先静默查询当前生效的默认模板来源（用于下一步展示给用户核对，不拉取任何仓库）：
   ```sh
   python -B "<skill_dir>/scripts/cli.py" sources
   ```

### 2. 按最新架构划分介绍选项并用带序号表格收集需求

**让用户选择前，先按三层模块化架构给出简明中文介绍**，不要只列英文代号：

- **前端基座（`frontend`，默认需要）**：
  - `react-frontend`：可插拔 React 前端基座（内置认证消费、模块契约注册表、`/api/agent/` 代理钩子与容器 Nginx，适合绝大多数业务系统）
  - `none`：不需要前端（仅开发纯后端接口、算法或专项服务）
- **业务后端（`backend`，按需单选）**：
  - `java-backend`：Java 应用后端（Spring Boot 认证基座 + 业务承载模块，配合前端基座组成完整 Web 系统，**默认推荐**）
  - `python-backend`：Python 应用后端（FastAPI 认证基座 + SQLAlchemy，配合前端基座组成完整 Web 系统）
  - `java-service`：独立 Java 服务（无认证、纯接口，适合独立业务服务）
  - `python-service`：独立 Python 服务（无认证、HTTP/CLI，适合数据处理或后台服务）
  - `none`：不选择业务后端。单选 React 保持纯前端。明确需要轻量应用时同时选择 React 和 Agent，由 Agent 负责登录与业务接口，按原型选择对话或业务首屏。
- **AI 与专项能力（`capabilities`，可多选，普通业务应用默认不选）**：
  - `agent`：AI 智能体服务（明确要创建智能体项目时默认选中，普通业务应用按需选择）。入口遵循原型。已有业务页默认侧栏 `drawer`，纯对话用 `page`，内嵌用 `panel`，悬浮用 `widget`。可重复传 `--agent-entry`，单独选 `api` 时只启服务与所需代理，不装聊天依赖。
  - `algorithm`：独立 Python 算法服务（把预测、分类、识别等算法封装为独立接口）

**只把需要用户决策的核心项放进带序号表格**（每项必须带明确序号，方便用户按序号回复）：

| 序号 | 配置项 | 推荐默认 | 说明 |
| --- | --- | --- | --- |
| 1 | 项目显示名 | `<推导值>` | 中文或英文显示名，例如「质量管理系统」 |
| 2 | 英文标识 | `<目录名推导>` | 小写字母开头 `kebab-case`（如 `quality-hub`，需满足发布标签校验） |
| 3 | 前端基座 | `react-frontend`（需要） | `react-frontend` 或 `none`（纯后端/纯专项服务时选 `none`） |
| 4 | 业务后端 | `java-backend` | 带认证：`java-backend` / `python-backend`；独立服务：`java-service` / `python-service`；无本地后端：`none` |
| 5 | AI 与专项能力（可多选） | 无 | 需要时选 `agent`、`algorithm` 或两者。明确的智能体项目默认选 `agent`。 |
| 6 | 端口与访问路径（可选） | `15010` 起顺排、`/` | 默认：前端 `15010`、Java/Py 后端 `15011`/`15012`、独立服务 `15013`/`15014`、算法 `15015`、Agent `15016`；Web 子路径如 `/tools/` |
| 7 | 模板来源（拉取方式与地址） | `<当前默认 source_mode>` | 可选 `git`（拉取远端仓库）或 `local`（读取本机目录）；可在此直接修改仓库地址、分支或本地路径 |

对有独立会话服务的网页应用，登录方式默认 `local`，明确需要芯境时选 `--login-mode xinjing`。只确认接入意图，不收集票据、公钥或成员名单。交付时说明唯一会话服务、部署输入和首管通道待核验。

表格下方附上当前默认来源摘要（各仓库 URL 与 `ref`，或 `local` 模式的本地路径）以及一行默认行为附注：
> 默认在 `<目标目录>` 使用 `monorepo` 布局创建（各组件统一放在 `services/` 目录下），并在体检通过后自动 `git init` 与初始提交；若只需单一无前端服务平铺（`flat`）或暂不提交（`--no-commit`），回复时一并说明。

引导用户直接按序号回复要修改的项（例如：`1 质检平台，4 python-backend，5 agent,algorithm，6 端口从 16010 顺排`），或回复「用默认」（即 `react-frontend + java-backend`）。若用户在首句已给出完整需求，直接跳过询问进入预览（但**拉取前仍必须让用户确认模板来源与地址**）。

### 3. 只读预览与来源核对 → 确认 → 正式创建

1. 若用户修改了模板来源（切换 `git`/`local`、修改仓库 Git 地址、分支或本地目录），**不要让用户手动去改配置文件**：
   - 若用户仅想本次生效：在系统临时目录写入临时 `sources.json`，通过 `--sources <tmp>` 传入（创建完成后清理临时文件，绝不留在业务仓）；
   - 若用户希望以后默认复用：征得同意后代为更新 `~/.project-initializer/sources.json`。
2. 先运行 `--dry-run`（不拉取远端、不写盘）：
   ```sh
   python -B "<skill_dir>/scripts/cli.py" new "<target_dir>" \
     --name "<显示名>" --project-id "<id>" \
     --frontend react-frontend|none --backend java-backend|python-backend|java-service|python-service|none \
     [--capabilities agent algorithm] [--agent-entry drawer] [--login-mode local|xinjing] [--layout monorepo|flat] \
     [--public-path /tools/] [--port frontend=16010 --port backend=16011 ...] \
     [--database-type postgresql|oracle|sqlite] [--separate-agent-db] [--no-commit] [--source-mode git|local] [--sources <path>] --dry-run
   ```
3. 将预览结果整理为清晰的中文确认清单展示给用户，**必须明确列出拉取前的项目来源详情**：
   - 项目名/标识、目标目录、各组件目录与端口、登录负责方、实际网页入口、是否自动初始提交；
   - **模板来源核对**（只列本次所选组件实际用到的上游仓库）：
     - 若为 `git` 模式：逐个列出仓库键（`app`/`agent`）、**完整 Git 地址（`url`）**与**分支（`ref`）**，明确请用户核对 Git 地址无误；
     - 若为 `local` 模式：逐个列出仓库键及**本地目录路径（`local_path`）**（并标明本机目录是否存在）。
   - 核对最终项目标识（显式指定优先，其次有效目标目录名，再按名称推导）、登录负责方、入口、外部资源和工具要求。来源未取回时标明未验证，不能承诺已就绪。
   - 有库组件默认 PostgreSQL，同库只填一次。分库显式选择。Oracle 仅限支持的后端，SQLite 仅限独立单进程助手本机使用。不要收集数据库凭据。
4. **获得用户明确确认（含来源与地址无误）后**，去掉 `--dry-run` 执行正式创建。

### 4. 交付后引导

创建完成后：
1. 提炼新项目 `docs/STATUS.md` 中的关键待办（数据库准备、私有配置、前端依赖锁、生产镜像与认证接入等）。
2. 给出新项目根目录的本地运行顺序：
   - Windows PowerShell：`.\scripts\dev.ps1 start`
   - Linux / WSL：`bash scripts/dev.sh start`
   - 只开发指定服务可追加 `-services backend,frontend` 或 `--services backend,frontend`。
   - 向导仅由开发者在派生项目运行，负责补缺、按锁安装及检查。首次启动按服务提示确认目标和首管，登录与对话分别验收。切勿通过对话收集秘密或打开私有文件。
3. 提示可选步骤：如需 SDD 工程技能，可在业务仓根目录运行 `$setup-matt-pocock-skills`。

## 配置优先级与红线

- 模板源合并顺序：`--sources` > `PROJECT_INIT_SOURCES` > `~/.project-initializer/sources.json` > `<skill_dir>/assets/sources.json`（默认 `git` 模式）。
- **严禁**修改上游模板仓；**严禁**在初始化阶段安装应用依赖、刷新锁、启动服务或访问数据库；**严禁**将本机绝对路径或私有凭据写入业务项目清单。

## 本机配置检查

在新版项目根运行 `python -B "<skill_dir>/scripts/cli.py" env . --json`，仅用脱敏结果汇报组件、键名、状态及修复办法。禁止查看私有文件和秘密。旧项目仅体检与比较。新增业务配置同步维护 `startup.json`、`.env.example` 和测试。拉取后的配置及依赖同步见 `biz-update`。
