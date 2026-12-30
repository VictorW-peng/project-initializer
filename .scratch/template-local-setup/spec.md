Status: done

# 单模板向导与业务工程初始化

单模板新增本地向导后，业务工程仍由仓内 CLI 生成，由项目根 `scripts/dev.ps1` 或 `scripts/dev.sh` 统一启动。组件识别 `project-manifest.json` 后跳过单模板自动向导，克隆后尚无私有文件时也如此。使用方法见 [CLI 指南](../../docs/cli.md)。

六套模板生成的 local、test、production 文件使用业务项目的标识、组件名和端口，均被 Git 忽略。需要数据库的组件提示缺失的密码，进程提供的密码不回写。克隆后能用 `env --apply` 重建配置，重复执行保留已有配置。追加 Agent 并拉取后，每份克隆沿用各自的连接和桥接地址。

## 离线回归

初始化器 `374aa5e` 直接运行仓内 `skills/biz-init/scripts/cli.py`。应用 `7ddcabd` 与 Agent `c14f0cf` 基线通过六套模板新建、体检、克隆和重复同步。PowerShell 与 Git Bash 的根 `check local` 均能区分缺少密码和进程已提供密码，未安装依赖仍提示待安装。双人追加用例 [test_add_and_pull](../../tests/test_environment_integration.py) 覆盖 Java、Python 两种 React 组合。

应用 `39fcdc9` 与 Agent `33ad78e` 复跑上述回归通过。六套模板均导出 `scripts/setup_local.py`。在空克隆中单独执行导出脚本的 PowerShell 和 Bash 入口判断，均跳过向导，无清单的独立模板对照均进入向导分支。

用平台 `sources.workspace.json` 生成 `python-react` 加 Agent，三端九个私有文件均未进入索引，连续两次同步和检查未改写配置。[模拟终端用例](../../tests/test_startup_scripts.py) 验证填一次同库口令后重入不再询问。本轮未安装依赖、启动服务或连接数据库，实际服务就绪由平台验证。

## 本机开发验收

2026-12-30，在[固定版本验证](https://github.com/VictorW-peng/ai-agent-platform/blob/7cc36614600cab2e11c3cccc2d7c35bcd0bd6cb1/docs/workflows/project-environment.md#独立模板与初始化工具)中，`374aa5e` 配合应用 `39fcdc9` 和 Agent `33ad78e` 生成 Python + React + Agent。Windows 通过根命令启动后三端为 healthy，再次启动复用三个进程，检查及停服通过。该实测补足前述离线用例的服务就绪证据。
