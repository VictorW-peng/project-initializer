# 容器开发与正式交付

## 开发容器

使用支持 env_file 的 required 和 format: raw 的 Docker Compose。在项目根运行 `.\scripts\setup.ps1 -Target compose` 或 `bash scripts/setup.sh --target compose`。检查用同样参数调用 check。容器按镜像内锁安装，不使用宿主安装收据。各服务准备自己的私有 `.env.local.compose.local`，一行一个 KEY=value，不展开变量、不加外层引号。仅填当前角色声明的运行字段。按需复用同角色的非地址配置。单次检查覆盖使用角色大写加 _CONTAINER_ 前缀，直接调用 Compose 前要把对应配置提供给目标服务。

显式提供容器可达的数据库、缓存、模型和 API 地址。容器内回环只指向自身。远程助手桥接需容器可达且证书链受信的 HTTPS AGENT_BRIDGE_BASE_URL，无法提供时改用本机原生回环。将芯境公钥按服务说明只读挂载，容器内使用挂载路径。根据模板说明只挂本服务的目标绑定目录，不挂整份宿主环境。

使用 deploy/compose.dev.yaml 构建本地镜像。按服务指南从同版镜像依次执行所有选中数据库服务的前台 prepare，首次确认目标和开通首管。全部通过后再 up。运行服务独立重验。开发编排不用于生产。不要打印包含实际配置的完整渲染结果。

## 正式部署

正式基础编排 deploy/compose.yaml 固定 validate。由部署方在 deploy 目录按所选角色准备私有 .env.backend.production 和 .env.agent.production，分别只提供运行账号及运行配置。注入镜像地址、实际 HTTPS 网页来源与可信容器地址，按服务交付说明挂载只读目标文件和核验材料。模型须通过生产预检。不要把运行密钥加入镜像、前端、仓库或交付包。

- 独立变更先备份，确认起止版本、业务依赖、归属、创建角色、运行授权与锁影响。由 DBA 审核同版 SQL，使用授权的 db-migrate 完成变更，db-validate 复查真实结构、历史和授权，按需独立 admin-init。仅供审阅的 SQL 不能登记版本。
- 显式 auto 必须使用服务发布包提供的受控部署启动器。每次启动重新运行短时迁移任务，专属只读挂载 DATABASE_MIGRATION_CREDENTIAL_FILE，证明两连接同库，核验本次任务退出和一次性交接后释放临时输入。常驻单元和后续进程只收到运行配置，运行身份重新只读核验。禁止把迁移文件或 FIRST_ADMIN_FILE 放进上述环境文件、常驻挂载或前端。缺少支持的启动器、身份、目标证据或本次交接即停止，改走独立变更流程。
- 不能靠修改基础编排中的模式值代替启动器。持续 auto 每次都要独立凭据，撤除时切回 validate。失败时隔离流量，确认历史、备份及旧版兼容性后按受审方案回退，禁止补历史、自动降级、改库或切换空存储。Oracle 保留原 DBA 路径。
