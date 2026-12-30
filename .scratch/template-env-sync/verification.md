# 验证记录（`template-env-sync`）

验证日期：2026-12-30（Windows 本机，Python 3.13.x，全程离线，未访问网络、未安装应用依赖、未启动真实服务或数据库，未修改已安装 `~/.agents/skills/`）。

## 1. 全套离线及配对测试套件

命令：

```powershell
$sources = (Resolve-Path '..\sources.workspace.json').Path
$env:PYTHONPATH = "$PWD/skills/biz-init/scripts"
$env:PROJECT_INIT_SOURCES = $sources
$env:PROJECT_INIT_PAIRED_SOURCES = $sources
$env:PROJECT_INIT_XINJING_SOURCES = $sources
$env:PROJECT_INIT_DEVELOPMENT_SOURCES = $sources
python -B -m unittest discover -s tests -v
```

- 上游工作区基线：`app-project-templates` `6c6e804`、`agent-service-template` `ea15b9e`。
- 结果：共运行 177 项，**174 项通过**，2 项跳过（`test_light.LightDeliveryTests.test_both_proxy_modes_and_shell` 与 `test_modified_proxy_import_is_not_a_slot`，均限定非 Git 目录夹具），1 项既有无关断言失败：
  - `test_light.LightDeliveryTests.test_drawer_and_api (entry='api')`（`tests/test_light.py:219`）：上游 `react-frontend-template/package.json` 已内置 `lucide-react`，该测试仍断言基础前端不含 `lucide-react`，属于既有基线漂移，本次未改动无关测试文件。
- 新增及更新定向用例全部通过：
  - `test_startup_scripts.GeneratedScripts.test_sqlite_is_local_only`
  - `test_startup_scripts.GeneratedScripts.test_default_postgresql_and_combinations_never_auto_switch_to_sqlite`
  - `test_runtime_scripts.RuntimeTests.test_linux_probe_timeout_accepts_only_verified_time_wait_and_bindable_port`
  - `test_environment_compose.ComposeInputs.test_standalone_agent_postgresql_default_vs_explicit_sqlite_compose`
  - `test_startup_cli.StartupCLI.test_agent_upgrade_preserves_selected_storage_and_ignores_root_dev_and_test_host`
  - `test_cli.IntegrationTests.test_agent_services`、`test_standalone_agent_explicit_sqlite_and_root_exclusion`、`test_add_preserves_custom_indexes_and_refreshes_unedited_rules`、`test_runtime_doctor_and_conflict`

## 2. 真实模板仓隔离导出与升级比对

在隔离目录 `.codex-temp/template-env-sync-final-task_56d09b6bbd4e/` 使用 `skills/biz-init/scripts/cli.py` 与 `../sources.workspace.json`（`app` `6c6e804`、`agent` `ea15b9e`）实测以下 6 组场景，全部通过后已核验清理临时目录：

1. **独立 Agent `monorepo`（默认无 `--database-type`）**：清单 `storage.agent == "postgresql"`，`.env.example` / `.env.local` / `.env.test` / `.env.production` 均为 `DATABASE_TYPE=postgresql`，生成 `deploy/compose.prepare.yaml`，`doctor --json` 通过；`dev.ps1 check local -json` 报缺 `DATABASE_PASSWORD`（不切 SQLite）；`scripts/setup_local.py setup` 识别 `project-manifest.json` 并拒绝接管；项目根与 `services/agent/` 均不含 `dev.ps1`、`dev.sh`、`test-host`。
2. **独立 Agent `flat`（默认无 `--database-type`）**：清单 `storage.agent == "postgresql"`，`.env.local` 为 `postgresql`，`doctor --json` 通过，无 `dev.*` 与 `test-host` 泄漏。
3. **独立 Agent `monorepo`（显式 `--database-type sqlite`）**：清单 `storage.agent == "sqlite"`，`.env.example` 与 `.env.local` 为 `DATABASE_TYPE=sqlite`，`.env.test` 与 `.env.production` 为 `DATABASE_TYPE=postgresql`，无 `compose.prepare.yaml`，`compose.dev.yaml` 为 `sqlite`、`compose.yaml` 为 `postgresql`；重复 `env --apply --json` 幂等，全新 `git clone` 后 `env --apply --json` 正确重建 `.env.local`；`dev.ps1 check local -json` 仅报 `dependencies=install_required` 与 `model=unconfigured`（`missing=[]`），`dev.ps1 check test -json` 要求 `DATABASE_PASSWORD`，进程强传 `DATABASE_TYPE=sqlite` 于 `test` 环境被 `conflict` 阻断。
4. **独立 Agent `flat`（显式 `--database-type sqlite`）**：`doctor --json` 通过，`.env.local` 为 `sqlite`、`.env.test` 为 `postgresql`。
5. **轻量应用（`react-frontend + agent`）与桥接应用（`python-react + agent`）**：均保持 `postgresql`（桥接含 `shared_database=["backend","agent"]`），`doctor --json` 通过；轻量应用 `dev.ps1 check local -services agent -json` 进程注入 `DATABASE_TYPE=sqlite` 时报 `conflict` 阻断。
6. **升级比对（`f13cc6e -> ea15b9e`）**：对默认 PostgreSQL 与显式 SQLite 两个独立 Agent 分别执行 `template-diff agent --from-commit f13cc6e --ref ea15b9e`，输出中均无仓库根 `dev.ps1`、`dev.sh` 或 `test-host`。

## 3. 未验证范围（交由平台与人工合并验收）

- 未在真实 Linux / WSL2 主机上启动前端/后端/Agent 进程、复现真实内核 `TIME_WAIT` 停服后立即 `status`/`start`（本次通过构造 Linux `/proc/net/tcp{,6}` 文本、套接字绑定失败/成功与 `connect`/`getresponse` 超时模拟覆盖全部正反边界）。
- 未验证应用 `main` `a40a8bc` 与 Agent `5c170e2` 的最新组合导出、未替换 `~/.agents/skills/` 5 个 Skill、未执行真实依赖安装、服务启停、数据库迁移或模型请求。
