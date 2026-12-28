# 项目启动实施自验记录

2026-12-28，feat/project-startup。等待平台独立审核与联验。各工单保留原状态，以下仅记录本仓实测范围。

## 环境与复现

- Windows、Python 3.13.9、Windows PowerShell、Git Bash。Git Bash 仅覆盖 Windows 下的 Bash 入口，未按 Linux 计。未操作已安装 Skill、既有服务或数据库。
- 在仓库根将 PYTHONPATH 指向 skills/biz-init/scripts 与 tests，TEST_BASH 指向 Git Bash，按 README 运行标准库测试。受控脚本测试使用临时派生项目和不联网的模拟服务。升级测试使用双提交 Git 样例。
- 本地来源仅使用 Git 已提交内容。将 PROJECT_INIT_SOURCES 指向指定两个本地模板仓的来源配置，配对验证另以 PROJECT_INIT_PAIRED_SOURCES、PROJECT_INIT_XINJING_SOURCES 指向同一配置。未上传私有材料。来源随开发持续变化，提交版样例尚未经过独立评审，正式联验需再固定三仓版本。
- 仅提供应用来源的一次 discover 共 140 项，跳过 33 项，最初 6 处失败。旧项目追加无库算法误拦、四个损坏锁样例缺声明、运行脚本与端口清单不一致均已修正并逐项复验。未把这次运行计为整套通过。
- test_startup_cli 与 test_template_diff 定向组合通过 23 项。新增短项目标识用例后，启动 CLI、派生脚本和应用真实导出子集通过 18 项。最后一次复验含 test_startup_scripts、原失败项、旧项目布局、Java 与 Python 真实导出、芯境开发容器防误配，共 15 项通过。各批有重叠，不累加。
- 公开模板真实导出包括 React + Java、React + Python 和 Java/Python 应用及独立服务的常规、平铺布局。只执行装配与离线体检。工作树中的 Agent 公开声明先通过字段和清单预验。

## 提交版组合复验

应用仓以 `feat(startup): gate Java readiness on controlled admin enrollment`、Agent 仓以 `feat(startup): validate service configuration offline` 为本轮末次复验的提交标题。先前批次以当时的本地 HEAD 为准。使用实际提交版在 Windows 生成临时派生项目，未运行模板应用。

- `test_xinjing.LoginDeliveryTests.test_matrix`、`test_cli.IntegrationTests.test_agent_services` 和 `test_cli.IntegrationTests.test_incremental` 三项通过。覆盖 Java 与 Python 两种前后端组合、各自带助手与轻量组合，分别验证普通登录和芯境选择。另验独立 Agent 两种布局、追加冲突及定制文档保留。
- `test_agent_composition.AgentDeliveryTests` 中的 `test_drawer_and_append`、`test_python_append_preserves_startup_identity_and_private_files`、`test_api_without_chat` 三项通过。核对新建和追加的前端资产、Python 追加保留身份及私有文件、仅 API 不引入聊天。
- Git 差异空白检查通过。Ruff 检查本轮改动文件除 tests/test_cli.py 外均通过。该文件原有 F841 已与改前版本核对，按范围保留。

## 验收证据与边界

| 约定 | 本仓证据 | 需平台或模板补验 |
| --- | --- | --- |
| A1 首用 | 版本区间、显式空值、缺项非零、安装隔离、重跑保留本地值，项目身份与模板残留负例 | 双系统真实安装、交互终端与首次登录 |
| A2 空库及重启 | 选定服务统一预检，前台 prepare 成功后再启动 | 真实专库、并发、同版重启、换机与权限 |
| A3 中断恢复 | 模拟 prepare 失败无后续启动，恢复重试重新准备 | 错库、克隆、无历史、扩展、未知修订与实际中断 |
| A4 默认生产 | 基础编排固定 validate，文档列独立迁移、授权、审阅与回退 | 发布包、镜像、运行账号只读、数据库对象权限 |
| A5 显式 auto | 基础编排无首管或迁移文件指针，拒绝把两类输入声明为运行项。逐次短任务交服务同版发布启动器 | 受控启动器实测、进程树与挂载、两连接同库、一次性交接与切回 |
| A6 首管 | 根保留交互终端，不向普通服务传 FIRST_ADMIN_FILE | 三服务中断、并发、首访及异常绑定 |
| A7 追加 | 增量配置与权限预览，保留原有标识和受保护内容 | 真实权限、已有登录与业务数据、授权对话 |
| A8 升级 | 双提交精确清单、定制、ledger、历史修订、占位与重跑 | 真实跨版及三域数据保留 |
| A9 存量 | 旧库风险与接管提示，旧工程无库追加不改变布局 | 非空无历史库拒绝且无写入 |
| A10 条件 | Java 缓存切换、芯境、桥接一次配置、无模型延后、独立 Agent 与纯前端 | SQLite 持久化、Oracle 隔离、授权无模型状态、实际对话及生产预检 |
| A11 配置 | 原生优先级、角色隔离、容器专用来源、拒绝回环目标及芯境空插值覆盖 | Docker CLI 不可用，未验真实镜像、证书链、可达性和运行端重新核验 |

P0-1 至 P0-5 分别对应设计中的 A2/A4/A5、A5/A11、A2/A3/A7/A9、A2/A6/A10、A7/A8。数据库和首管证据需由服务入口获得，不能用脚本替身、静态声明或离线体检代替。正式 review 和 doc-sync 由平台协调后续阶段。
