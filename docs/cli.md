# 命令行说明

所有命令均通过 `biz-init` Skill 目录的 [skills/biz-init/scripts/cli.py](../skills/biz-init/scripts/cli.py) 直接运行，无需 `pip install`：

```powershell
python -B "<skills_dir>\biz-init\scripts\cli.py" new ../orders --name 订单助手 --frontend react-frontend --backend java-backend --capabilities agent --public-path /tools/ --dry-run
python -B "<skills_dir>\biz-init\scripts\cli.py" new ../orders --name 订单助手 --frontend react-frontend --backend java-backend --capabilities agent --public-path /tools/
python -B "<skills_dir>\biz-init\scripts\cli.py" doctor ../orders --json
python -B "<skills_dir>\biz-init\scripts\cli.py" add algorithm --target ../orders --port algorithm=15025
python -B "<skills_dir>\biz-init\scripts\cli.py" template-diff frontend --target ../orders --ref master
python -B "<skills_dir>\biz-init\scripts\cli.py" template-sync agent --target ../orders --from-commit <old_sha> --to <target_sha> --dry-run
python -B "<skills_dir>\biz-init\scripts\cli.py" template-finalize agent --target ../orders --commit <target_sha>
```

## 模板来源与覆盖优先级

配置按字段逐层合并，优先级从高到低为：

1. 命令行 `--sources <path>`
2. 环境变量 `PROJECT_INIT_SOURCES`
3. 用户级配置 `~/.project-initializer/sources.json`
4. 内置默认 [skills/biz-init/assets/sources.json](../skills/biz-init/assets/sources.json)（默认 `source_mode: "git"`）

相对 `local_path` 以定义它的配置文件所在目录为准（支持 `~` 展开）。`new`、`add`、`template-diff`、`template-sync` 未显式传 `--source-mode` 时统一沿用当前机器合并后的 `source_mode`，与 `cli.py sources` 展示一致。

```json
{
  "source_mode": "local",
  "app": { "local_path": "../my-app-templates" }
}
```

- `local` 模式从本地 Git 仓库导出已提交的 `HEAD`（或指定 commit），忽略未提交文件并提示。
- `git` 模式按配置的 `url`、`ref` 浅克隆/拉取到临时目录（部分 Git 服务不支持按 commit 浅拉取时自动回退全量 fetch）。请通过 Git 自身配置凭据，不在 URL 写账号或令牌。
- 业务仓清单及升级输出 JSON 均禁止写入本机绝对路径、`file://` URL 或凭据。

## 子命令

### `new` — 新建业务项目

| 选项 | 用法 |
| --- | --- |
| `--frontend` | `react-frontend` 或 `none`。可插拔前端基座，搭配 `agent` 时自动按模块契约接入 `/chat`。 |
| `--backend` | `java-backend`、`python-backend`、`java-service`、`python-service` 或 `none`。 |
| `--base` | 兼容快捷底座（`java-react`、`python-react`、`java-backend`、`python-backend`、`react-frontend`、`java-service`、`python-service`、`none`，与 `--frontend`/`--backend` 互斥）。 |
| `--capabilities` | `agent algorithm mcp`，可空格或逗号分隔（传 `none` 表示无）。对话引导默认包含 `agent`。 |
| `--layout` | 默认 `monorepo`（组件统一置于 `services/<role>/` 下，仍兼容存量顶层 `<role>/` 项目）。单一无前端服务（`java-backend`/`python-backend`/`java-service`/`python-service`/`agent`/`mcp`）可用 `flat`，平铺项目不支持追加。 |
| `--name`、`--project-id`、`--version` | 显示名可为中文，新建项目的标识须以小写字母开头（`^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$`，对齐 `scripts/release.py`）。默认版本 `0.1.0`。 |
| `--public-path` | 仅适用于含前端基座的组合，例如 `/tools/`。默认 `/`，聊天页面位于该路径下的 `chat/`。 |
| `--port` | 可重复指定 `角色=端口`。默认连续端口：前端 `15010`、Java 后端 `15011`、Python 后端 `15012`、Java 服务 `15013`、Python 服务 `15014`、算法 `15015`、Agent `15016`、MCP `15017`。 |
| `--no-commit` | 仍初始化 Git，跳过初始提交。缺少 Git 提交身份时也会保留文件并提示。 |
| `--dry-run` | 预览装配计划 JSON，不拉取远端仓库、不写目标目录。 |
| `--interactive` | 命令行简易交互补录缺失参数。日常推荐在 Coding Agent 中通过 `SKILL.md` 对话触发。 |
| `--config <json>` | 读取项目配置 JSON，显式 CLI 参数优先。 |

### `add` — 追加扩展能力

在已初始化的 `monorepo` 单仓中追加尚未安装的 `agent`、`algorithm` 或 `mcp`。支持 `--target`（默认当前目录）、`--port`、`--source-mode`、`--sources`、`--dry-run`。同源提交不一致或受管脚本/部署配置被业务修改时拒绝写入。保留团队已修改的根 Markdown 文档并给出提示。

### `doctor` — 离线静态检查

检查 `project-manifest.json`、工程入口、端口和环境配置、规范链接、私有文件排除与前端接线。支持 `--json` 输出结构化结果（`ok`、`errors`、`warnings`）；有 `ERROR` 时退出码为 `1`。

### `sources` — 查看生效的模板来源

只读输出当前合并后的模板来源 JSON（`source_mode`、`user_config_path`、`user_config_exists` 及 `app`/`agent`/`mcp` 各自的 `url`、`ref`、`local_path`、`local_exists`），支持 `--sources <path>` 预览覆盖效果，方便在拉取前与用户核对 Git 地址或本地路径。

### `template-diff` — 模板变更与影响面扫描

对已安装组件（如 `agent`、`mcp`、`backend`、`algorithm`）按“旧基线 commit / 目标 ref / 业务现状”执行黑名单全量扫描与 SHA-256 三方比对，输出精简 JSON：

- 分类统计与清单：`unchanged`、`safe_sync`、`conflicts`、`framework_overrides`（含上游未改但业务改过的框架文件与重叠改动，带 `adopt_action`）、`merge_files`、`protected_business`；
- `impact_signals`：自动汇总客观影响维度（`framework_changed_files`、`framework_areas`、`framework_overrides_count`、`dependencies_changed`、`config_changed`、`migrations_added`、`entry_or_deploy_changed`、`frontend_changed`、`business_reference_changed`），供升级评估做风险评级和定向回归；
- `warnings`：业务侧框架改动沉淀提醒、外层入口脚本增删、新增迁移文件及前端模块变更提示。

| 选项 | 用法 |
| --- | --- |
| `role` | 必填，业务仓已安装的组件角色（`frontend`、`backend`、`algorithm`、`agent`、`mcp`；旧版耦合 `java-react`/`python-react` 清单暂不支持）。 |
| `--target` | 业务仓路径，默认当前目录。 |
| `--ref` | 目标分支、tag 或 commit（默认取来源配置中的 `ref`）。 |
| `--from-commit` | 旧基线 commit（仅在清单缺少 `source_commit` 时兜底使用）。 |
| `--source-mode` / `--sources` | 覆盖取源模式与配置。 |

分区规则默认取 `skills/biz-init/assets/manifests/<template>.json` 中的可选 `upgrade` 段，并在目标模板 `template.json` 声明了可选 `upgrade` 字段时自动叠加。

### `template-sync` — 同步框架文件 / 按模板权威对齐

使用与 `template-diff` 相同的三方校验逻辑，在写入前实时重算硬盘哈希，失败时完整回滚。默认保守模式**仅同步 `safe_sync` 中无冲突的框架文件**；加上 `--adopt-template` 后则**以新版模板为准对齐全部框架层**（将 `framework_overrides` 中的改动按 `adopt_action` 覆盖/恢复/清理，并在输出 `adopted_overrides` 中逐项列出）。

| 选项 | 用法 |
| --- | --- |
| `role` | 必填，组件角色。 |
| `--target` | 业务仓路径，默认当前目录。 |
| `--to` | 必填，目标分支、tag 或 commit。 |
| `--from-commit` | 旧基线 commit（清单缺失时兜底）。 |
| `--dry-run` | 仅输出 `planned`、`adopted_overrides` 与 `remaining`，不修改任何文件。 |
| `--adopt-template` | 模板权威模式：以新版模板为准对齐全部框架层，覆盖/清理业务侧框架改动（含上游未改但业务改过的框架文件）。仅在阶段 1 评估并经用户确认后使用。 |
| `--source-mode` / `--sources` | 覆盖取源模式与配置。 |

无论是否开启 `--adopt-template`，`template-sync` **严禁修改**业务保护区（`protected_business`）、合并区（`merge_files`）、业务无关自建文件、私有 `.env.*` 和 `project-manifest.json`。所有适用验证通过后，再调用 `template-finalize` 原子更新来源元数据。

### `template-finalize` — 升级验收后更新来源元数据

在阶段 2 全部验证通过且完成整版对齐后，原子更新 `project-manifest.json`、组件 `application.json`（含 Agent 的 `source` 或 MCP 的 `template` / `definition_version`），并自动运行 `doctor` 复核；若体检不通过则自动回滚。

| 选项 | 用法 |
| --- | --- |
| `role` | 必填，组件角色（如 `agent`、`mcp`）。 |
| `--target` | 业务仓路径，默认当前目录。 |
| `--commit` | 必填，已对齐的目标模板完整 40 或 64 位 commit SHA。 |
| `--ref` | 可选，同步更新来源分支/tag 名称。 |
| `--dry-run` | 仅预览将更新的文件与来源记录，不写盘。 |

## 业务仓本地运行与版本兼容

v0.2.0 生成的项目在 `project-manifest.json` 记录 `initializer.created_version` 和 `initializer.current_version`。缺少 `initializer` 的首版项目保留原有脚本和操作方式。`doctor`、`add`、`template-diff`、`template-sync` 均不会自动提升 `initializer.current_version`。

Agent 采用直接复制，未生成上游发布基线。升级完成后仍需按业务仓 `docs/STATUS.md` 和改造方案核对模型、正式认证、依赖锁、数据库迁移与业务协议。
