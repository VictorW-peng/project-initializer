---
name: biz-upgrade
description: 评估上游平台模板升级对现有业务项目的影响面与回归成本，检查业务侧框架改动沉淀价值，并在用户确认后按模板权威对齐框架层（支持 frontend、backend、algorithm、agent 等角色）。当用户提到评估模板升级、同步上游模板新能力、检查框架改动是否需沉淀或按升级决策单执行对齐验收时使用本 Skill。
---

# 上游模板升级与对齐（biz-upgrade）

遵循 **「模板 = 经过验证的最佳实践」** 原则：不长期维持框架层双分支合并。业务侧在框架层沉淀出的通用好能力应优先反哺模板仓；其余框架改动在用户确认收益与回归成本后，直接按新版模板权威对齐。

调用同级 `biz-init` 提供的确定性脚本（请确保 `biz-upgrade` 与 `biz-init` 安装在同一 skills 目录下）：

```sh
python -B "<skill_dir>/../biz-init/scripts/cli.py" template-diff|template-sync|template-finalize|doctor ...
```

脚本仅负责客观三方哈希比对、影响面信号收集与框架层对齐同步，**不绑定具体模板内部功能**。

## 阶段 1：只读评估与升级决策单（严禁修改业务源码）

1. **先查默认来源，再用带序号表格确认升级范围**（先静默跑 `... sources` 获取实际取源方式与地址）：

   | 序号 | 确认项 | 推荐默认 | 说明 |
   | --- | --- | --- | --- |
   | 1 | 目标业务仓 | 当前目录 `.` | 需包含 `project-manifest.json` |
   | 2 | 升级组件角色 | 按需选择 | 项目已安装的角色（`frontend` / `backend` / `algorithm` / `agent`） |
   | 3 | 模板来源与目标版本 | `<当前方式/地址>`、默认分支 | 确认 `git`（附具体 Git 地址与分支/tag）或 `local`（附本地路径）；用户要改时由 Agent 写入临时 `--sources` 或经同意保存至 `~/.project-initializer/sources.json` |
   | 4 | 评估文档落点 | `docs/upgrades/<role>-<标识>/upgrade-plan.md` | 启用 SDD 的业务仓可改为 `.scratch/upgrade-<role>-<标识>/upgrade-plan.md` |

2. **运行确定性扫描（严禁跳过扫描盲比）**：
   ```sh
   python -B "<skill_dir>/../biz-init/scripts/cli.py" template-diff <role> \
     --target "<业务仓>" [--ref <branch|tag|sha>] \
     [--from-commit <old_sha>] [--source-mode git|local] [--sources <path>]
   ```
   - 若提示 `project-manifest.json` 缺少旧基线 commit，请用户确认旧模板版本后补传 `--from-commit`。

3. **只读分析并写入升级决策单 `upgrade-plan.md`**（严格脱敏，禁止写入本机绝对路径或私有凭据）：
   读取 JSON 中的 `source`、`summary`、`impact_signals`、`warnings`、`framework_overrides`、`merge_files`、`protected_business`，结合上游 `base_commit..target_commit` 的 `git log`、`docs/releases/`、`docs/adr/` 与关键文件差异，完成以下 4 项决策信息：
   - **升级收益**：用业务语言说明新版模板带来的新能力、效果改进或关键修复，以及暂不升级的差距（**绝不编造上游功能**）。
   - **影响面与风险评级（低 / 中 / 高）**：依据 `impact_signals`（`framework_areas`、`dependencies_changed`、`config_changed`、`migrations_added`、`entry_or_deploy_changed`、`frontend_changed`、`business_reference_changed`）逐项亮灯，并**只读检索业务区代码是否引用了变动框架模块**，点名受波及的已有业务功能。
   - **业务侧框架改动沉淀检查**：逐项审阅 `framework_overrides`（含上游未改但业务改过的隐性改动与重叠改动），给出清晰归类建议：
     - **建议先沉淀回模板**：通用框架改进或修复，上游尚无；
     - **可直接按模板覆盖**：临时绕过或上游已有更好实现；
     - **误写进框架的业务逻辑**：施工前应迁回业务保护区；
     - **初始化改写过的文档/链接**：覆盖后需按项目端口、标题与目录复核。
   - **精确回归验证清单**：基于实际影响面生成可勾选的具体业务回归项（如测试/副本库迁移演练、受波及的已有业务功能回归、前端流式/登录态、依赖锁、启停与部署脚本检查），避免空泛的“跑一下测试”。

4. **汇报摘要并停止，请用户从 3 个带序号出口中拍板**：
   1. **暂不升级**：评估单留档，不改一行代码直接结束。
   2. **先沉淀再升级**：在评估文档同目录整理一份「待沉淀到模板的改动清单」（改了哪些文件、解决了什么问题），待用户将通用能力合入上游模板后再重新评估升级。
   3. **按新版模板对齐升级（进入阶段 2）**：确认以新版模板权威对齐框架层（若用户明确要求暂保留部分框架补丁，可改为保守模式，不使用 `--adopt-template`）。

## 阶段 2：独立分支对齐框架与定向回归验收（仅当用户选 3）

1. **隔离环境**：确认业务仓处于**独立新建 Git 分支**，且除本次评估文档外工作区干净。
2. **先迁回误放的业务逻辑**：若阶段 1 发现框架层混入项目特有业务逻辑，先将其迁回业务保护区。
3. **先预览再对齐框架层**：
   ```sh
   python -B "<skill_dir>/../biz-init/scripts/cli.py" template-sync <role> \
     --target "<业务仓>" --from-commit <base_commit> --to <target_commit> \
     [--source-mode git|local] [--sources <path>] --adopt-template --dry-run
   ```
   核对 `planned` 与 `adopted_overrides` 无误后去掉 `--dry-run` 执行。脚本在写入前实时重算哈希，异常时完整回滚，**绝不触碰业务保护区、合并区、私有配置或 `project-manifest.json`**。
   - 新版启动项目以可信的两版提交为准，默认仅同步明确受管且未修改的文件。使用 `--adopt-template` 可恢复仅在项目侧修改或删除的框架文件。项目自报的例外不能解锁业务区。存在冲突或涉及已发布修订时禁止强制覆盖，先核对启动声明并手动合并。
   - 如用户明确选择保守模式保留框架补丁，去掉 `--adopt-template`，再人工处理 `remaining.conflicts`。
4. **合并区与业务区最小适配**：
   - 逐项合并 `remaining.merge_files`（依赖清单、`.env.example` 和声明、容器与宿主接线），严禁改动真实私有 `.env.local`；
   - 按 `warnings` 核对外层项目根 `scripts/`、`deploy/` 与初始化文档相对链接/端口说明；
   - 业务保护区（`app/business/**`、`tests/business/**`、`renderers/**` 等）绝不整体覆盖，仅按评估单对受影响接口做最小适配。
5. **按阶段 1 回归验证清单逐项验收**：
   - 核对依赖声明与配对锁。含聊天入口时检查组件外组合资产和测试宿主依赖变化，保留业务注册与渲染器。错配时停止推进基线，不自动刷新锁。
   - 列明新增必填配置、各域迁移版本、权限、执行时机、备份与回退。由交付方在获准的副本演练，收集脱敏结果。无基线或未知库先独立评估接管。
   - 由项目方提供核心业务回归、适用组件测试与前端构建结果。Skill 只做离线检查，不安装依赖、不构建、不启动、不访问数据库、不直接读写私有配置；
   - 运行离线体检：`... doctor "<业务仓>" --json`，确保零 `ERROR`。
6. **收尾更新元数据**：
   - **仅在全部适用验证通过且为整版对齐（非局部挑拣）时**，先同步合并区中的 `template.json`（如有变更），再调用确定性收尾命令原子更新 `project-manifest.json` 与组件 `application.json` 并自动执行体检：
     ```sh
     python -B "<skill_dir>/../biz-init/scripts/cli.py" template-finalize <role> \
       --target "<业务仓>" --commit <target_commit> [--ref <branch|tag>] [--source-mode git|local] [--sources <path>]
     ```
   - 新版项目若经人工合并并复验，仍需保留定制差异，逐个核对 template-diff 中的 `modified_in_both` 或 `custom_light_file` 路径。在收尾命令逐项加 `--verified-resolution <相对项目根的路径>`，先用 `--dry-run` 重算。未决冲突、待同步项、未合并的版本声明、历史修订改写及来源异常均不能这样放行。
   - 验证未通过或仅完成部分时保持原 `source_commit` 不变，向用户列出已完成项、验证结果与未完成项，便于零成本放弃分支。

## 红线

- 未经用户在阶段 1 明确选择出口 3，严禁使用 `--adopt-template` 或改动业务源码。
- 模板源优先级：`--sources` > `PROJECT_INIT_SOURCES` > `~/.project-initializer/sources.json` > `../biz-init/assets/sources.json`。
- 不修改上游模板仓库；不泄露本机绝对路径、私有配置或凭据；局部同步不得修改 `source_commit`。

保留业务输入、业务迁移、授权和所有已发布修订。核对框架声明与项目化样例后，由 finalize 衔接本机同步，分别报告模板版本和本机待办。依赖同步交给 `biz-update`。

## 本机配置检查

在新版项目根运行 `python -B "<skill_dir>/../biz-init/scripts/cli.py" env . --json`，仅用脱敏结果汇报组件、键名、状态及修复办法。禁止查看私有文件和秘密。旧项目仅体检与比较。新增业务配置同步维护 `startup.json`、`.env.example` 和测试。拉取后的配置及依赖同步见 `biz-update`。
