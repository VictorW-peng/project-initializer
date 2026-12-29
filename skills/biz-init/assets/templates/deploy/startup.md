# 容器与部署

开发时从项目根使用 Docker Compose v2。React、Java 和 Python 应用在开发编排中构建 development 阶段。React 使用 Vite 加载 local 的公开运行配置，生产仍部署 Nginx 镜像。设置 COMPOSE_DISABLE_ENV_FILE=1，禁止隐式加载裸 .env。组件各自加载只读挂载的 .env.local，Compose 不解析内容。宿主机显式注入优先，包括空值。仅开发文件中的数据库回环地址可转换为 host.docker.internal，内网和远端不变，容器路由仍须单独核准。桥接时给 Agent 提供容器可达、证书链受信的 HTTPS AGENT_BRIDGE_BASE_URL，可放在 Agent 自己的 .env.local，或在生产用 AGENT_ENV_FILE 加 -f deploy/compose.agent.file.yaml 指定。进程未传值时，Compose 保留文件选择权，Agent 校验最终地址。缺地址或无法提供受信 HTTPS 时，请配置后再启动或改用本机原生启动。

先执行 dev update，按需准备各服务 .startup/targets 目录。仅前台准备时允许容器账号写入，常驻只读。以下示意仅适用于同时包含后端与 PostgreSQL Agent 的组合。仅运行项目中实际需要的命令，无数据库则直接启动。选择芯境时提供 XJ_PUBLIC_KEY_HOST_FILE，并在准备和启动命令中均加入 -f deploy/compose.xinjing.yaml。证书验证另按服务只读挂载根证书并指定 DATABASE_SSL_ROOT_CERT。

```sh
export COMPOSE_DISABLE_ENV_FILE=1
docker compose -f deploy/compose.dev.yaml build
docker compose -f deploy/compose.dev.yaml -f deploy/compose.prepare.yaml run --rm --no-deps backend
docker compose -f deploy/compose.dev.yaml -f deploy/compose.prepare.yaml run --rm --no-deps agent
docker compose -f deploy/compose.dev.yaml up -d
```

前台检查项目、环境、实测地址、端口、库名及 OID，与 Infra 分配不符就取消。生产及非交互预置独立受控目标文件。未绑定前确认目录可原子写回，失败停止。已绑定后不再写目标。仅会话服务开通首管，隐藏输入或使用受控一次性 FIRST_ADMIN_FILE，禁止传入常驻容器。不要打印含实际配置的渲染结果。

正式编排使用 deploy/compose.yaml。每个角色设置对应的大写角色名加 _IMAGE。透传必要运行变量，也可按服务增加独立覆盖，例如设置 BACKEND_ENV_FILE 并加 -f deploy/compose.backend.file.yaml。其他外部输入使用受控编排覆盖。配置按组件隔离，不把私有文件打进镜像。实际目标目录及验签材料须单独交付。生产模型、授权和认证须完整核验。独立 Agent 选 SQLite 仅限本机单进程，正式部署须用 PostgreSQL 专库。

每个环境一个应用账号。账号能管理应用对象，schema 不提供账号隔离。测试、生产默认 validate，只校验软件状态，仍需限制账号的管理范围。独立变更前备份，核对版本、权限及依赖，使用服务 db-migrate 明确执行，再用 db-validate 复核。明确启用 auto 后，已绑定服务每次冷启动持锁准备。未绑定须先按服务部署指南执行可写准备。失败保留现场，不补授权、清库、回写历史或降级。Oracle 依照 DBA 流程。
