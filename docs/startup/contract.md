# startup.json v2 模板接口

六模板各交付独立副本。[完整声明示例](startup.example.json)、[数据库与一次性输入条目](inputs.example.json)、[约束](startup.schema.json)、[派生表](derive.json)、[环境文件用例](env.cases.json)。[反例](invalid.cases.json) 在完整示例上按 path 替换 value，须全部拒绝。短动作沿用 [v1](result.schema.json)。生成时读取组件根声明，禁止任意表达式和脚本。

## 输入表

沿用 v1 的 template、profile、tools、actions、database、upgrade。identity 仅用于既有公开非环境文件锚点，推荐空数组。受管配置身份改为 inputs 内的 derive，按派生表逐键对应。装配时将项目化安全默认写入声明的 defaults，保留 derive 供私有同步识别。模板独立运行可声明模板自己的安全默认。框架 inputs 与必填数组 business_inputs 同构，全局键名唯一。业务扩展不接管框架身份。

| 适用模板 | 必需框架输入及装配规则 |
| --- | --- |
| 全部 | PROJECT_ID、APP_NAME、SERVER_HOST、SERVER_PORT。名称为项目标识加角色，端口按清单，非生产就绪头服务名取模板 ID |
| React | PUBLIC_PATH、API_PROXY_TARGET、AGENT_PROXY_TARGET。代理仅开发联调，后者可选。构建公开路径从跟踪的声明读取。禁止数据库和秘密 |
| Java/Python 应用和 Agent | inputs.example.json 前九项，按真实支持的 storage 条件调整。PostgreSQL 的七个连接字段共享，DATABASE_TARGET_FILE 为组件内 .startup/targets/<环境>.json，DATABASE_MIGRATION_MODE 为 local auto、test/production validate。DATABASE_HOST 仅本地建议 127.0.0.1。DATABASE_TYPE 派生 database_type，默认 postgresql，Python 可明确 oracle，独立单进程 Agent 可明确 sqlite。DATABASE_USERNAME 默认留待 Infra 提供，允许派生 database_user 作建议，不能当作实际授权。三个 PostgreSQL 端 DATABASE_SSL_MODE 均支持 disable、prefer、require、verify-ca、verify-full，证书验证需 DATABASE_SSL_ROOT_CERT。Oracle 与 SQLite 分支须显式选择 |
| 登录负责方 | AUTH_LOGIN_MODE、AUTH_WEB_ORIGINS、AUTH_COOKIE_PATH、FIRST_ADMIN_FILE，芯境和其他认证项按实际使用声明。来源用逗号分隔，Cookie 路径为公开路径加 api。Java 另有 TOKEN_SECRET 和 CACHE_TYPE，local database |
| 应用桥接 | AGENT_BRIDGE_ENABLED、AGENT_BRIDGE_APP_ID、AGENT_BRIDGE_TOKEN，后两项 when.bridge 为 ["true"] |
| Agent | AGENT_ID、AGENT_LIGHT_ENABLED、AGENT_API_PREFIX、AGENT_AUTH_MODE、AGENT_BRIDGE_ENABLED、AGENT_BRIDGE_BASE_URL、AGENT_BRIDGE_COOKIE_NAME、AGENT_BRIDGE_TOKEN。桥接后三项按 bridge 条件。轻量登录按 light 条件。OPENAI_BASE_URL、OPENAI_API_KEY、OPENAI_MODEL 用 deferred，生产阻塞 |

- 每条必填 key、kind、sensitive、scope、when、required、sources、purpose、remedy、defaults、empty_allowed。可选中文 group、choices、placeholders、generate、derive、renamed_from。必填级别 blocking、deferred、optional。when 各条件间取交集，每项字符串列表内取并集，空对象总适用。沿用 v1 条件名。
- sources 必含 native、compose、deployment，普通均为 ["process","environment_private"]，后者是当前组件当前环境文件，部署时为显式提供的外部文件。未指定文件的生产部署只取注入和声明安全默认。FIRST_ADMIN_FILE 唯一使用 first_admin，三端均为 ["admin_tty","admin_file"]，仅 admin-init 读取。严禁将一次性输入、APP_ENV 或旧迁移凭据声明为环境配置。
- defaults 必为对象，键限 local、test、production，值为字符串。无默认时用 {}。敏感项不得含默认，generate 仅 TOKEN_SECRET=token、AGENT_BRIDGE_TOKEN=bridge，本地生成。runtime 不授权浏览器读取，public 仅限批准的非敏感公开项。禁止从 local 自动继承。renamed_from 是单个旧键名，禁止链、复用、占用现有键。新旧并存时保留并报冲突。
- 项目标识 quality-hub 对应助手及桥接应用标识 quality-hub-agent。库名建议 quality_hub_local、quality_hub_test、quality_hub_prod。桥接 Cookie 名 app_session_quality-hub-backend_local 随环境变化。开发文件内的回环地址仅在开发 Compose 需要时转换，进程覆盖优先。非回环桥接须受信 HTTPS。

## 加载与样例

命令与进程 APP_ENV 必须一致且非空，严格小写 local、test、production。开发缺省 local。APP_ENV_FILE 仅由进程按组件指定，显式指定不可读即报错，不跨服务投递。拒绝文件中出现 APP_ENV 或 APP_ENV_FILE。按进程、当前文件、声明 defaults 的顺序，按存在性取值。UTF-8 无 BOM，LF 或 CRLF，忽略空行和独立注释，按首个等号分割，键和值去外围空格和制表符。键为大写英文开头的大写字母、数字或下划线。值以单双引号开头时必须匹配末尾同类引号，仅去外层。保留内部空格和特殊字符，不展开或执行。重复键、NUL、孤立 CR、未闭合引号、多行值报错，不回显原行。

固定默认写 KEY=value。未指定或待派生写 # KEY=，必填待补由工具另记，用户显式 KEY= 不回退，empty_allowed 为 true 才合法。按组合生成中文分组和 purpose，样例只使用可公开的本地默认。凭据、首管、真实绑定和本机记录不进入跟踪、镜像或发布包。
