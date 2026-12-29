# 工具仓协作约定

范围以[设计文档](docs/design.md)、[首版验收](.scratch/mvp/spec.md)和标准 Skill 规范为准。保持 Python 3.13.x 标准库实现（零 `pip install`），所有模板、脚本及静态资源随 Skills 仓库分发。不要修改上游仓库。

- `skills/` 下提供 5 个以 `biz-` 为前缀的独立标准 Skill：`biz-init`（含共享底座 `scripts/cli.py`、`scripts/project_init/`、`assets/`）、`biz-add`、`biz-upgrade`、`biz-doctor`、`biz-update`（后四者调用同级 `../biz-init/scripts/cli.py`）。仓库根目录仅保留 `skills/`、`docs/`、`tests/`、`.scratch/`、`README.md`、`AGENTS.md` 和按需创建的 `GLOSSARY.md`。
- 各 `SKILL.md` 只写通用流程、选项介绍、红线和验证规则，不得硬编码具体模板的新功能清单或易变版本细节。
- 选项、组合与路径校验由 `plan.py` 统一处理；6 套独立现代模板契约（含 `docker` 与默认升级分区规则，另保留 2 套历史兼容清单）见 `skills/biz-init/assets/manifests/`。模板导出优先采用黑名单排除（`exclude` + `common.blocked`），避免写死易变的顶层脚本白名单；新项目只接受 startup.json v2 和统一服务脚本，旧项目只读体检与差异比较。
- 改写只落到已知文件和字段；通用升级引擎（`template_diff.py`）使用黑名单扫描，严格保护业务区、合并区、私有配置与 `project-manifest.json`。不得把本机路径、未提交配置或凭据带入产物。
- 新建、追加、升级扫描/同步和体检不得安装应用依赖、刷新依赖锁、启动服务、访问数据库或执行应用构建。追加与同步前先校验写入范围与哈希，冲突时保留原文件。
- 测试按 [README](README.md#验证) 的方式运行。涉及模板的修改需核对真实模板导出结果，注明未覆盖的平台和场景。临时输出与交付项目分开。
- 本机安装或更新 Skills：按 [README](README.md#安装与更新) 默认一步完成——先在仓库根执行 `git pull --ff-only` 拉取最新提交（仅在用户明确要求同步本地未推送改动时跳过；遇脏工作区或拉取冲突阻断时暂停询问），再删除 `~/.agents/skills/` 下旧的 `biz-init`、`biz-add`、`biz-upgrade`、`biz-doctor`、`biz-update` 并从本仓 `skills/` 完整复制替换（不使用软链，排除 `__pycache__`），完成后汇报当前 `HEAD` 提交摘要。

## Agent skills

### Issue tracker

规格和工单采用 Local Markdown，按功能存放在 `.scratch/`，见[工单约定](docs/agents/issue-tracker.md)。

### Triage labels

本地工单用 `Status:` 记录五个默认分诊标签之一，见[标签映射](docs/agents/triage-labels.md)。

### Domain docs

本仓采用单上下文（single-context），共用根目录 `GLOSSARY.md` 和 `docs/adr/`，见[领域文档约定](docs/agents/domain.md)。

新版项目遵循[启动契约](docs/startup.md)。只跟踪声明和样例。私有配置仅通过受控工具同步，禁止手工查看或输出。业务新增项同步维护 business_inputs、样例和测试。`biz-update` 在明确同步开发环境时按锁安装，不能拉取代码、升级模板、启动或连库。
