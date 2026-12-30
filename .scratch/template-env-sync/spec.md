Status: done

# 初始化器适配、模板隔离与 WSL 端口探针收口

面向 `project-initializer`（`feat/project-environment`，基线 `d73d303`）。确保新版模板独立本地配置同步及仓库根联调入口不与派生项目互相踩踏，补齐显式 SQLite 独立 Agent 边界与说明，并安全修复 WSL 停服后立即 `status`/`start` 偶报 `conflict` 的问题。

## 规格边界

1. **存储默认与显式 SQLite 边界**
   - 所有含数据库组合及单独新建 Agent 均保持默认 PostgreSQL（与 `d73d303` 一致），不得因缺少凭据自动切换 SQLite。
   - 仅单独生成 Agent（无其他组件）且显式指定 `--database-type sqlite` 时，本机 `local` 单进程使用 SQLite，`test` 与 `production` 仍使用 PostgreSQL；`deploy/compose.dev.yaml` 使用 `sqlite` 且不生成 `compose.prepare.yaml`，`deploy/compose.yaml` 仍使用 `postgresql`。
   - 组合、轻量、桥接、分库及非 `local` 环境中，任何方式传入 `DATABASE_TYPE=sqlite` 均在 `environment.link()` 与根脚本 `blockers()` 中被阻断（`conflict` / `DATABASE_TYPE`）；本地 SQLite 模式下 `DATABASE_SSL_MODE=verify-full` 不误阻断 `DATABASE_SSL_ROOT_CERT`。
   - 已显式选择 PostgreSQL 或 SQLite 的既有工程在 `doctor`、`env`、`template-diff`、`template-sync`、`template-finalize` 中均保持原存储选择不变。
2. **模板新路径与派生项目隔离**
   - `agent-service-template` 仓库根 `dev.*` 与 `test-host/` 禁止交付或同步到派生项目（`monorepo` 与 `flat` 均只导出 `backend/`，含前端聊天时另导出 `frontend-module/`）。
   - `doctor` 对 v2 Agent 项目显式拒绝项目根或组件根出现 `dev.*` 或 `test-host`。
   - 派生项目保留 `project-manifest.json`，模板侧 `scripts/setup_local.py` 在派生目录中自动跳过/拒绝接管，不与项目根 `scripts/dev.{ps1,sh}` 互相踩踏。
3. **WSL 停服后立即 `status` / `start` 端口探针安全修复**
   - 不得一概将连接超时视为端口空闲；HTTP 响应阶段超时始终保持 `conflict`，Windows 及非 Linux 平台连接超时保持 `conflict`。
   - 仅在 Linux 平台 `connect()` 阶段发生 `TimeoutError`、且关闭探针套接字后同时满足以下全部条件时判定为 `stopped`：
     1. 可读取 `/proc/net/tcp`（存在 `/proc/net/tcp6` 时一并读取，任一异常按失败关闭）；
     2. 对应端口在 `tcp`/`tcp6` 中无任何非 `TIME_WAIT`（`06`）的本地端口占用（排除 `LISTEN` `0A`、`ESTABLISHED` `01`、`CLOSE_WAIT` `08`、`FIN_WAIT` 等），且无回环活跃连接；
     3. 存在该端口残留 `TIME_WAIT`（`local_port == port` 或回环到回环 `rem_port == port`）；
     4. 带 `SO_REUSEADDR` 的 `bind(("127.0.0.1", port))` 成功（排除宿主镜像监听或不可绑定端口）。
   - 探针 HTTP 请求显式携带 `Connection: close` 并按 `Content-Length` 上限（64 KiB）排空健康响应，减少停服前的连接复位。

## 实施工单与验收记录

- [01-initializer-sync](issues/01-initializer-sync.md)
- [verification.md](verification.md)

## 本机开发验收

2026-12-30，`a04d2d5` 的[验证记录](verification.md)确认默认 PostgreSQL、派生工程隔离和 WSL 探针处理。安装后的生成和启停见[项目环境验收](../project-environment/verification.md#本机开发验收)。首次测试的目录来源跳过和宿主依赖断言分别补测，不合并计作同一版本的全量回归。
