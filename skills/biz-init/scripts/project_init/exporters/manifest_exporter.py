"""Export the five independent app-project-templates components."""
import json
from pathlib import Path
import re

from ..common import (
    ENVIRONMENTS, contract, copy_tree, python_project_identity, read_json, read_text, set_env, write_json, write_text,
)
from ..frontend import named_pair, read_package
from ..plan import loopback_origins
from .app_docs import frontend_docs, java_backend_docs, python_backend_docs, service_docs


def _edit(path: Path, changes: dict[str, str]) -> None:
    """Apply literal anchors once, including when a replacement is another anchor."""
    body = read_text(path)
    for anchor in changes:
        if anchor not in body:
            raise ValueError(f"{path} 缺少模板标记 {anchor!r}")
    pattern = "|".join(map(re.escape, sorted(changes, key=len, reverse=True)))
    write_text(path, re.sub(pattern, lambda m: changes[m[0]], body))


def _sub(path: Path, pattern: str, replacement: str, *, flags: int = 0, count: int = 1) -> None:
    body = read_text(path)
    updated, n = re.subn(pattern, lambda _: replacement, body, count=count, flags=flags)
    if not n:
        raise ValueError(f"{path} 缺少模板匹配 {pattern!r}")
    write_text(path, updated)


def _ports(path: Path, values: dict[int, int]) -> None:
    if not values or not path.is_file():
        return
    pattern = r"\b(?:" + "|".join(map(str, values)) + r")\b"
    lines = read_text(path).splitlines(keepends=True)
    for index, line in enumerate(lines):
        if path.name.startswith(".env.") and not line.startswith("#"):
            continue
        if re.search(r"(?i)port|127\\?\.0|localhost|expose|http|端口|后端|前端|服务|target", line):
            lines[index] = re.sub(pattern, lambda m: str(values[int(m[0])]), line)
    write_text(path, "".join(lines))


def _write_app_identity(dest: Path, name: str, version: str, project_dir: str, source_commit: str | None) -> None:
    tpl_path = dest / "template.json"
    if not tpl_path.is_file():
        return
    tpl = read_json(tpl_path)
    write_json(dest / "application.json", {
        "name": name,
        "version": version,
        "project_dir": project_dir,
        "template": tpl["repository"],
        "template_dir": tpl["directory"],
        "baseline": {
            "version": tpl["version"],
            "commit": source_commit or "",
        },
    })


def _python_package(dest: Path, old: str, name: str, version: str) -> None:
    """Update only the virtual root project metadata in pyproject.toml and uv.lock."""
    _sub(
        dest / "pyproject.toml",
        rf'(?m)^(\[project\]\r?\n)name = "{re.escape(old)}"\r?\nversion = "[^"]+"',
        f'[project]\nname = "{name}"\nversion = "{version}"',
    )
    _sub(
        dest / "uv.lock",
        rf'(?m)^name = "{re.escape(old)}"\r?\nversion = "[^"]+"\r?\nsource = \{{ virtual = "\." \}}',
        f'name = "{name}"\nversion = "{version}"\nsource = {{ virtual = "." }}',
    )


def _export_react_frontend(root: Path, dest: Path, spec: dict, manifest: dict, pair=None) -> None:
    project = manifest["project"]
    component = manifest["components"]["frontend"]
    port = component["ports"]["http"]
    old_port = spec["original_port"]
    has_backend = "backend" in manifest["components"]
    backend_port = manifest["components"]["backend"]["ports"]["http"] if has_backend else 15011

    identity = {key: project[key] for key in ("id", "name", "version")}
    package_name = f"{identity['id']}-frontend"
    metadata, lock = named_pair(pair or read_package(dest), project)
    write_json(dest / "package.json", metadata)
    write_json(dest / "package-lock.json", lock)

    integration = dest / "public/integration/manifest.json"
    config = read_json(integration)
    config.update(appId=identity["id"], name=identity["name"], version=identity["version"],
                  description=identity["name"])
    write_json(integration, config)

    runtime_files = [dest / f"runtime-config/runtime-config.{env}.json" for env in ENVIRONMENTS]
    public_config = dest / "public/runtime-config.json"
    if public_config.is_file():
        runtime_files.append(public_config)
    for path in runtime_files:
        runtime = read_json(path)
        runtime["app"].update(identity)
        if port != old_port:
            origins = runtime["platform"]["postMessageOriginAllowlist"]
            changed = dict(zip(loopback_origins(old_port), loopback_origins(port)))
            runtime["platform"]["postMessageOriginAllowlist"] = [changed.get(origin, origin) for origin in origins]
        write_json(path, runtime)

    for test in ("app", "deployment-paths"):
        spec_path = dest / f"tests/e2e/{test}.spec.ts"
        if spec_path.is_file():
            _edit(spec_path, {"'React Frontend Template'": json.dumps(identity["name"], ensure_ascii=False)})

    port_map = {}
    if port != old_port:
        port_map[old_port] = port
    if has_backend and backend_port != 15011:
        port_map[15011] = backend_port
    if port_map:
        for file in ("vite.config.ts", "docs/guide.md", "README.md", "tests/readme.test.mjs",
                     "tests/tool-config.test.mjs", "scripts/windows/project.ps1"):
            _ports(dest / file, port_map)
        _edit(dest / "compose.yaml", {
            f"127.0.0.1:{old_port}:{old_port}": f"127.0.0.1:{port}:{old_port}",
            "host.docker.internal:15011": f"host.docker.internal:{backend_port}",
        })

    base = project["public_path"]
    if base != "/":
        _edit(dest / "docs/guide.md", {f":{port}/app": f":{port}{base}app"})
        _edit(dest / "tests/readme.test.mjs", {
            rf":{port}\/app": f":{port}" + base.replace("/", r"\/") + "app",
        })

    for env in ENVIRONMENTS:
        path = dest / f".env.{env}"
        if port_map:
            _ports(path, port_map)
        values = {"FRONTEND_PORT": port, "PUBLIC_PATH": base}
        if has_backend:
            values["API_PROXY_TARGET"] = f"http://127.0.0.1:{backend_port}"
        set_env(path, values)

    frontend_docs(root, dest, package_name, identity["name"])
    _write_app_identity(dest, package_name, identity["version"], component["dir"], component.get("source_commit"))


def _export_java_backend(root: Path, dest: Path, spec: dict, manifest: dict) -> None:
    project = manifest["project"]
    component = manifest["components"]["backend"]
    name = f"{project['id']}-backend"
    version = project["version"]
    port = component["ports"]["http"]
    old_port = spec["original_port"]

    parent = {"<artifactId>app-parent</artifactId>": f"<artifactId>{name}-parent</artifactId>"}
    _edit(dest / "pom.xml", {
        **parent,
        "<name>java-backend-template</name>": f"<name>{name}</name>",
    })
    _sub(dest / "pom.xml", r"<description>[^<]*</description>", f"<description>{name}</description>")
    for module in dest.glob("app-*/pom.xml"):
        _edit(module, parent)
    _edit(dest / "app-server/pom.xml", {
        "<artifactId>app-server</artifactId>": f"<artifactId>{name}</artifactId>\n    <name>{name}</name>",
        "<warName>java-backend-template</warName>": f"<warName>{name}</warName>",
        "<finalName>java-backend-template</finalName>": f"<finalName>{name}</finalName>",
    })
    app_yml = dest / "app-server/src/main/resources/application.yml"
    _edit(app_yml, {
        "name: Java Backend Template": f"name: {name}",
        "name: java-backend-template": f"name: {name}",
        "REDIS_KEY_PREFIX:java-backend-template:": f"REDIS_KEY_PREFIX:{name}:",
    })
    _sub(app_yml, r"(?m)^  version: [^\r\n]+", f"  version: {version}")
    for script in ("Dockerfile", "scripts/linux/project.sh", "scripts/linux/toolchain.sh", "scripts/windows/project.ps1"):
        _edit(dest / script, {"app-server/target/java-backend-template.jar": f"app-server/target/{name}.jar"})

    port_map = {old_port: port} if port != old_port else {}
    if port_map:
        _edit(dest / "compose.yaml", {f"127.0.0.1:{old_port}:{old_port}": f"127.0.0.1:{port}:{old_port}"})
        for file in ("app-server/src/main/resources/application.yml", "README.md", "AGENTS.md"):
            _ports(dest / file, port_map)

    for env in ENVIRONMENTS:
        path = dest / f".env.{env}"
        if port_map:
            _ports(path, port_map)
        values = {
            "SERVER_PORT": port,
            "PYTHON_SERVICE_ENABLED": "false",
            "REDIS_KEY_PREFIX": f"{name}:{env}:",
        }
        if "application" in manifest["wiring"]:
            web_port = manifest["components"]["frontend"]["ports"]["http"]
            values["AUTH_COOKIE_PATH"] = project["public_path"] + "api"
            if env in ("local", "test"):
                values["AUTH_WEB_ORIGINS"] = ",".join(loopback_origins(web_port))
        set_env(path, values)

    java_backend_docs(root, dest, name)
    _write_app_identity(dest, name, version, component["dir"], component.get("source_commit"))


def _export_python_backend(root: Path, dest: Path, spec: dict, manifest: dict) -> None:
    project = manifest["project"]
    component = manifest["components"]["backend"]
    name = f"{project['id']}-backend"
    version = project["version"]
    port = component["ports"]["http"]
    old_port = spec["original_port"]
    namespace = project["id"].replace("-", "_")
    if namespace[0].isdigit():
        namespace = "app_" + namespace

    python_project_identity(dest)
    _python_package(dest, "python-backend-template", name, version)
    for folder in ("core", "observability"):
        cfg = dest / f"src/app/{folder}/config.py"
        _edit(cfg, {'service_name: str = Field(default="python-backend-template"': f'service_name: str = Field(default="{name}"'})
        _sub(cfg, r'service_version: str = Field\(default="[^"]+"', f'service_version: str = Field(default="{version}"')
        if folder == "observability":
            _edit(cfg, {'default="python_react_template"': f'default="{namespace}"'})

    for file in ("scripts/export_openapi.py", "tests/conftest.py"):
        path = dest / file
        _edit(path, {
            '"service_name": "python-backend-template"': f'"service_name": "{name}"',
            '"metrics_namespace": "python_react_template"': f'"metrics_namespace": "{namespace}"',
        })
        _sub(path, r'"service_version": "[^"]+"', f'"service_version": "{version}"', count=0)

    for test in ("smoke/test_app_bootstrap.py", "unit/test_observability_config.py", "unit/test_config.py"):
        _edit(dest / "tests" / test, {'"python-backend-template"': f'"{name}"'})
    _edit(dest / "tests/unit/test_config.py", {'"python_react_template"': f'"{namespace}"'})
    _sub(dest / "tests/unit/test_config.py", r'"APP__SERVICE_VERSION", "[^"]+"', f'"APP__SERVICE_VERSION", "{version}"')
    for test in ("integration/test_readiness.py", "unit/test_http_metrics.py"):
        _edit(dest / "tests" / test, {'"python_react_template_': f'"{namespace}_'})

    port_map = {old_port: port} if port != old_port else {}
    if port_map:
        _edit(dest / "compose.yaml", {f"127.0.0.1:{old_port}:{old_port}": f"127.0.0.1:{port}:{old_port}"})
        for file in ("src/app/core/config.py", "tests/unit/test_config.py", "README.md", "AGENTS.md"):
            _ports(dest / file, port_map)

    application = "application" in manifest["wiring"]
    if application:
        compose = dest / "compose.yaml"
        if not re.search(r"(?m)^ +AUTH__WEB_ORIGINS:", read_text(compose)):
            _edit(compose, {"APP__ENV: production": "APP__ENV: production\n"
                            '      AUTH__WEB_ORIGINS: "${AUTH__WEB_ORIGINS:?Set AUTH__WEB_ORIGINS}"'})

    for env in ENVIRONMENTS:
        path = dest / f".env.{env}"
        if port_map:
            _ports(path, port_map)
        values = {
            "SERVER__PORT": port,
            "APP__SERVICE_NAME": name,
            "APP__SERVICE_VERSION": version,
            "OBSERVABILITY__SERVICE_NAME": name,
            "OBSERVABILITY__SERVICE_VERSION": version,
            "OBSERVABILITY__METRICS_NAMESPACE": namespace,
        }
        if application:
            values["AUTH__COOKIE_PATH"] = project["public_path"] + "api"
            if env in ("local", "test"):
                web_port = manifest["components"]["frontend"]["ports"]["http"]
                values["AUTH__WEB_ORIGINS"] = ",".join(loopback_origins(web_port))
        set_env(path, values)

    python_backend_docs(root, dest, name)
    _write_app_identity(dest, name, version, component["dir"], component.get("source_commit"))


def _export_java_service(root: Path, dest: Path, spec: dict, manifest: dict, role: str) -> None:
    project = manifest["project"]
    component = manifest["components"][role]
    name = f"{project['id']}-{role}"
    version = project["version"]
    port = component["ports"]["http"]
    old_port = spec["original_port"]

    _sub(
        dest / "pom.xml",
        r"<artifactId>java-service-template</artifactId>\r?\n  <version>[^<]+</version>",
        f"<artifactId>{name}</artifactId>\n  <version>{version}</version>",
    )
    _edit(dest / "pom.xml", {
        "<name>java-service-template</name>": f"<name>{name}</name>",
        "<finalName>java-service-template</finalName>": f"<finalName>{name}</finalName>",
    })
    _edit(dest / "src/main/resources/application.yml", {"name: java-service-template": f"name: {name}"})
    for script in ("Dockerfile", "scripts/linux/project.sh", "scripts/windows/project.ps1",
                   "build.sh", "start.sh", "restart.sh", "windows/project.ps1"):
        if (dest / script).is_file():
            _edit(dest / script, {"target/java-service-template.jar": f"target/{name}.jar"})

    port_map = {old_port: port} if port != old_port else {}
    if port_map:
        for file in ("src/main/resources/application.yml", "Dockerfile", "compose.yaml",
                     "README.md", "docs/operations.md", "tests/runtime-contract.sh"):
            _ports(dest / file, port_map)

    for env in ENVIRONMENTS:
        path = dest / f".env.{env}"
        if port_map:
            _ports(path, port_map)
        set_env(path, {"SERVICE_PORT": port})

    service_docs(root, dest, spec, name)
    _write_app_identity(dest, name, version, component["dir"], component.get("source_commit"))


def _export_python_service(root: Path, dest: Path, spec: dict, manifest: dict, role: str) -> None:
    project = manifest["project"]
    component = manifest["components"][role]
    name = f"{project['id']}-{role}"
    version = project["version"]
    port = component["ports"]["http"]
    old_port = spec["original_port"]

    _python_package(dest, "python-service-template", name, version)
    app_py = dest / "src/service_app/application.py"
    _edit(app_py, {'title="python-service-template"': f'title="{name}"'})
    _sub(app_py, r'version="[^"]+"', f'version="{version}"')
    _edit(dest / "scripts/package.py", {'"python-service-template.tar.gz"': f'"{name}.tar.gz"'})

    port_map = {old_port: port} if port != old_port else {}
    if port_map:
        for file in ("src/service_app/config.py", "Dockerfile", "compose.yaml",
                     "README.md", "docs/operations.md"):
            _ports(dest / file, port_map)

    for env in ENVIRONMENTS:
        path = dest / f".env.{env}"
        if port_map:
            _ports(path, port_map)
        set_env(path, {"SERVICE_PORT": port})

    service_docs(root, dest, spec, name)
    _write_app_identity(dest, name, version, component["dir"], component.get("source_commit"))


def export_component(root: Path, source: Path, manifest: dict, role: str, *, pair=None) -> None:
    component = manifest["components"][role]
    spec = contract(component["template"])
    template = spec["id"]
    dest = root / component["dir"]
    src_root = source / spec["source_subdir"]
    exclude = tuple(spec.get("exclude", ()))
    copy_tree(src_root, dest, spec.get("include"), exclude=exclude)

    if template == "react-frontend":
        _export_react_frontend(root, dest, spec, manifest, pair)
    elif template == "java-backend":
        _export_java_backend(root, dest, spec, manifest)
    elif template == "python-backend":
        _export_python_backend(root, dest, spec, manifest)
    elif template == "java-service":
        _export_java_service(root, dest, spec, manifest, role)
    elif template == "python-service":
        _export_python_service(root, dest, spec, manifest, role)
    else:
        raise ValueError(f"不支持通过 manifest_exporter 导出模板 {template}")


# Backwards-compatible alias
export_base = export_component
