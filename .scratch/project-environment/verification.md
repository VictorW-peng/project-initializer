# 验证记录

平台已批准三处接缝和八张工单。仅记录实际执行结果，工单不自动关闭。

## 01

Python 3.13.9，test_environment 和 test_startup_contract。先复现 v1 拒绝 v2 正例及缺少环境解析器，再通过声明、加载与文档副本测试。模板端实际加载待联验。

## 02

test_environment.Generated 3 项通过。真实临时 Git 源含假私有文件，先复现仍依赖 .env.test，修复后验证平铺提交树、子目录忽略失效、强制跟踪、Git 故障和旧声明写前拒绝。Docker 发布和六模板实测待验。

## 03

test_environment、test_startup_contract 共 10 项通过。复现缺少 env 入口、未创建三环境、同库与共享令牌缺失、同步中断无法恢复。修复后在 Git 克隆、CRLF 手改与改名冲突、未跟踪私有状态、密钥丢失及重复执行通过。中断用待办记录模拟。

## 04

test_environment.Generated.test_add_and_upgrade_preserve_local_and_business_inputs 通过。隔离 Git 提交中追加算法，再引入框架配置并 finalize。保留自定义业务声明、注释和本机配置。真实应用 d6a4240 和 Agent c667693 双人克隆追加通过，覆盖两端各自端口、密码和派生桥接地址。真实库迁移历史待验。

## 05

开发与生产生成文件隔离测试通过。应用 e9b20e87、Agent eb916011 早期 Git 导出通过 Java/Python 配 React 和 Agent、轻量子路径、独立 SQLite Agent、纯前端与两个平铺服务。修复旧 Cookie 字段和服务名称锚点，平铺 .gitignore 去重打乱顺序问题可复现。Python + React /tools/ 的默认与自定义端口（17040、17041）均通过，开发和生产分别改坏映射、Cookie 路径、内部端口，12 次体检均拒绝。无本机 Docker CLI，未构建镜像或启动容器。外部桥接地址改用进程可选透传，平台另报 WSL Compose 合并通过。

## 06

Windows Python 3.13.9 离线及隔离用例通过。test_environment、test_environment_compose、test_startup_contract 16 项，另通过 PowerShell 和 Git Bash 入口、test 独立文件两项。回环 HTTP 替身核验 IDE 匹配、冲突及禁止停止，脚本替身验证按锁更新、重复和独立失败。Windows 空闲端口误报已复现，增加连接等待后空闲、无响应和 IDE 两项通过。端到端真实启动、PID 复用、Linux 原生和首登待验。

## 07

先复现旧入口和缺少第五个 Skill，再通过 test_assets 七项。核对新增指南、服务分层及五个 Skill 的脱敏入口。未执行全局安装。

## 08

待验。
