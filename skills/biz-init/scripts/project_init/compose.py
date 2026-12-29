"""Compose plans contain public routing, never interpolated private files."""
from .common import contract, write_text
from .plan import is_light
from .startup_contract import DB_KEYS, MODEL
from . import xinjing

PREPARE = {
    "java-backend": '["prepare"]',
    "python-backend": '["sh", "scripts/container.sh", "/app/.venv", "prepare"]',
    "agent": '[".venv/bin/python", "-m", "app.startup", "prepare", "local"]',
}


def binding(part):
    workdir = "/service/backend" if part["template"] == "agent" else "/app"
    context = ".." if part["dir"] == "." else "../" + part["dir"]
    return f"{context}/.startup/targets:{workdir}/.startup/targets"


def file_override(role):
    return (f"services:\n  {role}:\n    environment:\n      APP_ENV_FILE: /run/config/external.env\n"
            "    volumes:\n      - type: bind\n"
            f'        source: "${{{role.upper()}_ENV_FILE:?Set external config file}}"\n'
            "        target: /run/config/external.env\n        read_only: true\n"
            "        bind:\n          create_host_path: false\n")


def overrides(folder, plan):
    prepare = []
    for role, part in plan["components"].items():
        write_text(folder / f"compose.{role}.file.yaml", file_override(role))
        if part["template"] not in PREPARE or plan["startup"]["storage"].get(role) != "postgresql":
            continue
        command = PREPARE[part["template"]]
        prepare.append(f'  {role}:\n    command: {command}\n    volumes:\n      - "{binding(part)}:rw"\n')
    if prepare:
        write_text(folder / "compose.prepare.yaml", "services:\n" + "".join(prepare))
    owner = xinjing.owner(plan)
    if owner:
        write_text(folder / "compose.xinjing.yaml", f"services:\n  {owner}:\n    environment:\n"
                   "      XJ_PUBLIC_KEY_FILE: /run/keys/xinjing.pem\n    volumes:\n      - type: bind\n"
                   '        source: "${XJ_PUBLIC_KEY_HOST_FILE:?Set public key file}"\n'
                   '        target: /run/keys/xinjing.pem\n        read_only: true\n'
                   '        bind:\n          create_host_path: false\n')


def compose(plan, env):
    dev = env == "local"
    components = plan["components"]
    project = plan["project"]
    wiring = plan["wiring"]
    result = ["services:\n"]
    for role, part in components.items():
        template = part["template"]
        docker = contract(template)["docker"]
        context = ".." if part["dir"] == "." else "../" + part["dir"]
        port = docker["container_port"]
        result.append(f"  {role}:\n")
        if dev:
            result.append(f"    build:\n      context: {context}\n")
            if docker.get("target"):
                result.append(f'      target: {docker["target"]}\n')
            if role == "frontend":
                result.append(f'      args:\n        PUBLIC_PATH: "{project["public_path"]}"\n')
        else:
            result.append(f'    image: "${{{role.upper()}_IMAGE:?Set service image}}"\n')
        result.append(f'    environment:\n      APP_ENV: {env}\n      PROJECT_ID: "{project["id"]}"\n'
                      f'      APP_NAME: "{project["id"]}-{role}"\n      SERVER_HOST: "0.0.0.0"\n'
                      f'      SERVER_PORT: "{port}"\n')
        mounts = []
        passthrough = set()
        if dev:
            result.append('      APP_ENV_FILE: /run/config/local.env\n')
            mounts.append(f"{context}/.env.local:/run/config/local.env:ro")
        if role == "frontend":
            target = "agent" if is_light(plan) else "backend"
            for key, upstream in (("API_PROXY_TARGET", target), ("AGENT_PROXY_TARGET", "agent")):
                if upstream in components:
                    upstream_port = contract(components[upstream]["template"])["docker"]["container_port"]
                    result.append(f'      {key}: "http://{upstream}:{upstream_port}"\n')
                elif key == "API_PROXY_TARGET":
                    passthrough.add(key)
            if dev and xinjing.owner(plan):
                mounts.append(xinjing.DEV_MOUNT)
        if template in PREPARE:
            storage = plan["startup"]["storage"][role]
            if storage == "sqlite" and not dev:
                storage = "postgresql"
            result.append(f'      DATABASE_TYPE: "{storage}"\n')
            passthrough.update(DB_KEYS[1:])
            if storage == "postgresql":
                mounts.append(binding(part) + ":ro")
                result.append(f'      DATABASE_TARGET_FILE: ".startup/targets/{env}.json"\n')
                passthrough.update(("DATABASE_MIGRATION_MODE", "DATABASE_SSL_ROOT_CERT"))
            if template != "agent" or is_light(plan):
                passthrough.add("AUTH_WEB_ORIGINS")
                result.append(f'      AUTH_COOKIE_PATH: "{project["public_path"]}api"\n')
            if template == "java-backend":
                passthrough.add("TOKEN_SECRET")
            if template == "python-backend" and storage == "oracle":
                passthrough.update(("DATABASE_SERVICE_NAME", "DATABASE_SCHEMA"))
            if wiring.get("agent_bridge"):
                passthrough.add("AGENT_BRIDGE_TOKEN")
                if role == "agent":
                    result.append('      AGENT_BRIDGE_BASE_URL: "${AGENT_BRIDGE_BASE_URL:?Set trusted HTTPS backend}"\n')
            result.append(xinjing.compose(plan, role, root=True))
            if xinjing.owner(plan) == role:
                passthrough.update(set(xinjing.PRIVATE) - {"XJ_PUBLIC_KEY_FILE"})
        if role == "agent":
            result.append('      AGENT_CONTAINER: "1"\n      AGENT_WORKSPACE_DIR: /service/workspace\n')
            mounts.append(f"{context}/.agent-workspace:/service/workspace" if dev else "agent_workspace:/service/workspace")
            passthrough.update(MODEL)
        elif dev:
            result.append('      APP_CONTAINER: "1"\n')
        # Null entries only forward explicitly present process values, including empty strings.
        for key in sorted(passthrough):
            result.append(f"      {key}:\n")
        if mounts:
            result.append("    volumes:\n" + "".join(f'      - "{m}"\n' for m in mounts))
        if dev:
            result.append('    extra_hosts:\n      - "host.docker.internal:host-gateway"\n')
        result.append(f'    ports:\n      - "127.0.0.1:{part["ports"]["http"]}:{port}"\n')
    if not dev and "agent" in components:
        result.append("volumes:\n  agent_workspace:\n")
    return "".join(result)
