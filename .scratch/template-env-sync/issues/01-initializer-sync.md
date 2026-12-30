Status: done

# 01 初始化器适配、模板根隔离与 WSL TIME_WAIT 探针修复

## 范围

- 保持默认 PostgreSQL（含单独新建 Agent），完善显式 `--database-type sqlite` 在预览（`startup.py`）、同步校验（`environment.py`）、根启动脚本（`scripts/startup.py`）、指南与待办（`agent_exporter.py`、`root_assets.py`）中的全链路一致性。
- 在 `doctor.py` 中对 v2 Agent 项目增加禁止模板根 `dev.*` 与 `test-host` 交付的静态校验，并核对 `source.py`、`template_diff.py` 与 `setup_local.py` 边界。
- 在 `skills/biz-init/assets/templates/scripts/startup.py` 中实现 `linux_time_wait_only()` 与 `probe()` 的安全超时判定，禁止将无 `TIME_WAIT` 证据或响应阶段超时误判为空闲。
- 补充离线单元测试、升级保留测试、WSL 探针边界测试与基于工作区真实模板仓的离线导出验收（禁用网络、真实服务与数据库），不修改本机已安装 Skills。

## Comments

- 2026-12-30：按用户最新裁决，保持独立新建 Agent 默认 PostgreSQL，仅保留显式 `--database-type sqlite` 独立 local 路径与全部隔离/探针修复及测试。

- [x] 验证默认存储、派生边界、探针及宿主依赖回归，结果见[验证记录](../verification.md)。
