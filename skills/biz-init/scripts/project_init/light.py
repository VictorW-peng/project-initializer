"""The shared-port React host is selected by the application contract, never by port."""
import ast
import json
import re

from .common import check_path, read_text

VITE = "vite.config.ts"
START = "deploy/nginx/start.sh"
SITE = "deploy/nginx/site.conf.template"
PROXY_TEST = "tests/contract/proxy-declarations.test.mjs"
TOOLS_TEST = "tests/tool-config.test.mjs"
DEPLOY_TEST = "tests/deployment-proxy.test.mjs"
PROXY_FILES = (VITE, START, SITE, "compose.yaml", PROXY_TEST, TOOLS_TEST, DEPLOY_TEST)
STARTUP = "tests/integration/app-startup.test.tsx"
LOCAL_APP = "tests/integration/local-app.test.tsx"
APP_SPEC = "tests/e2e/app.spec.ts"
MOCK = "tests/e2e/mock-auth-backend.ts"
HOME_TESTS = (STARTUP, LOCAL_APP, APP_SPEC, MOCK)
HOME_IMPORT = "import home from '../../modules/agent/home';"
HOME_FILES = ("home.ts", "AgentHome.tsx", "HomeConversation.tsx")
SHARED_REWRITE = "rewriteAgentPath(url, paths.base, 'shared')"
SAME_TARGET = "if (!apiProxyTarget || apiProxyTarget !== agentProxyTarget)"
NGINX_GUARD = '[ "$API_PROXY_TARGET" = "$AGENT_PROXY_TARGET" ] || fail \'Light application requires one upstream.\''


def chat_home(manifest):
    return manifest["wiring"].get("application", {}).get("entry") == "chat"


def check_home_baseline(host, source, project_name):
    # A conversation-first project must not silently hide an existing business home.
    for name in ("src/modules/home/manifest.ts", "src/modules/home/HomePage.tsx", *HOME_TESTS):
        current = host / name
        expected = source / "react-frontend-template" / name
        check_path(current)
        check_path(expected)
        baseline = read_text(expected) if expected.is_file() else None
        if name == APP_SPEC and baseline:
            baseline = baseline.replace("'React Frontend Template'", json.dumps(project_name, ensure_ascii=False))
        if not current.is_file() or read_text(current) != baseline:
            raise ValueError(f"{current} 已定制，建议保留业务首屏并选择侧栏")


def proxy_edits(frontend, port):
    """Only patch the reviewed slots. Refuse partial or customized declarations."""
    edits = {name: read_text(frontend / name) for name in PROXY_FILES}

    def swap(name, old, new):
        if edits[name].count(old) != 1:
            raise ValueError(f"{frontend / name} 轻量代理接线位置不匹配，请核对来源或手工合并")
        edits[name] = edits[name].replace(old, new)

    swap(VITE, "const apiProxyTarget = values.API_PROXY_TARGET ?? 'http://127.0.0.1:15011';",
         "const apiProxyTarget = values.API_PROXY_TARGET;")
    binding = "const agentProxyTarget = values.AGENT_PROXY_TARGET;"
    swap(VITE, binding, f"{binding}\n  {SAME_TARGET} {{\n    throw new Error('Light application requires one upstream.');\n  }}")
    swap(VITE, "rewriteAgentPath(url, paths.base)", SHARED_REWRITE)
    swap(VITE, "rewriteApiPath(url, paths.base)", "url.slice(paths.base.length - 1)")
    imports = ("allowProxyPath", "deploymentPaths", "rewriteAgentPath", "rewriteApiPath")
    suffix = "} from './src/shared/config/deployment-paths';"
    inline = "import { " + ", ".join(imports) + " " + suffix
    multiline = "import {\n  " + ",\n  ".join(imports) + ",\n" + suffix
    if inline in edits[VITE].splitlines():
        swap(VITE, inline, inline.replace(", rewriteApiPath", ""))
    elif "\n" + multiline + "\n" in "\n" + edits[VITE] + "\n":
        swap(VITE, multiline, multiline.replace("  rewriteApiPath,\n", ""))
    else:
        raise ValueError(f"{frontend / VITE} 未知的轻量代理导入，请手工合并")
    for name in ("health", "metrics"):
        swap(VITE, "  proxy['/" + name + "'] = { target: apiProxyTarget };\n", "")

    # Keep the component's file parser and explicit empty-value semantics. Check
    # the resolved values before Nginx interpolation, never in the host shell.
    assignment = """AGENT_PROXY_TARGET=$(printf %s "$settings" | jq -r '.AGENT_PROXY_TARGET // ""')"""
    swap(START, assignment, assignment + "\n" + NGINX_GUARD)
    swap(START, "proxy_pass ${AGENT_PROXY_TARGET}/api/;", "proxy_pass ${AGENT_PROXY_TARGET}/api/agent/;")
    for modifier, suffix in (("=", ""), ("^~", "/")):
        swap(SITE, "        location " + modifier + " ${BASE}api/health" + suffix +
             " { proxy_pass ${API_PROXY_TARGET}/health" + suffix + "; }\n", "")
    upstream = f"http://host.docker.internal:{port}"
    swap("compose.yaml", "${API_PROXY_TARGET:-http://host.docker.internal:15011}", "${API_PROXY_TARGET:-" + upstream + "}")
    swap("compose.yaml", "${AGENT_PROXY_TARGET:-}", "${AGENT_PROXY_TARGET:-" + upstream + "}")

    # Preserve the original header, ordering, private route and stream assertions.
    swap(PROXY_TEST, "process.env.AGENT_PROXY_TARGET = 'http://127.0.0.1:2';",
         "process.env.AGENT_PROXY_TARGET = process.env.API_PROXY_TARGET;")
    swap(PROXY_TEST, "chat ? '/api/events?cursor=12'", "chat ? '/api/agent/events?cursor=12'")
    swap(PROXY_TEST, r"AGENT_PROXY_TARGET\}\/api\//,", r"AGENT_PROXY_TARGET\}\/api\/agent\//,")
    swap(TOOLS_TEST, r"""values\.API_PROXY_TARGET\s*\?\?\s*['"]http:\/\/127\.0\.0\.1:15011['"]""",
         r"values\.API_PROXY_TARGET;[\s\S]+apiProxyTarget !== agentProxyTarget")
    swap(DEPLOY_TEST, "API_PROXY_TARGET: process.env.API_PROXY_TARGET };",
         "API_PROXY_TARGET: process.env.API_PROXY_TARGET, AGENT_PROXY_TARGET: process.env.AGENT_PROXY_TARGET };")
    swap(DEPLOY_TEST, "  process.env.API_PROXY_TARGET = `http://127.0.0.1:${upstream.address().port}`;",
         "  process.env.API_PROXY_TARGET = `http://127.0.0.1:${upstream.address().port}`;\n"
         "  process.env.AGENT_PROXY_TARGET = process.env.API_PROXY_TARGET;")
    swap(DEPLOY_TEST, "${api}/health/liveness`)).json()).url, '/health/liveness'",
         "${api}/agent/health`)).json()).url, '/api/agent/health'")
    return edits


def _application_operations(text):
    fixed = {"login", "logout", "me", "changePassword", "members", "roleOptions", "createMember",
             "setRoles", "setStatus", "roles", "permissions", "createRole", "setPermissions"}
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return False
    router = next((node for node in tree.body if isinstance(node, ast.FunctionDef)
                   and node.name == "build_router"), None)
    if not router:
        return False
    operations = [kw.value for node in ast.walk(router) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                  for call in node.decorator_list if isinstance(call, ast.Call)
                  for kw in call.keywords if kw.arg == "operation_id"]
    names = [node.value for node in operations if isinstance(node, ast.Constant) and isinstance(node.value, str)]
    dynamic = any(ast.unparse(node) == "query.name" for node in operations)
    guarded = any(isinstance(node, ast.If) and "query.name in management.PERMISSION" in ast.unparse(node.test)
                  and "query.name in {" in ast.unparse(node.test) and any(isinstance(s, ast.Raise) for s in node.body)
                  for node in ast.walk(router))
    return len(names) == len(fixed) and set(names) == fixed and len(operations) == len(fixed) + 1 and dynamic and guarded


def check_service(backend, errors, *, startup=False):
    markers = {
        "app/bootstrap.py": ("bind_application(", 'include_router(application_router, prefix="/api")'),
        "app/business/agent.py": ("light.LocalClient(", "light.build_router(", "light.verify_admin", "build_access("),
        "app/business/light/settings.py": ("AGENT_ID", "AGENT_LIGHT_ENABLED", "AGENT_AUTH_MODE", "AGENT_BRIDGE_ENABLED",
                                           "AGENT_API_PREFIX", "AUTH_WEB_ORIGINS", "AUTH_COOKIE_PATH"),
        "app/business/light/__init__.py": ("from .client import LocalClient", "from .db import schema", "build_router"),
        "app/business/light/db/__init__.py": ("schema = BusinessSchema(",),
        "app/business/light/security.py": ("def verify_password(", "def token_hash("),
        "app/business/light/client.py": ("class LocalClient",),
        "app/business/light/api.py": ("def build_router(",),
        "app/business/light/service.py": ("def verify_admin(",),
        "scripts/export_application.py": ("application_schema(", "build_router(", "--output"),
        "app/business/light/README.md": ("light_app",),
    }
    if startup:
        markers.update({
            "app/bootstrap_admin.py": ("from .startup import main", '"admin-init"'),
            "app/business/light/bootstrap_admin.py": ("def state(", "def validate(", "def create("),
            "app/business/light/db/versions/0003_reserve_member_id.py": ('revision = "light_0003"', "def upgrade("),
            "app/business/light_extensions.py": ("BusinessQuery(",),
        })
        markers["app/business/agent.py"] += ("light_extensions import", "query=")
    else:
        markers["app/business/light/db/initialize_admin.sql"] = ("light_app",)
    for name, required in markers.items():
        path = backend / name
        text = read_text(path) if path.is_file() else ""
        if not all(marker in text for marker in required):
            errors.append(f"{path} 缺少轻量身份、业务路由、部署资料或公开契约导出")
        if name == "app/business/light/api.py":
            application = text.partition("\ndef build_xinjing_router(")[0]
            operations = re.findall(r'operation_id="(\w+)"', application)
            if startup:
                if not _application_operations(text):
                    errors.append(f"{path} 应保留 13 个固定身份操作和有保留名检查的动态业务路由")
            elif len(operations) != 14 or len(set(operations)) != 14:
                errors.append(f"{path} 应提供 14 个独立应用操作")


def check_host(frontend, manifest, errors):
    def require(name, *tokens):
        path = frontend / name
        body = read_text(path) if path.is_file() else ""
        if not all(token in body for token in tokens):
            errors.append(f"{path} 轻量应用装配不匹配")

    require(VITE, "const apiProxyTarget = values.API_PROXY_TARGET;", SAME_TARGET, SHARED_REWRITE)
    require(START, NGINX_GUARD, "jq -er .API_PROXY_TARGET", "jq -r '.AGENT_PROXY_TARGET",
            "proxy_pass ${AGENT_PROXY_TARGET}/api/agent/;")
    require(PROXY_TEST, "process.env.AGENT_PROXY_TARGET = process.env.API_PROXY_TARGET;", "/api/agent/events?cursor=12")
    require(DEPLOY_TEST, "'/api/agent/health'")
    port = manifest["components"]["agent"]["ports"]["http"]
    require("compose.yaml", *(f"${{{key}:-http://host.docker.internal:{port}}}" for key in ("API_PROXY_TARGET", "AGENT_PROXY_TARGET")))
    if chat_home(manifest):
        require("src/app/modules/registry.ts", HOME_IMPORT)
        require("src/app/shells/AppShell.tsx", "<UserMenu", "managementPermission")
        require("src/modules/agent/home.ts", "path: '/app'", "import('./AgentHome')")
        require("src/modules/agent/AgentHome.tsx", "useCan('business:agent:use')", "registerChatHome(",
                "if (!allowed)", "if (paused)", "onClick={resumePage}")
        require("src/modules/agent/HomeConversation.tsx", "<AgentProvider>", "<ChatPanel", "useChatBinding(")
        home = read_text(frontend / "src/modules/agent/home.ts")
        if "permission:" in home or "shell: false" in home:
            errors.append("src/modules/agent/home.ts 轻量首页须保留宿主菜单，不可整页要求助手权限")
