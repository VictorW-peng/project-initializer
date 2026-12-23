---
name: biz-upgrade
description: 评估并同步上游平台模板升级到现有业务项目（支持 agent、mcp、backend、algorithm 等组件，通过通用三方哈希比对 template-diff 与无冲突框架同步 template-sync 实现）。当用户提到把上游模板的新功能同步到已有业务仓、评估升级方案或按升级文档施工验收时使用本 Skill。
---

# 通用上游模板升级（biz-upgrade）

通过两阶段闭环（**先评估写改造方案，确认后再开独立分支施工验收**）把上游模板更新安全同步到已有业务项目。调用同级 `biz-init` 提供的确定性脚本（请确保 `biz-upgrade` 与 `biz-init` 安装在同一 skills 目录下）：

```sh
python -B "<skill_dir>/../biz-init/scripts/cli.py" template-diff|template-sync|doctor ...
```

脚本仅负责客观三方哈希比对与无冲突框架文件同步，**不绑定具体模板内部功能**。

## 阶段 1：评估并输出改造方案（严禁修改业务源码）

1. **先查默认来源，再用带序号表格确认升级范围**（先静默跑 `... sources` 获取实际取源方式与地址）：

   | 序号 | 确认项 | 推荐默认 | 说明 |
   | --- | --- | --- | --- |
   | 1 | 目标业务仓 | 当前目录 `.` | 需包含 `project-manifest.json` |
   | 2 | 升级组件角色 | `agent` | 项目已安装的角色（如 `agent` / `mcp` / `backend` / `algorithm`） |
   | 3 | 模板来源与目标版本 | `<当前方式/地址>`、`main` | 确认 `git`（附具体 Git 地址与分支/tag）或 `local`（附本地路径）；用户要改时由 Agent 写入临时 `--sources` 或经同意保存至 `~/.project-initializer/sources.json` |
   | 4 | 改造文档落点 | `docs/upgrades/<role>-<标识>/upgrade-plan.md` | 启用 SDD 的业务仓可改为 `.scratch/upgrade-<role>-<标识>/upgrade-plan.md` |

2. **运行确定性三方扫描（严禁跳过扫描肉眼盲比）**：
   ```sh
   python -B "<skill_dir>/../biz-init/scripts/cli.py" template-diff <role> \
     --target "<业务仓>" [--ref <branch|tag|sha>] \
     [--from-commit <old_sha>] [--source-mode git|local] [--sources <path>]
   ```
   - 若提示 `project-manifest.json` 缺少旧基线 commit，请用户确认旧模板版本后补传 `--from-commit`。

3. **结合上游变更与业务代码做语义评估**：
   - 读取 JSON 中的 `source`、`summary`、`warnings`、`conflicts`、`merge_files`、`protected_business`。
   - 依据上游模板 `base_commit..target_commit` 的 `git log`、`docs/releases/`、`docs/adr/` 与少数关键文件差异（冲突项、合并项、业务示例参考项），以及只读查看业务仓实际定制代码（如 `app/business/`、`AgentRoute.tsx`、`deploy/`），核实真实影响，**绝不编造上游功能**。

4. **将 `upgrade-plan.md` 写入业务仓指定落点**（严格脱敏，禁止写入本机绝对路径或私有凭据），包含：
   - 基本信息（角色、布局、`base_commit` → `target_commit`、升级模式：整版推进 / 局部 cherry-pick）；
   - 本次上游变更与业务收益；
   - 前置风险与提醒（逐条列出脚本 `warnings`：外层脚本变动、新增数据库迁移、前端接线影响等）；
   - 四区改动清单（A 区自动同步汇总、A 区冲突项及合并策略、B 区业务保护区适配点、C 区依赖/环境变量/容器/接线合并点）；
   - 施工步骤、验收标准与回滚边界。

5. **汇报摘要并停止**：等待用户审阅并确认后再进入阶段 2。

## 阶段 2：独立分支施工与验收

1. **隔离环境**：确认业务仓处于**独立新建 Git 分支**，且除本次改造文档外工作区干净。
2. **先预览再同步无冲突框架文件**：
   ```sh
   python -B "<skill_dir>/../biz-init/scripts/cli.py" template-sync <role> \
     --target "<业务仓>" --from-commit <base_commit> --to <target_commit> \
     [--source-mode git|local] [--sources <path>] --dry-run
   ```
   确认无误后去掉 `--dry-run` 执行。脚本在写入前实时重算哈希，临时改动会自动退回 `remaining.conflicts`，**绝不触碰业务保护区、合并区、私有配置或 `project-manifest.json`**。
3. **合并与业务适配**：
   - 逐项解决 `remaining.conflicts`（优先将业务定制回迁至业务目录后再同步框架）；
   - 逐项合并 `remaining.merge_files`（依赖清单、`.env.example`、容器与宿主接线），严禁改动真实私有 `.env.local`；
   - B 区（`app/business/`、`tests/business/`、`renderers/` 等）绝不整体覆盖，仅按方案做必要接口适配或接入新功能。
4. **分层验证**：
   - 依赖锁变更时在对应组件按原生方式刷新/核对锁；
   - 含新增数据库迁移时按上游迁移规范在测试/副本库演练并记录结果；
   - 运行适用组件测试（框架测试、业务测试、前端构建与护栏）；
   - 运行离线体检：`... doctor "<业务仓>" --json`，确保零 `ERROR`。
5. **收尾更新元数据**：
   - **仅在所有适用验证通过且为整版推进模式（非局部 cherry-pick）时**，才更新 `project-manifest.json` 的 `sources.repos.<repo>.commit` 与该来源下所有对齐组件的 `source_commit`（以及 `agent/application.json` 来源 commit）。
   - 验证未通过或仅完成部分时保持原 `source_commit` 不变，向用户清晰列出已完成项、验证结果与未完成项。

## 红线

- 模板源优先级：`--sources` > `PROJECT_INIT_SOURCES` > `~/.project-initializer/sources.json` > `../biz-init/assets/sources.json`。
- 不修改上游模板仓库；不泄露私有配置或凭据；局部 cherry-pick 时不得修改 `source_commit`。
