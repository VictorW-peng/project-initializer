# 容器开发与正式交付

## 开发容器

使用支持 env_file 的 required 和 format: raw 的 Docker Compose。在项目根运行 `.\scripts\setup.ps1 -Target compose` 或 `bash scripts/setup.sh --target compose`。检查用同样参数调用 check。容器按镜像内锁安装，不使用宿主安装收据。各服务准备自己的私有 `.env.local.compose.local`，一行一个 KEY=value，不展开变量、不加外层引号。仅填当前角色声明的运行字段。按需复用同角色的非地址配置。单次检查覆盖使用角色大写加 _CONTAINER_ 前缀，直接调用 Compose 前要把对应配置提供给目标服务。

显式提供容器可达的数据库、缓存、模型和 API 地址。容器内回环只指向自身。远程助手桥接需容器可达且证书链受信的 HTTPS AGENT_BRIDGE_BASE_URL，无法提供时改用本机原生回环。将芯境公钥按服务说明只读挂载，容器内使用挂载路径。根据模板说明只挂本服务的目标绑定目录，不挂整份宿主环境。

在项目根目录执行。先构建同版镜像。下列命令只选项目实际包含的服务。基础文件为 deploy/compose.dev.yaml，额外覆盖均在基础文件之后、compose.prepare.yaml 之前指定，构建、准备与启动使用相同的一组运行覆盖。

- 应用后端准备组件自己的 .runtime/targets 目录，绑定到 /app/.runtime/targets，允许镜像用户 10001 写入。默认 DATABASE_TARGET_FILE 为 .runtime/targets/local.json。Java 镜像运行 prepare，Python 镜像运行 sh scripts/container.sh /app/.venv prepare。
- 轻量应用直接使用 PostgreSQL。独立或桥接 Agent 默认使用 SQLite，跳过 Agent 的 prepare 和目标挂载。若改用 PostgreSQL，在所有命令中额外加 `-f deploy/compose.agent-postgres.yaml`。所有 PostgreSQL Agent 都要预先准备组件自己的 .startup 目录，绑定到 /service/backend/.startup，默认 DATABASE_TARGET_FILE 为 .startup/local.json。镜像运行 .venv/bin/python -m app.startup prepare local。
- 选用芯境时，设置 XJ_PUBLIC_KEY_HOST_FILE 为宿主验签公钥文件的绝对路径，在会话服务的容器配置中设 XJ_PUBLIC_KEY_FILE=/run/keys/xinjing.pem，额外加 `-f deploy/compose.xinjing.yaml`。该覆盖只读挂载这一份公钥，禁止挂整份私有目录。
- 由部署方按各服务约定核准专库归属和容器内实际路由。不要沿用未经核实的宿主回环记录。Agent 非回环须预先提供受控绑定，核对项目、环境、实例、专库、域，以及 approved_routes 的主机、端口、服务端地址、服务端端口与数据库 OID。首次登记可省略 database_id，由服务核实后补齐。显式目标文件须落在同一挂载内，使用其他路径时另行同步调整只读和读写挂载。

```sh
docker compose -f deploy/compose.dev.yaml build
docker compose -f deploy/compose.dev.yaml -f deploy/compose.prepare.yaml run --rm --no-deps backend
docker compose -f deploy/compose.dev.yaml -f deploy/compose.prepare.yaml run --rm --no-deps agent
docker compose -f deploy/compose.dev.yaml up -d
```

准备覆盖仅供前台 run --rm --no-deps 使用，禁止用于常驻 up，也不要用 run --volume 改写现有挂载。它按相同的容器目标替换挂载模式，让前台一次性进程可写。按需开通首管，任一准备失败立即停止，不执行后续命令。全部通过后再 up，不带准备覆盖。Web 只读挂载同一目录并独立重验。开发编排不用于生产。不要打印包含实际配置的完整渲染结果。

## 正式部署

正式基础编排 deploy/compose.yaml 固定 validate。由部署方在 deploy 目录按所选角色准备私有 .env.backend.production 和 .env.agent.production，分别只提供运行账号及运行配置。注入镜像地址、实际 HTTPS 网页来源与可信容器地址，按服务交付说明挂载只读目标文件和核验材料。模型须通过生产预检。不要把运行密钥加入镜像、前端、仓库或交付包。

- 独立变更先备份，确认起止版本、业务依赖、归属、创建角色、运行授权与锁影响。由 DBA 审核同版 SQL，使用授权的 db-migrate 完成变更，db-validate 复查真实结构、历史和授权，按需独立 admin-init。仅供审阅的 SQL 不能登记版本。
- 显式 auto 必须使用服务发布包提供的受控部署启动器。每次启动重新运行短时迁移任务，专属只读挂载 DATABASE_MIGRATION_CREDENTIAL_FILE，证明两连接同库，核验本次任务退出和一次性交接后释放临时输入。常驻单元和后续进程只收到运行配置，运行身份重新只读核验。禁止把迁移文件或 FIRST_ADMIN_FILE 放进上述环境文件、常驻挂载或前端。缺少支持的启动器、身份、目标证据或本次交接即停止，改走独立变更流程。
- 不能靠修改基础编排中的模式值代替启动器。持续 auto 每次都要独立凭据，撤除时切回 validate。失败时隔离流量，确认历史、备份及旧版兼容性后按受审方案回退，禁止补历史、自动降级、改库或切换空存储。Oracle 保留原 DBA 路径。
