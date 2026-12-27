# 组合目录预验

2026-12-27，内嵌三仓 main 工作树。按 Git 跟踪和新增源文件清单抽取公开文件，排除私有配置、工作目录、测试宿主和安装产物。临时目录无 Git 元数据，使用 source.resolve、assembly.export、root_assets.render 和 doctor.inspect 按目录模式验证。此记录不代表提交版 CLI、升级或追加已经通过。

| 批次 | 生成组合 | 结果 |
| --- | --- | --- |
| Java 与助手 | 根路径默认侧栏、/tools/ 侧栏、/tools/ 独立页、根路径仅 API、/tools/ 四入口并存 | 5 套体检无错误。Java 快照来自初始化器 55、应用 566、Agent 399 份文件，早于 Escape 最终调整。 |
| Python | 根路径普通、/tools/ 普通、/tools/ 侧栏、根路径仅 API | 4 套体检无错误。取 01 与 02 首轮交付的初始化器和 PY2 初版，早于 R05 修复。 |

核对每套的完整前端依赖与锁，仅改项目身份。仅 API 不带聊天 UI，检查注册表、入口声明、三环境 Cookie 路径和桥接开关，未携带实际服务令牌或私有配置。目录来源无提交号，运行前仍需真实部署变量。

两套 /tools/ 使用根 check、离线 install、再 check。Java 三服务、Python 普通两服务安装成功，前端依赖声明、锁以及 Python 服务的项目与锁文件字节不变。Java 使用 15210、15211、15216 端口，Python 预设 15210、15212。

- [Java 与助手侧栏](../../../app-project-templates/.scratch/foundation-agent/platform-verification.md)已跑通浏览器、服务和隔离数据库。Java 测试样例路径 J04 已修复并复验。
- [Python 和前端](../../../app-project-templates/.scratch/foundation-python/platform-verification.md)记录了派生导出、同步及工程验证。
- [初始化器评审](review.md)另跟踪独立页重挂、追加冲突、Python 服务名和桥接检查。正式组合需以相同的受审提交验证，包含实际追加、四入口、仅 API、代理与端口覆盖。

## 独立助手页

第二轮评审的生成器，使用完整 React 宿主和 Agent 聊天模块生成独立页，离线安装及 TypeScript 类型检查通过。Windows Chromium 实访 /tools/ 下的 Vite 页面，Playwright 提供受控 API 响应，未调用外部服务。

- 连续两次 401 时，每次只增加一次 me 复核，始终等用户点击重开，服务恢复后可手动打开。
- 从 /tools/chat/S 首次进入可见对应历史。在另一标签发送宿主的身份变更通知并切换成员后，地址回到 /tools/chat，原内容消失。新成员在手动打开前后均未访问 S。另测窗口聚焦时用户编号不变、助手返回 409 viewer_changed，行为一致。
- 将独立页身份模板的增量按原 pageHome 占位符渲染到隔离副本，重新检查类型。/tools/ 下分别进入 Chat、CHAT/S、%63hat/S、ch%41t/、%43%68%61%74/S，每次拒绝后仅复核一次，地址归一，手动恢复均通过，未请求旧 S。根路径变体由内存用例覆盖。
- 本轮服务已停止，入口端口释放。真实 SSE 与数据库仅在侧栏组合实测。

重新组合 PY2 修正后的 Python 和受审聊天模块，在 /tools/ 新建侧栏应用。三个服务离线安装检查、锁保护、派生 OpenAPI、类型、生产预算、真实登录、提问、撤权和账户切换均通过。详细边界见[Python 组合](../../../app-project-templates/.scratch/foundation-python/platform-verification.md)。
