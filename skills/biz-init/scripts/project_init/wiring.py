"""Wire Agent frontend module into React host (modern modular registry + legacy compat)."""

import re
from pathlib import Path

from . import light
from .plan import is_light
from .common import ENVIRONMENTS, check_path, read_text, resource, set_env, write_text
from .frontend import check_chat_dependencies, read_package

# Modern pluggable React frontend host (app-project-templates / react-frontend-template)
REGISTRY = "src/app/modules/registry.ts"
SLOT_TEST = "tests/integration/business-slot.test.tsx"
MODULE_MANIFEST = "src/modules/agent/manifest.ts"
MODULE_ROUTE = "src/modules/agent/AgentRoute.tsx"

# Legacy coupled React host (java-react / python-react)
BRIDGE = "src/modules/AgentRoute.tsx"
ROUTES = "src/app/routes/app-routes.tsx"
TOKENS = "src/platform/auth/token-store.ts"
VITE = "vite.config.ts"
STYLELINT = "stylelint.config.mjs"
GUARDS = {
    "tests/business-module-guardrails.test.mjs": "join(sourceRoot, 'agent')",
    "tests/style-guardrails.test.mjs": "join('src', 'modules', 'agent')",
}
ENVS = tuple(f".env.{name}" for name in ENVIRONMENTS)
AGENT_TARGET = re.compile(r"^[ \t]*(?:export[ \t]+)?AGENT_PROXY_TARGET[ \t]*=[ \t]*([^\n#]*)", re.M)
COMMENTED_AGENT_TARGET = re.compile(r"^[ \t]*#[ \t]*AGENT_PROXY_TARGET[ \t]*=.*$", re.M)
ROUTE = "    { path: '/chat/*', lazy: () => import('../../modules/AgentRoute') },\n"
RESET_IMPORT = "import { resetChatIdentity } from '../../modules/agent/core';\n"

API_KEY = "[`^${paths.apiBaseUrl}(?:"
AGENT_KEY = "[`^${paths.apiBaseUrl}/agent(?:[/?]|$)`]"
AGENT_PROXY = """        %s: {
          target: values.AGENT_PROXY_TARGET,
          rewrite: (requestPath) => '/api' + requestPath.slice(`${paths.apiBaseUrl}/agent`.length),
        },
""" % AGENT_KEY


def _target(manifest: dict) -> str:
    return f"http://127.0.0.1:{manifest['components']['agent']['ports']['http']}"


def _patch(name: str, text: str, anchor: str, replacement: str, front_dir: str = "frontend") -> str:
    if text.count(anchor) != 1:
        raise ValueError(f"{front_dir}/{name} 无法唯一定位接线位置 {anchor!r}，已停止")
    return text.replace(anchor, replacement, 1)


def _is_modern_host(frontend: Path) -> bool:
    return (frontend / REGISTRY).is_file()


def _patch_guardrails(edits: dict[str, str], front_dir: str) -> None:
    ignore = re.search(r"(?m)^  ignoreFiles: \[[^\]\n]+\]", edits[STYLELINT])
    if not ignore:
        raise ValueError(f"{front_dir}/{STYLELINT} 找不到 ignoreFiles 列表，已停止")
    if "src/modules/agent/**" not in ignore[0]:
        amended = ignore[0][:-1].rstrip().removesuffix(",") + ", 'src/modules/agent/**']"
        edits[STYLELINT] = _patch(STYLELINT, edits[STYLELINT], ignore[0], amended, front_dir)
    for name, agent_dir in GUARDS.items():
        path = "    const path = join(directory, entry.name);\n"
        edits[name] = _patch(name, edits[name], path, path + f"    if (path === {agent_dir}) return [];\n", front_dir)


ARRAYS = re.compile(
    r"export const appModules:\s*AppModule\[\]\s*=\s*import\.meta\.env\.DEV\s*"
    r"\?\s*\[([\w,\s]*)\]\s*:\s*\[([\w,\s]*)\]\s*;"
)


def _without_comments(text):
    # Preserve quoted paths, including /chat/* and http:// URLs.
    return re.sub(r"""('(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|`(?:\\.|[^`\\])*`)|//[^\n]*|/\*.*?\*/""",
                  lambda match: match[1] or " ", text, flags=re.S)


def check_agent_proxy(frontend, *, shared=False):
    path = frontend / VITE
    check_path(path)
    vite = _without_comments(read_text(path)) if path.is_file() else ""
    first = vite.find("proxy[`${paths.apiBaseUrl}/agent/`]")
    last = vite.find("proxy[`^${paths.apiBaseUrl}")
    binding = re.search(r"(?m)^\s*const\s+agentProxyTarget\s*=\s*values\.AGENT_PROXY_TARGET\s*;", vite)
    if not (binding and binding.end() < first < last
            and re.search(r"if\s*\(agentProxyTarget\)\s*\{\s*$", vite[:first])
            and re.search(r"\btarget:\s*agentProxyTarget\s*,", vite[first:last])
            and (light.SHARED_REWRITE if shared else "rewriteAgentPath(url, paths.base)") in vite[first:last]
            and "delete request.headers['x-agent-service-token']" in vite and "allowProxyPath(url," in vite):
        raise ValueError(f"{path} 需隔离服务头及内部路径，优先用独立 AGENT_PROXY_TARGET 转发助手到 /api/")


def check_slots(frontend, entries):
    for file in (frontend / "src/modules").glob("*/manifest.ts"):
        if file.parent.name == "agent":
            continue
        check_path(file.parent)
        check_path(file)
        text = _without_comments(read_text(file))
        # A manifest can also bind a route through a local path constant.
        if "page" in entries and re.search(r"""(['"`])/chat(?:/|\1)""", text, re.I):
            raise ValueError(f"{file} 已占用 /chat 路由")
        if set(entries) - {"page"} and "businessSlot:" in text:
            raise ValueError(f"{file} 已有 businessSlot，请核对原型并人工合并")


def check_python_bridge(backend):
    # Check the same public contract in the staged export, the host before add and doctor.
    required = {
        "src/app/api/agent_access.py": ("router = Router(", "state.agent_access.resolve", "state.agent_access.recheck"),
        "src/app/system/agent_access.py": ("class AgentAccess:", "def resolve(", "def recheck("),
        "src/app/bootstrap/init_app.py": ("from app.api.agent_access import router as agent_router",
                                          "agent_access=AgentAccess(", "if resolved.agent_bridge_enabled:",
                                          'app.mount(resolved.app.api_prefix + "/internal/agent", agent_router)'),
        "src/app/core/config.py": ("agent_bridge_enabled:", "agent_bridge_app_id:", "agent_bridge_token:"),
    }
    for name, markers in required.items():
        path = backend / name
        check_path(path)
        text = read_text(path) if path.is_file() else ""
        code = re.sub(r"(?m)^\s*#.*", "", text)
        if not all(marker in code for marker in markers):
            raise ValueError(f"{path} 缺少 Python 应用端助手访问实现或注册")
    for name in ENVS:
        path = backend / name
        check_path(path)
        text = read_text(path) if path.is_file() else ""
        for key in ("AGENT_BRIDGE_ENABLED", "AGENT_BRIDGE_APP_ID", "AGENT_BRIDGE_TOKEN"):
            if len(re.findall(rf"(?m)^{key}=", text)) != 1:
                raise ValueError(f"{path} 需唯一声明 {key}")


def enable_bridge(backend):
    for name in ENVS:
        path = backend / name
        body = read_text(path)
        if (re.search(r"(?m)^AGENT_BRIDGE_ENABLED=(?!false\s*$)", body)
                or re.search(r"(?m)^AGENT_BRIDGE_(APP_ID|TOKEN)=\S", body)):
            raise ValueError(f"{backend.name}/{name} 已有桥接配置，拒绝覆盖")
        set_env(path, {"AGENT_BRIDGE_ENABLED": "true"})


def module_manifest(entries):
    permission = "permission: 'business:agent:use'"
    fields = []
    if "page" in entries:
        routes = [f"    {{ path: '{path}', component: () => import('./AgentRoute'), {permission}, shell: false, title: '智能助手' }},"
                  for path in ("/chat", "/chat/*")]
        fields.extend(["  routes: [", *routes, "  ],",
                       f"  nav: [{{ label: '智能助手', path: '/chat', {permission} }}],"])
    else:
        fields.append("  routes: [],")
    if set(entries) - {"page"}:
        fields.append(f"  businessSlot: {{ component: () => import('./AgentSlot'), {permission} }},")
    return read_text(resource("templates/frontend/AgentModuleManifest.ts")).replace("@FIELDS@", "\n".join(fields))


def _register_agent_module(text: str, front_dir: str) -> str:
    if "../../modules/agent/manifest" in text or re.search(r"\bimport\s+agent\b", text):
        raise ValueError("前端注册表已包含 agent 模块，拒绝覆盖")
    import_line = "import agent from '../../modules/agent/manifest';\n"
    anchor = "import type { AppModule } from './module-contract';\n"
    if text.count(anchor) == 1:
        text = text.replace(anchor, anchor + "\n" + import_line, 1)
    else:
        text = import_line + text
    matches = list(ARRAYS.finditer(text))
    if len(matches) != 1:
        raise ValueError(f"{front_dir}/{REGISTRY} 无法唯一定位 AppModule[] 的 DEV 和生产数组")
    stmt = matches[0]
    for group in (2, 1):
        items = stmt[group].strip().rstrip(",")
        if "agent" in [item.strip() for item in items.split(",")]:
            raise ValueError(f"{front_dir}/{REGISTRY} 已有 agent")
        text = text[:stmt.start(group)] + (items + ", " if items else "") + "agent" + text[stmt.end(group):]
    return text


def _slot_fixture(frontend, front_dir):
    # The fixture owns /chat and its slot. Keep the real ledger and management
    # manifests independent of which surfaces the generated host registered.
    text = read_text(frontend / SLOT_TEST)
    text = _patch(SLOT_TEST, text,
                  """vi.mock('@/app/modules/registry', async (original) => {
  const source = await original<typeof import('@/app/modules/registry')>();""",
                  """vi.mock('@/app/modules/registry', async () => {
  const { default: home } = await import('@/modules/home/manifest');
  const { default: members } = await import('@/modules/members/manifest');
  const { default: roles } = await import('@/modules/roles/manifest');""", front_dir)
    return _patch(SLOT_TEST, text, """    ...source,
    activeModules: [
      ...source.activeModules,""", """    activeModules: [
      home,
      members,
      roles,""", front_dir)


def _chat_home_tests(frontend, front_dir):
    edits = {name: read_text(frontend / name) for name in light.HOME_TESTS}

    def replace(name, anchor, replacement):
        edits[name] = _patch(name, edits[name], anchor, replacement, front_dir)

    replace(light.STARTUP, "../../src/modules/home/HomePage", "../../src/modules/agent/AgentHome")
    replace(light.STARTUP, "暂无业务访问权限", "尚未获得助手权限")
    replace(light.LOCAL_APP, "it, expect, afterEach", "it, expect, afterEach, vi")
    anchor = "  expect(await screen.findByText('校准治具'))"
    replace(light.LOCAL_APP, anchor, "  expect(await screen.findByText('尚未获得助手权限')).toBeTruthy();\n"
            "  await act(async () => {\n    await runtime.router.navigate('/app/ledger');\n  });\n" + anchor)
    pending = "  await start('/app');\n  expect(await screen.findByText('正在加载台账…'))"
    replace(light.LOCAL_APP, pending, pending.replace("'/app'", "'/app/ledger'"))
    edits[light.LOCAL_APP] += "\n" + read_text(resource("templates/frontend/chat-home.integration.ts"))
    # Keep ledger, visual and permission regression scenarios on the real upstream
    # ledger module. Only the Playwright fixture selects it, never application code.
    replace(light.MOCK, "export async function installAuthApiMock(page: Page, signedIn = false) {",
            read_text(resource("templates/frontend/chat-home.fixture.ts")).rstrip())
    edits[light.APP_SPEC] += "\n" + read_text(resource("templates/frontend/chat-home.e2e.ts"))
    return edits


def _wire_modern(frontend: Path, manifest: dict, front_dir: str) -> None:
    entries = manifest["wiring"]["agent_entries"]
    if is_light(manifest):
        for name, text in light.proxy_edits(frontend, manifest["components"]["agent"]["ports"]["http"]).items():
            write_text(frontend / name, text)
    if "api" not in entries:
        check_slots(frontend, entries)
        edits = {name: read_text(frontend / name) for name in (REGISTRY, STYLELINT, *GUARDS)}
        edits[REGISTRY] = _register_agent_module(edits[REGISTRY], front_dir)
        _patch_guardrails(edits, front_dir)
        edits[SLOT_TEST] = _slot_fixture(frontend, front_dir)
        edits[MODULE_MANIFEST] = module_manifest(entries)
        files = {"AgentProvider.tsx": "AgentProvider.tsx", "identity.ts": "identity.ts"}
        if light.chat_home(manifest):
            edits[REGISTRY] = _patch(REGISTRY, edits[REGISTRY], "import home from '../../modules/home/manifest';",
                                     light.HOME_IMPORT, front_dir)
            files.update({name: name for name in light.HOME_FILES})
            edits.update(_chat_home_tests(frontend, front_dir))
        if "page" in entries:
            files["AgentRoute.tsx"] = "AgentModuleRoute.tsx"
        if set(entries) - {"page"}:
            files["AgentSlot.tsx"] = "AgentSlot.tsx"
            files["AgentSurface.tsx"] = "AgentSurface.tsx"
            files["agent-host.css"] = "agent-host.css"
        for name, template in files.items():
            text = read_text(resource("templates/frontend/" + template))
            if is_light(manifest) and name == "AgentRoute.tsx":
                text = "import { Link } from 'react-router';\n" + text.replace(
                    "export default function AgentRoute() {",
                    'export default function AgentRoute() {\n'
                    '  return (<>\n    <Link className="btn btn--secondary" to="/app">返回应用</Link>\n'
                    '    <Conversation />\n  </>);\n}\n\nfunction Conversation() {')
            text = text.replace("@PAGE_HOME@", "import.meta.env.BASE_URL + 'chat'" if "page" in entries else "''")
            edits["src/modules/agent/" + name] = text.replace("@ENTRIES@", repr([e for e in entries if e != "page"]))
        for name, text in edits.items():
            if name.startswith("src/modules/agent/") and (frontend / name).exists():
                raise ValueError(f"{front_dir}/{name} 已存在，拒绝覆盖")
            write_text(frontend / name, text)
    target_url = _target(manifest)
    for name in ENVS:
        path = frontend / name
        body = read_text(path)
        if is_light(manifest):
            if re.findall(r"(?m)^API_PROXY_TARGET=(.*)$", body) != ["http://127.0.0.1:15011"]:
                raise ValueError(f"{front_dir}/{name} 已定制 API_PROXY_TARGET，拒绝覆盖")
            set_env(path, {"API_PROXY_TARGET": target_url})
            body = read_text(path)
        if any(value.strip() not in ("", "''", '""') for value in AGENT_TARGET.findall(body)):
            raise ValueError(f"{front_dir}/{name} 已有 AGENT_PROXY_TARGET，拒绝覆盖")
        if AGENT_TARGET.search(body):
            set_env(path, {"AGENT_PROXY_TARGET": target_url})
        elif COMMENTED_AGENT_TARGET.search(body):
            updated = COMMENTED_AGENT_TARGET.sub(f"AGENT_PROXY_TARGET={target_url}", body, count=1)
            write_text(path, updated)
        else:
            write_text(path, body.rstrip() + "\n\n# Agent 开发代理地址，随 Agent 本机端口设置。\n")
            set_env(path, {"AGENT_PROXY_TARGET": target_url})


def _wire_legacy(frontend: Path, manifest: dict, front_dir: str) -> None:
    bridge = frontend / BRIDGE
    if bridge.exists():
        raise ValueError(f"{front_dir}/{BRIDGE} 已存在，拒绝覆盖")
    edits = {name: read_text(frontend / name) for name in (ROUTES, VITE, TOKENS, STYLELINT, *GUARDS)}
    routes = edits[ROUTES] + read_text(frontend / "src/app/routes/route-constants.ts")
    if "AgentRoute" in routes or re.search(r"""['"`]/?chat(?:/|['"`])""", routes):
        raise ValueError("前端已有 /chat 路由或 AgentRoute，拒绝覆盖")
    if "resetChatIdentity" in edits[TOKENS] or re.search(r"AGENT_PROXY_TARGET|/agent\b", edits[VITE]):
        raise ValueError("前端已有 Agent 身份重置或代理，拒绝覆盖")
    for name in ENVS:
        if AGENT_TARGET.search(read_text(frontend / name)):
            raise ValueError(f"{front_dir}/{name} 已有 AGENT_PROXY_TARGET，拒绝覆盖")

    wildcard = "    {\n      path: '*',"
    edits[ROUTES] = _patch(ROUTES, edits[ROUTES], wildcard, ROUTE + wildcard, front_dir)
    proxy = "      proxy: {\n"
    api = "        " + API_KEY
    edits[VITE] = _patch(VITE, edits[VITE], proxy + api, proxy + AGENT_PROXY + api, front_dir)

    set_token = "    setToken: (nextToken: string | undefined) => {\n"
    clear = "    clearToken: () => {\n"
    edits[TOKENS] = RESET_IMPORT + _patch(
        TOKENS, edits[TOKENS], set_token + "      token = nextToken;",
        set_token + "      if (token && token !== nextToken) resetChatIdentity();\n      token = nextToken;",
        front_dir,
    )
    edits[TOKENS] = _patch(
        TOKENS, edits[TOKENS], clear + "      token = undefined;",
        clear + "      resetChatIdentity();\n      token = undefined;",
        front_dir,
    )
    _patch_guardrails(edits, front_dir)
    edits[BRIDGE] = read_text(resource("templates/frontend/AgentRoute.tsx"))
    for name, text in edits.items():
        write_text(frontend / name, text)
    for name in ENVS:
        path = frontend / name
        write_text(path, read_text(path).rstrip() + "\n\n# Agent 开发代理地址，随 Agent 本机端口设置。\n")
        set_env(frontend / name, {"AGENT_PROXY_TARGET": _target(manifest)})


def wire(root: Path, manifest: dict) -> None:
    front_dir = manifest["components"]["frontend"]["dir"]
    frontend = root / front_dir
    if manifest["components"]["frontend"]["template"] == "react-frontend":
        _wire_modern(frontend, manifest, front_dir)
    else:
        _wire_legacy(frontend, manifest, front_dir)


def _check_nginx(conf: str, base: str, errors: list[str]) -> None:
    conf = re.sub(r"#.*", "", conf)
    prefix = re.escape(base + "api/")
    agent = re.search(rf"location\s+(?:\^~\s+)?{prefix}agent/\s*\{{([^}}]*)\}}", conf)
    api = re.search(rf"location\s+(?:\^~\s+)?{prefix}\s*\{{", conf)
    exact_api = re.search(rf"location\s+=\s+{re.escape(base)}api\s*\{{", conf)
    if not agent or not api or agent.start() > api.start() or (exact_api and agent.start() > exact_api.start()):
        errors.append(f"deploy/nginx/default.conf 应在 {base}api/ 之前配置 {base}api/agent/ 代理")
    elif not all(rule in agent[1] for rule in (
        "proxy_pass http://agent:8000/api/;", "proxy_buffering off;",
        "proxy_cache off;", "proxy_read_timeout 60s;",
    )):
        errors.append("deploy/nginx/default.conf 的 Agent 转发或流式代理配置不完整")


def check_wiring(root: Path, manifest: dict, errors: list[str], warnings: list[str]) -> None:
    parts = manifest["components"]
    agent = parts["agent"]
    if manifest["wiring"].get("agent_bridge"):
        backend = root / parts["backend"]["dir"]
        for name in ENVS:
            path = backend / name
            if path.is_file() and re.findall(r"^AGENT_BRIDGE_ENABLED=(.*)$", read_text(path), re.M) != ["true"]:
                errors.append(f"{parts['backend']['dir']}/{name} 需启用 AGENT_BRIDGE_ENABLED")
        for name in ("access.py", "foundation_client.py", "agent.py"):
            path = root / agent["dir"] / "app/business" / name
            if not path.is_file():
                errors.append(f"{agent['dir']}/app/business/{name} 缺少正式访问适配")
        business = root / agent["dir"] / "app/business/agent.py"
        if business.is_file() and not all(hook in read_text(business) for hook in ("build_client(", "build_access(")):
            errors.append(f"{agent['dir']}/app/business/agent.py 未装配正式访问策略")
        if parts["backend"]["template"] == "java-backend":
            app_yml = backend / "app-server/src/main/resources/application.yml"
            if not app_yml.is_file() or "AGENT_BRIDGE_APP_ID" not in read_text(app_yml):
                errors.append("后端 application.yml 缺少 J2 应用编号绑定")
        else:
            try:
                check_python_bridge(backend)
            except ValueError as exc:
                errors.append(str(exc))
        if "startup" in manifest:
            warnings.append("用根 setup 一次配置两端 AGENT_BRIDGE_TOKEN，另核验应用权限和正式认证")
        else:
            warnings.append("运行前按环境注入 AGENT_ID、AGENT_BRIDGE_TOKEN，核验应用权限和正式认证，不使用示例身份")
    if "frontend" not in parts:
        return
    front_dir = parts["frontend"]["dir"]
    frontend = root / front_dir

    def read(name: str) -> str:
        path = frontend / name
        return read_text(path) if path.is_file() else ""

    for name in ENVS:
        targets = AGENT_TARGET.findall(read(name))
        if [value.strip() for value in targets] != [_target(manifest)]:
            errors.append(f"{front_dir}/{name} 应配置 AGENT_PROXY_TARGET={_target(manifest)}")

    if parts["frontend"]["template"] != "react-frontend":
        nginx = root / "deploy/nginx/default.conf"
        _check_nginx(read_text(nginx) if nginx.is_file() else "", manifest["project"]["public_path"], errors)
        return
    try:
        check_agent_proxy(frontend, shared=is_light(manifest))
    except ValueError as exc:
        errors.append(str(exc))
    site = read("deploy/nginx/site.conf.template")
    if not (0 <= site.find("${AGENT_LOCATION}") < site.find("location ^~ ${BASE}api/")
            and 'proxy_set_header X-Agent-Service-Token "";' in site and "(internal|mcp)" in site):
        errors.append(f"{front_dir}/deploy/nginx/site.conf.template 缺少助手优先代理或内部路径与服务头隔离")
    start = read("deploy/nginx/start.sh")
    upstream = "/api/agent/" if is_light(manifest) else "/api/"
    for anchor in ("location ^~ ${BASE}api/agent/ { return 404; }", "proxy_pass ${AGENT_PROXY_TARGET}" + upstream + ";",
                   "proxy_buffering off;", "proxy_cache off;"):
        if anchor not in start:
            errors.append(f"{front_dir}/deploy/nginx/start.sh 助手代理缺少 {anchor}")
    paths = read("src/shared/config/deployment-paths.ts")
    if ("allowProxyPath" not in paths or "internal|mcp" not in paths
            or r"replace(/^\/api\/agent\//, '/api/')" not in paths):
        errors.append(f"{front_dir}/src/shared/config/deployment-paths.ts 缺少内部路径保护")
    if is_light(manifest):
        light.check_host(frontend, manifest, errors)
        if "mode === 'shared' ? upstream" not in paths:
            errors.append(f"{front_dir}/src/shared/config/deployment-paths.ts 缺少同端口保段改写")
        if "${API_PROXY_TARGET}/health" in site:
            errors.append(f"{front_dir}/deploy/nginx/site.conf.template 轻量探活不可转到 /health")
    if not agent.get("frontend_dir"):
        return
    entries = manifest["wiring"]["agent_entries"]
    try:
        check_slots(frontend, entries)
    except ValueError as exc:
        errors.append(str(exc))
    for entry in ("index.ts", "core/index.ts", "renderers/index.ts", "style.css", "identity.ts"):
        if not (frontend / "src/modules/agent" / entry).is_file():
            errors.append(f"缺少 {front_dir}/src/modules/agent/{entry}")
    if read(MODULE_MANIFEST).strip() != module_manifest(entries).strip():
        errors.append(f"{front_dir}/{MODULE_MANIFEST} 入口、权限或身份回调不匹配")
    if "page" in entries and "<ChatPage home=" not in read(MODULE_ROUTE):
        errors.append(f"{front_dir}/{MODULE_ROUTE} 缺少聊天页")
    if set(entries) - {"page"}:
        if ("businessSlot?" not in read("src/app/modules/module-contract.ts")
                or "businessSlot" not in read("src/app/shells/AppShell.tsx")):
            errors.append(f"{front_dir}/src/app/modules/module-contract.ts 或 AppShell.tsx 缺少 businessSlot")
        if repr([e for e in entries if e != "page"]) not in read("src/modules/agent/AgentSlot.tsx"):
            errors.append(f"{front_dir}/src/modules/agent/AgentSlot.tsx 入口不匹配")
        if "useChatBinding" not in read("src/modules/agent/AgentSurface.tsx"):
            errors.append(f"{front_dir}/src/modules/agent/AgentSurface.tsx 缺少会话绑定")
    provider = read("src/modules/agent/AgentProvider.tsx")
    if not all(word in provider for word in ("<ChatProvider", "onIdentityInvalidated", "session?.recheck()",
                                              "resetChatIdentity", "X-App-Client", "same-origin")):
        errors.append(f"{front_dir}/src/modules/agent/AgentProvider.tsx 缺少同源身份复核")
    registry = read(REGISTRY)
    statement = ARRAYS.search(registry)
    if (registry.count("import agent from '../../modules/agent/manifest'") != 1 or not statement
            or any([item.strip() for item in group.split(",")].count("agent") != 1 for group in statement.groups())):
        errors.append(f"{front_dir}/{REGISTRY} 应在 AppModule[] 开发和生产数组各注册一次 agent")
    if "src/modules/agent/**" not in read(STYLELINT):
        errors.append(f"{front_dir}/{STYLELINT} 未排除 Agent 子树")
    for name, agent_dir in GUARDS.items():
        if agent_dir not in read(name):
            errors.append(f"{front_dir}/{name} 未排除 Agent 子树")
    check_chat_dependencies(*read_package(frontend))
