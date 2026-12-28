"""Opt-in login wiring. Only inspect distributed public templates, never deployment files."""
import re

from .common import ENVIRONMENTS, read_json, read_text, resource, set_env, write_json, write_text

REQUIRED = ("XJ_PUBLIC_KEY_FILE", "XJ_KID", "XJ_AUDIENCE", "XJ_RESOURCE_CODE")
PRIVATE = (*REQUIRED, "XJ_BASE_ROLE_KEY", "XJ_LOCAL_MEMBER_IDS")
DEFAULTS = dict(AUTH_LOGIN_MODE="xinjing", XJ_ENTRY_ENABLED="true", XJ_FIRST_VISIT="pending")
KEYS = (*DEFAULTS, *PRIVATE)
RUNTIMES = {f"runtime-config/runtime-config.{env}.json": env for env in ENVIRONMENTS}
RUNTIMES["public/runtime-config.json"] = "local"
AUTH_KEYS = {"required", "loginPath", "loginMode", "localLoginEnabled"}
DEV_CONFIG = "runtime-config.dev.json"
DEV_MOUNT = f"./{DEV_CONFIG}:/app/dist/runtime-config.json:ro"


def owner(manifest):
    app = manifest["wiring"].get("application", {})
    return app["session_owner"] if app.get("login_mode") == "xinjing" else None


def compose(manifest, role, *, root=False):
    if owner(manifest) != role:
        return ""
    if root and "startup" in manifest:
        return '      AUTH_LOGIN_MODE: "xinjing"\n      XJ_ENTRY_ENABLED: "true"\n'
    settings = {"AUTH_LOGIN_MODE": "xinjing"}
    for key in KEYS[1:]:
        settings[key] = "${" + key + ":-" + DEFAULTS.get(key, "") + "}"
    return "".join(f'      {key}: "{value}"\n' for key, value in settings.items())


def script(manifest, section, extension):
    role = owner(manifest)
    if not role:
        return ""

    def names(keys):
        return ", ".join(map(repr, keys)) if extension == "ps1" else " ".join(keys)

    text = read_text(resource(f"templates/scripts/login-{section}.{extension}"))
    return text.replace("@OWNER@", role).replace("@REQUIRED@", names(REQUIRED)).rstrip() + "\n"


def notes(manifest):
    role = owner(manifest)
    if not role:
        return ""
    entry = manifest["project"]["public_path"] + "api/xinjing/entry"
    return f"""
## 芯境接入待部署核验

- `{entry}` 由 `{role}` 核验。使用根 scripts/dev 或 deploy/compose，向会话服务注入
  `{', '.join(REQUIRED)}`。容器通过部署覆盖文件把验签公钥只读挂载到 XJ_PUBLIC_KEY_FILE
  指向的容器路径。不得提交文件或把请求参数写入日志。轻量 .env.example 保持原始关闭示例。
- deploy/compose.dev.yaml 只读挂载 {DEV_CONFIG}，保留 production 构建和空默认权限，
  仅为 local 会话服务显示本地登录。生产编排不使用这个文件。
- AUTH_LOGIN_MODE=xinjing。XJ_ENTRY_ENABLED 默认 true，缺配置服务应拒启。显式 false
  仅关首跳，不解除本地限制。XJ_FIRST_VISIT 默认 pending。按需配置 prelinked，
  或 base_role 与 XJ_BASE_ROLE_KEY，限有效非管理角色。
- 先核对首管通道。local 保留本地登录。test、production 的 XJ_LOCAL_MEMBER_IDS 默认空。
  若指定有本地口令的首管，在部署时同步开启对应网页 auth.localLoginEnabled，
  否则先完成首管预关联。名单只在服务端，网页和 Bearer 均由服务端限制。
- 待授权后由成员管理员独立核实主体、开通或关联，再从芯境进入。不要保存手工输入。
  保留基础应用导出，另用 Java 的 xinjing.json 或 Python/轻量的 --scope xinjing 导出，
  显式设置 XINJING_OPENAPI_SOURCE 后在前端执行 npm run api:check -- --xinjing。
"""


def _public_env(path, *, example=False, selected=False):
    body = read_text(path)
    expected = DEFAULTS if selected else {"AUTH_LOGIN_MODE": "local", "XJ_ENTRY_ENABLED": "false",
                                          "XJ_FIRST_VISIT": "pending"}
    for key in KEYS:
        values = re.findall(rf"(?m)^{key}=(.*)$", body)
        if values != [expected.get(key, "")] and not (example and key != "AUTH_LOGIN_MODE" and values == [""]):
            raise ValueError(f"{path} 缺少或不符合公开默认值 {key}")


def _runtime(path, mode, local):
    data = read_json(path)
    auth = data.get("auth")
    if (not isinstance(auth, dict) or set(auth) != AUTH_KEYS or auth["required"] is not True
            or auth["loginPath"] != "/login" or auth["loginMode"] != mode or auth["localLoginEnabled"] is not local
            or data.get("platform", {}).get("embedMode") != "standalone"
            or re.search(r'"(?:xj_|xinjing|publicKeyFile|localMemberIds|xjToken)[^"]*"\s*:', read_text(path), re.I)):
        raise ValueError(f"{path} 公开 auth 配置与登录方式或环境不一致")
    return data


def _test_login_modes(front):
    # The original browser suite explicitly tests local login. Page-level
    # Xinjing cases override this context fixture. Also exercise the real config.
    mock = front / "tests/e2e/mock-auth-backend.ts"
    marker = "  const roles: Role[] = ["
    body = read_text(mock)
    if body.count(marker) != 1:
        raise ValueError(f"{mock} 无法确定本地登录测试夹具")
    write_text(mock, body.replace(marker, """  await page.context().route('**/runtime-config.json', async (route) => {
    const response = await route.fetch();
    const config = await response.json();
    await route.fulfill({
      response,
      json: { ...config, auth: { ...config.auth, loginMode: 'local', localLoginEnabled: true } },
    });
  });
""" + marker))
    spec = front / "tests/e2e/xinjing.spec.ts"
    scenario = read_text(resource("templates/frontend/selected-login.e2e.ts"))
    write_text(spec, read_text(spec) + "\n" + scenario)


def _dev_config(front):
    # Nginx requires a production build and refuses any default permissions.
    # Keep that exact public contract, showing only the local login affordance.
    path = front / "runtime-config/runtime-config.production.json"
    data = _runtime(path, "xinjing", False)
    if data["app"].get("env") != "production" or data.get("permissions", {}).get("localDefaults") != []:
        raise ValueError(f"{path} 镜像要求 production 和空的默认权限")
    data["auth"]["localLoginEnabled"] = True
    return data


def configure(root, manifest):
    role = owner(manifest)
    if not role:
        return
    parts = manifest["components"]
    front, server = (root / parts[key]["dir"] for key in ("frontend", role))
    for name, env in RUNTIMES.items():
        path = front / name
        data = _runtime(path, "local", True)
        data["auth"].update(loginMode="xinjing", localLoginEnabled=env == "local")
        write_json(path, data)
    write_json(root / "deploy" / DEV_CONFIG, _dev_config(front))
    _test_login_modes(front)
    if role == "agent":
        # Agent's read_example rejects enabled defaults. Inject only at launch.
        _public_env(server / ".env.example", example=True)
        return
    for env in ENVIRONMENTS:
        path = server / f".env.{env}"
        _public_env(path)
        set_env(path, DEFAULTS)
    path = server / "compose.yaml"
    body = read_text(path)
    for row in compose(manifest, role).splitlines():
        key = row.strip().split(":")[0]
        # Only replace the two published forms, never absorb literal deployment inputs.
        default = {"AUTH_LOGIN_MODE": "local", "XJ_ENTRY_ENABLED": "false", "XJ_FIRST_VISIT": "pending"}
        slot = "${" + key + ":-" + default.get(key, "") + "}"
        body, count = re.subn(rf"(?m)^      {key}:(?: {re.escape(slot)})?$", lambda _: row, body)
        if count != 1:
            raise ValueError(f"{path} 缺少或重复 {key}")
    write_text(path, body)


def _require(directory, name, *markers):
    path = directory / name
    text = read_text(path) if path.is_file() else ""
    if not text.strip() or not all(marker in text for marker in markers):
        raise ValueError(f"{path} 缺少芯境接入声明或实现")
    return text


def _check_server(server, template):
    if template == "java-backend":
        base = "app-server/src/main/java/com/app/web/controller/"
        _require(server, "app-server/src/main/java/com/app/web/core/config/SwaggerConfig.java", 'group("xinjing")')
        _require(server, "app-common/src/main/java/com/app/common/config/XinjingSettings.java")
        _require(server, base + "auth/XinjingEntryController.java", '"/xinjing/entry"', "xinjingEntry(")
        _require(server, base + "admin/XinjingIdentityController.java", "xinjingIdentities(", "linkXinjingIdentity(")
        _require(server, "app-server/src/main/resources/application.yml", *KEYS)
        _require(server, "app-core/src/main/java/com/app/core/web/service/XinjingTicketVerifier.java")
        _require(server, "docs/database/postgresql-xinjing.template.sql")
    else:
        if template == "agent":
            base = "app/business/light/"
            _require(server, "app/framework/config/environment.py", *KEYS)
            _require(server, base + "settings.py", *KEYS)
            _require(server, base + "api.py", "    if settings.xinjing is not None:\n"
                     "        router.include_router(build_xinjing_router(settings))")
            _require(server, base + "__init__.py", "from .xinjing import verify_xinjing_admin")
            _require(server, base + "xinjing.py", "async def verify_xinjing_admin(")
            _require(server, "app/business/agent.py", "    async def verify_admin(transaction):\n"
                     "        await light.verify_admin(transaction)\n"
                     '        if getattr(settings, "xinjing", None) is not None:\n'
                     "            await light.verify_xinjing_admin(transaction, settings)",
                     "\n    return bound, light.build_router(settings), verify_admin\n")
            _require(server, "app/bootstrap.py", "business, application_router, verify_admin = bind_application(",
                     "await verify_admin(app.state.business_transaction)")
            _require(server, base + "db/v2.py")
            _require(server, base + "db/versions/0002_xinjing.py")
            _require(server, "scripts/export_application.py", "--scope", "build_xinjing_router")
            api = base + "api.py"
        else:
            base = "src/app/system/"
            _require(server, "src/app/core/config.py", *(k.lower() for k in KEYS))
            _require(server, "src/app/bootstrap/init_app.py", "include_router(xinjing_router")
            _require(server, "scripts/export_openapi.py", "--scope", "xinjing")
            for database in ("oracle", "postgresql"):
                _require(server, f"docs/database/xinjing-{database}.sql")
            api = "src/app/api/xinjing.py"
        _require(server, api, '"/xinjing/entry"', "xinjingEntry", "xinjingIdentities", "linkXinjingIdentity")
        for file in ("xinjing.py", "xinjing_ticket.py", "xinjing_schemas.py"):
            _require(server, base + file)


def _check_front(front):
    _require(front, "src/shared/config/runtime-config-schema.ts", "loginMode", "localLoginEnabled")
    _require(front, "src/bootstrap/create-app-runtime.ts", "loginMode", "localLoginEnabled")
    _require(front, "src/base/auth/browser-session.ts", "xinjing")
    _require(front, "src/modules/members/MembersPage.tsx", "loginMode")
    _require(front, "src/modules/members/IdentityForm.tsx", "pending_id", "expected_sub")
    _require(front, "src/modules/members/model/xinjing.ts", "pending_id", "expected_sub")
    _require(front, "src/base/auth/login-page/LoginPage.tsx", "loginMode")
    _require(front, "src/modules/members/api/xinjing.ts", "/admin/xinjing/identities")
    _require(front, "src/generated/xinjing/index.ts")
    types = _require(front, "src/generated/xinjing/types.gen.ts", "expected_sub", "pending_id")
    _require(front, "scripts/sync-openapi.mjs", "XINJING_OPENAPI_SOURCE", "--xinjing")
    base = read_json(front / "openapi/openapi.json").get("paths", {})
    operations = [op["operationId"] for methods in base.values() for op in methods.values()
                  if isinstance(op, dict) and "operationId" in op]
    if (len(operations) != 14 or len(set(operations)) != 14
            or not {"login", "logout", "me", "changePassword"} <= set(operations)
            or any("xinjing" in path for path in base)):
        raise ValueError("openapi/openapi.json 应保留独立的 14 项应用操作及四项认证")
    paths = read_json(front / "openapi/xinjing.json").get("paths", {})
    route = "/admin/xinjing/identities"
    expected = {"get": "xinjingIdentities", "post": "linkXinjingIdentity"}
    if (set(paths) != {route} or {k: v["operationId"] for k, v in paths[route].items()} != expected
            or "/xinjing/entry" in types):
        raise ValueError("openapi/xinjing.json 与网页管理接口不一致")
    _require(front, "vite.config.ts", "base + 'api/xinjing/entry'", "path: '/api/xinjing/entry' + query",
             "forwardEntry(request, response, base, target, config.auth.loginMode === 'xinjing')",
             "runtimeConfigPlugin(environment, paths.base, apiProxyTarget)")
    _require(front, "deploy/nginx/start.sh", "XJ_GATE='return 404;'", '.auth.loginMode == "xinjing"')
    name = "deploy/nginx/site.conf.template"
    anchor = "location = ${BASE}api/xinjing/entry {"
    body = _require(front, name, anchor)
    block = body.partition(anchor)[2].partition("\n        }")[0]
    if (body.count(anchor) != 1 or block.count("proxy_pass") != 1 or "try_files" in block
            or not all(x in block for x in ("${XJ_GATE}", "error_log /dev/null;", "Cache-Control no-store",
                                            'proxy_set_header Referer "";', 'proxy_set_header X-Agent-Service-Token "";',
                                            "proxy_pass ${API_PROXY_TARGET}/api/xinjing/entry;"))):
        raise ValueError(f"{name} 芯境首跳应直接转发给会话服务")


def inspect(root, manifest, report):
    app = manifest["wiring"].get("application")
    if not app:
        return
    parts = manifest["components"]
    role = app["session_owner"]
    front, server = (root / parts[key]["dir"] for key in ("frontend", role))
    enabled = bool(owner(manifest))
    for name, env in RUNTIMES.items():
        path = front / name
        if enabled:
            _runtime(path, "xinjing", env == "local")
        elif path.is_file() and read_json(path).get("auth", {}).get("loginMode", "local") != "local":
            report.errors.append(f"{path} 未选择芯境登录")
    names = ["example"] if role == "agent" else ENVIRONMENTS
    for env in names:
        path = server / f".env.{env}"
        if enabled:
            _public_env(path, example=role == "agent", selected=role != "agent")
        elif path.is_file() and re.search(r"(?m)^(AUTH_LOGIN_MODE=xinjing|XJ_ENTRY_ENABLED=true)$", read_text(path)):
            report.errors.append(f"{path} 未选择芯境登录")
    if not enabled:
        return
    for env in ENVIRONMENTS:
        path = front / f".env.{env}"
        if re.search(r"(?mi)^\s*(?:export\s+)?(?:VITE_)?(?:AUTH_LOGIN_MODE|XJ_\w+)\s*=", read_text(path)):
            report.errors.append(f"{path} 网页不得包含服务端芯境配置")
    if role == "backend" and "agent" in parts:
        path = root / parts["agent"]["dir"] / ".env.example"
        if re.search(r"(?m)^(?:AUTH_LOGIN_MODE|XJ_\w+)=", read_text(path)):
            _public_env(path, example=True)
    _check_server(server, parts[role]["template"])
    _check_front(front)
    if role == "backend":
        _require(server, "compose.yaml", *compose(manifest, role).splitlines())
    if read_json(root / "deploy" / DEV_CONFIG) != _dev_config(front):
        report.errors.append(f"deploy/{DEV_CONFIG} 开发容器仅应打开本地登录展示")
    for name in ("compose.yaml", "compose.dev.yaml"):
        body = read_text(root / "deploy" / name)
        blocks = dict(re.findall(r"(?m)^  (\w+):\n((?:    .*\n?)*)", body))
        web = blocks.get("frontend", "")
        dev = name == "compose.dev.yaml"
        env_key = "APP__ENV" if parts[role]["template"] == "python-backend" else "APP_ENV"
        expected_env = "local" if dev else "production"
        if f"      {env_key}: {expected_env}\n" not in blocks.get(role, ""):
            report.errors.append(f"deploy/{name} 会话服务的 {env_key} 应为 {expected_env}")
        if ("      APP_ENV: production\n" not in web or body.count("/app/dist/runtime-config.json") != int(dev)
                or (dev and f'      - "{DEV_MOUNT}"\n' not in web)):
            report.errors.append(f"deploy/{name} 仅开发网页容器应只读挂载 {DEV_CONFIG}")
        declarations = re.findall(r"(?m)^ +(?:- )?(?:AUTH_LOGIN_MODE|XJ_\w+)[:=].*$", body)
        expected = compose(manifest, role, root=True)
        if expected not in blocks.get(role, "") or len(declarations) != len(expected.splitlines()):
            report.errors.append(f"deploy/{name} 芯境配置仅应交给 {role}")
    for ext in ("ps1", "sh"):
        _require(root, f"scripts/dev.{ext}", *(script(manifest, action, ext) for action in ("check", "start")))
    report.warnings.append(f"{role} 芯境部署待核验 {', '.join(REQUIRED)}，请确认首管通道及 XJ_LOCAL_MEMBER_IDS")
