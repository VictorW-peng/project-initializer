---
name: biz-doctor
description: 对已有业务项目执行只读离线工程体检，检查 project-manifest.json、目录结构、入口脚本、私密文件隔离、端口冲突、文档相对链接、前端依赖锁、代理目标与可选 Agent 接线。当用户想检查项目结构是否合规或排查初始化/升级后的工程配置问题时使用本 Skill。
---

# 业务项目离线体检（biz-doctor）

执行纯只读静态检查，不安装依赖、不启动服务、不访问数据库。调用同级 `biz-init` 提供的确定性脚本（请确保 `biz-doctor` 与 `biz-init` 安装在同一 skills 目录下）：

```sh
python -B "<skill_dir>/../biz-init/scripts/cli.py" doctor "<业务仓>" --json
```

（未指定目录时默认检查当前工作目录 `.`。退出码 `0` 表示零阻断错误；`1` 表示存在 `errors`。）

## 结果解读与反馈

将 JSON 中的 `errors` 与 `warnings` 整理为带序号的可执行排查清单：

- **`errors`（必须修复）**：
  - 清单缺失或结构非法（含组件 `application.json` 与 `template.json` / 清单不一致）；
  - 必需组件目录、统一入口（`service.sh`/`service.ps1`，过渡兼容 `dev.sh`/`dev.ps1`）或传统入口（`start.sh`/`windows/start.ps1` 等）缺失；
  - 禁止目录或私有配置（如 Agent 的 `.env.local`）误入交付范围或 Git 索引——提醒移除跟踪并轮换凭据，**严禁读取或打印凭据值**；
  - 同机端口冲突、Markdown 相对链接断链、React + Agent 模块接线或代理顺序错误、前端锁根与声明不一致、浏览器直接代理内置工具服务。
  - 新版项目核对公开启动声明、项目身份、已知字段的模板残留与部署隔离。只查公开资产，不能读取实际配置秘密、执行项目代码或联系服务。
- **`warnings`（集成待办）**：
  - 分开报告服务、代理和入口。无聊天入口不要求前端模块或聊天依赖，选择聊天时依赖与锁不符须报错。列明正式鉴别配置和权限待核验、Java 后端启用 `PYTHON_SERVICE_ENABLED` 时的联调核对，以及缺少 `Dockerfile` 的历史模板需提供外部镜像变量。
  - 存量项目报告缺失基线和独立接管风险。体检不证明依赖已安装、数据库可用、能登录或能对话。
  - 明确区分“影响本地运行”与“仅测试/生产部署前补齐”。

## 本机配置检查

在新版项目根运行 `python -B "<skill_dir>/../biz-init/scripts/cli.py" env . --json`，仅用脱敏结果汇报组件、键名、状态及修复办法。禁止查看私有文件和秘密。旧项目仅体检与比较。新增业务配置同步维护 `startup.json`、`.env.example` 和测试。拉取后的配置及依赖同步见 `biz-update`。
