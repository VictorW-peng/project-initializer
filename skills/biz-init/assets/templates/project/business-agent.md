# 业务智能体开发指南

以下路径和命令以[智能体服务目录](../)为起点。安装、启停和身份认证要求见[服务规则](../AGENTS.md)。

## 第一次运行

1. 从项目根运行 `dev start`，本地按 [.env.example](../.env.example) 指引在私有 `.env.local` 中填写 `OPENAI_BASE_URL`、`OPENAI_MODEL` 和 `OPENAI_API_KEY`。密钥仅保存在私有配置或运行环境中。
2. {startup}

## 常见修改

| 任务 | 入口与验证 |
| --- | --- |
| 修改回答风格 | 编辑[系统提示词](../app/business/prompts/system.md)，重启服务后新建对话验证。 |
| 调整角色或欢迎语 | 修改[业务入口](../app/business/agent.py)中的 `AgentData` 和 `Branding`，保留 `application` 导出。 |
| 增加本地工具 | 在 [app/business/](../app/business/) 实现函数，在已有 `BusinessApp` 的 `local_tools` 中注册。检查调用权限和公开结果，重启后核对工具列表并验证一次调用。 |
{renderer}

将业务回归用例放在 [tests/business/](../tests/business/)。增加用例后在服务目录运行 `uv run --locked pytest -q tests/business`。完整验证前按服务规则停止相关进程。
