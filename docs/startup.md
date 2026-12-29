# 启动协议 v2

适用于新版生成项目。旧协议仅只读体检和版本比较。组件交付独立的 [startup.json 声明及样例](startup/contract.md)。[短动作结果](startup/result.schema.json) 仍为 v1，服务目标文件 format 为 1，PostgreSQL 的 project_meta 登记 format_version 为 2。

- 新建和首次本地启动按组合分别生成 .env.local、.env.test、.env.production。仅跟踪 startup.json 和 .env.example。业务键、来源、空值和改名按声明校验。保护 .startup 与 .runtime，禁止发布绑定、秘密及一次性输入。
- [开发入口](../README.md#运行生成后的新项目) 为 dev.ps1 和 dev.sh。根调度服务脚本，组件负责进程身份及数据库核准。健康头 X-App-Project、X-App-Env、X-App-Service 必须分别匹配项目标识、环境和模板 ID。仅用于开发状态判断，不能证明授权或进程属主。
- PostgreSQL 每应用每环境一个账号，服务分别持有 .startup/targets 下的批准文件。应用与助手可先后登记各自获准的域。库标识首次由持锁方分配，未绑定须先保证可写回。每次启动由模板复核目标、属主、版本、对象及历史。未知登记、未授权对象或旧格式停止处理。
- local 默认 auto，test 和 production 默认 validate。validate 不能限制账号本身的 DDL 权限。显式 auto 下已绑定冷启动持锁应用待执行修订。单独变更由服务 db-migrate 执行，db-validate 不开通首管。仅会话服务通过隐藏输入或一次性 FIRST_ADMIN_FILE 开通首管，禁止写入环境文件。
- [配置同步、IDE 与容器](cli.md#同步开发环境) 按服务隔离。更新不拉代码、不升级模板、不写数据库。登录、权限、模型可用性和真实对话分别验收。
