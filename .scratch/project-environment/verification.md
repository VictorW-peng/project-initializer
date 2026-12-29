# 验证记录

平台已批准三处接缝和八张工单。仅记录实际执行结果，工单不自动关闭。

## 01

Python 3.13.9，test_environment 和 test_startup_contract。先复现 v1 拒绝 v2 正例及缺少环境解析器，再通过声明、加载与文档副本测试。模板端实际加载待联验。

## 02

test_environment.Generated 3 项通过。真实临时 Git 源含假私有文件，先复现仍依赖 .env.test，修复后验证平铺提交树、子目录忽略失效、强制跟踪、Git 故障和旧声明写前拒绝。Docker 发布和六模板实测待验。

## 03

test_environment、test_startup_contract 共 10 项通过。复现缺少 env 入口、未创建三环境、同库与共享令牌缺失、同步中断无法恢复。修复后在 Git 克隆、CRLF 手改与改名冲突、未跟踪私有状态、密钥丢失及重复执行通过。中断用待办记录模拟。

## 04

test_environment.Generated.test_add_and_upgrade_preserve_local_and_business_inputs 通过。隔离 Git 提交中追加算法，再引入框架配置并 finalize。保留自定义业务声明、注释和本机配置。实际 Agent 追加及迁移历史待验。

## 05

待验。

## 06

待验。

## 07

待验。

## 08

待验。
