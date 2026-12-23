"""只改 React 宿主。Agent 子树保持与上游一致。"""

import re
from pathlib import Path

from .common import ENVIRONMENTS, read_json, read_text, resource, set_env, write_json, write_text
from .plan import AGENT_LOCK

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
ROUTE = "    { path: '/chat/*', lazy: () => import('../../modules/AgentRoute') },\n"
RESET_IMPORT = "import { resetChatIdentity } from '../../modules/agent/core';\n"

# 两套宿主的通用代理正则不同。Agent 独立重写，避免 Python 宿主将 /api/health 改成 /health。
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


def wire(root: Path, manifest: dict) -> None:
    front_dir = manifest["components"]["frontend"]["dir"]
    frontend = root / front_dir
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

    ignore = re.search(r"(?m)^  ignoreFiles: \[[^\]\n]+\]", edits[STYLELINT])
    if not ignore:
        raise ValueError(f"{front_dir}/{STYLELINT} 找不到 ignoreFiles 列表，已停止")
    if "src/modules/agent/**" not in ignore[0]:
        amended = ignore[0][:-1].rstrip().removesuffix(",") + ", 'src/modules/agent/**']"
        edits[STYLELINT] = _patch(STYLELINT, edits[STYLELINT], ignore[0], amended, front_dir)
    for name, agent_dir in GUARDS.items():
        path = "    const path = join(directory, entry.name);\n"
        edits[name] = _patch(name, edits[name], path, path + f"    if (path === {agent_dir}) return [];\n", front_dir)

    edits[BRIDGE] = read_text(resource("templates/frontend/AgentRoute.tsx"))
    package_path = frontend / "package.json"
    package = read_json(package_path)
    deps = package.setdefault("dependencies", {})
    if not isinstance(deps, dict):
        raise ValueError(f"{front_dir}/package.json 的 dependencies 必须是对象")
    if "react-markdown" not in deps:
        deps["react-markdown"] = AGENT_LOCK["version"]
        if "initializer" in manifest:
            manifest["wiring"]["agent_lock"] = AGENT_LOCK.copy()
        write_json(package_path, package)
    for name, text in edits.items():
        write_text(frontend / name, text)
    for name in ENVS:
        path = frontend / name
        write_text(path, read_text(path).rstrip() + "\n\n# Agent 开发代理地址，随 Agent 本机端口设置。\n")
        set_env(frontend / name, {"AGENT_PROXY_TARGET": _target(manifest)})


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
    front_dir = manifest["components"]["frontend"]["dir"]
    frontend = root / front_dir

    def read(name: str) -> str:
        path = frontend / name
        return read_text(path) if path.is_file() else ""

    for entry in ("index.ts", "core/index.ts", "components/ChatPage.tsx", "renderers/index.ts", "style.css"):
        if not (frontend / "src/modules/agent" / entry).is_file():
            errors.append(f"缺少 {front_dir}/src/modules/agent/{entry}")
    bridge = read(BRIDGE)
    if not all(part in bridge for part in ("<AuthGuard>", "<ChatProvider", "<ChatPage")):
        errors.append(f"{front_dir}/{BRIDGE} 缺失或未挂载受保护的聊天页面")
    route = r"""path:\s*['"]/chat/\*['"],\s*lazy:\s*\(\)\s*=>\s*import\(['"]\.\./\.\./modules/AgentRoute['"]\)"""
    if not re.search(route, read(ROUTES)):
        errors.append(f"{front_dir}/{ROUTES} 缺少 /chat/* 懒加载路由")
    tokens = read(TOKENS)
    if RESET_IMPORT.strip() not in tokens or tokens.count("resetChatIdentity();") < 2:
        errors.append(f"{front_dir}/{TOKENS} 缺少登录态切换重置")
    for name in ENVS:
        targets = AGENT_TARGET.findall(read(name))
        if [value.strip() for value in targets] != [_target(manifest)]:
            errors.append(f"{front_dir}/{name} 应配置 AGENT_PROXY_TARGET={_target(manifest)}")
    vite = re.sub(r"(?m)^\s*//.*", "", read(VITE))
    agent, api = vite.find(AGENT_KEY), vite.find(API_KEY)
    if not (0 <= agent < api and "values.AGENT_PROXY_TARGET" in vite[agent:api]):
        errors.append(f"{front_dir}/vite.config.ts 应在通用 /api 之前配置 /api/agent 代理")
    nginx = root / "deploy/nginx/default.conf"
    _check_nginx(read_text(nginx) if nginx.is_file() else "", manifest["project"]["public_path"], errors)

    if "src/modules/agent/**" not in read(STYLELINT):
        errors.append(f"{front_dir}/{STYLELINT} 未排除 Agent 子树")
    for name, agent_dir in GUARDS.items():
        if agent_dir not in read(name):
            errors.append(f"{front_dir}/{name} 未排除 Agent 子树")

    package = read_json(frontend / "package.json")
    deps = package.get("dependencies")
    if not isinstance(deps, dict) or not deps.get("react-markdown"):
        errors.append(f"{front_dir}/package.json 缺少 react-markdown 依赖")
        return
    lockfile = frontend / "package-lock.json"
    packages = read_json(lockfile).get("packages", {}) if lockfile.is_file() else {}
    try:
        locked = packages[""]["dependencies"]["react-markdown"]
    except (TypeError, KeyError):
        locked = None
    resolved = packages.get("node_modules/react-markdown", {}).get("version")
    if locked != deps["react-markdown"] or not resolved or (locked == AGENT_LOCK["version"] and resolved != locked):
        if "initializer" not in manifest:
            action = f"请在 {front_dir}/ 执行 npm install"
        elif manifest["wiring"].get("agent_lock") and deps["react-markdown"] == AGENT_LOCK["version"]:
            action = "请在项目根运行 .\\scripts\\install.ps1 -Services frontend 或 bash scripts/install.sh --services frontend"
        else:
            action = "该依赖由项目维护，请先核对 package.json 和锁文件"
        warnings.append(f"{front_dir}/package-lock.json 尚未同步 react-markdown，{action}")
