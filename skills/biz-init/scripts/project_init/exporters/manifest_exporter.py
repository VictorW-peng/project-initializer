"""Export the four app templates. The algorithm uses the Python service contract."""
import html
import json
from pathlib import Path
import re

from ..common import (
    ENVIRONMENTS, contract, copy_tree, read_json, read_text, set_env, write_json, write_text,
)
from .app_docs import service_docs, web_docs


def _edit(path: Path, changes: dict[str, str]) -> None:
    """Apply literal anchors once, including when a replacement is another anchor."""
    body = read_text(path)
    for anchor in changes:
        if anchor not in body:
            raise ValueError(f"{path} 缺少模板标记 {anchor!r}")
    pattern = "|".join(map(re.escape, sorted(changes, key=len, reverse=True)))
    write_text(path, re.sub(pattern, lambda m: changes[m[0]], body))


def _ports(path: Path, values: dict[int, int]) -> None:
    # Match both old ports in one pass, so swapping them works too.
    pattern = r"\b(?:" + "|".join(map(str, values)) + r")\b"
    lines = read_text(path).splitlines(keepends=True)
    for index, line in enumerate(lines):
        if path.name.startswith(".env.") and not line.startswith("#"):
            continue  # Actual environment assignments are handled by set_env.
        if re.search(r"(?i)port|127\\?\.0|localhost|端口|后端", line):
            lines[index] = re.sub(pattern, lambda m: str(values[int(m[0])]), line)
    write_text(path, "".join(lines))


def _frontend(front: Path, spec: dict, project: dict, port: int, backend_port: int) -> None:
    identity = {key: project[key] for key in ("id", "name", "version")}
    package = {"name": f"{identity['id']}-frontend", "version": identity["version"]}
    metadata = read_json(front / "package.json")
    metadata.update(package, description=identity["name"])
    write_json(front / "package.json", metadata)
    lock = read_json(front / "package-lock.json")
    lock.update(package)
    lock["packages"][""].update(package)
    write_json(front / "package-lock.json", lock)

    integration = front / "public/integration/manifest.json"
    config = read_json(integration)
    config.update(appId=identity["id"], name=identity["name"], version=identity["version"],
                  description=identity["name"])
    write_json(integration, config)
    api = front / "openapi/openapi.json"
    schema = read_json(api)
    old = spec["original_frontend_port"]
    if spec["id"] == "java-react":
        write_json(front / "project.json", {"id": identity["id"], "name": identity["name"]})
        schema["info"]["contact"]["name"] = identity["name"]
        schema["info"]["version"] = "版本号:" + identity["version"]
        schema["servers"][0]["url"] = f"http://127.0.0.1:{backend_port}/api"
        # Upstream restricts IDs to a leading letter, whereas the CLI also allows digits.
        _edit(front / "src/shared/config/project-identity.ts", {
            "^[a-z][a-z0-9-]{0,63}$": "^[a-z0-9]+(?:-[a-z0-9]+)*$",
            "name: z.string().trim().min(1).max(100)": "name: z.string().trim().min(1)",
        })
        for test in ("auth-runtime", "token-store"):
            _edit(front / f"tests/unit/{test}.test.ts", {"'java-react-template.": f"'{identity['id']}."})
        _ports(front / "scripts/manage-dev-service.ps1", {old: port})
        _ports(front / "scripts/sync-openapi.mjs", {spec["original_port"]: backend_port})
        _ports(front / "src/shared/config/app-config.ts", {old: port})
        _ports(front / "docs/deployment.md", {spec["original_port"]: backend_port})
    else:
        schema["info"].update(title=f"{identity['id']}-backend", version=identity["version"])
        _edit(front / "index.html", {
            "<title>Python React Template</title>": f"<title>{html.escape(identity['name'])}</title>"
        })
        for test in ("app", "deployment-paths", "visual-accessibility"):
            _edit(front / f"tests/e2e/{test}.spec.ts", {
                "'Python React Template'": json.dumps(identity["name"], ensure_ascii=False)
            })
        runtime_files = [front / f"runtime-config/runtime-config.{env}.json" for env in ENVIRONMENTS]
        for path in [front / "public/runtime-config.json", *runtime_files]:
            runtime = read_json(path)
            runtime["app"].update(identity)
            origins = runtime["platform"]["postMessageOriginAllowlist"]
            runtime["platform"]["postMessageOriginAllowlist"] = [
                origin.replace(f":{old}", f":{port}") for origin in origins
            ]
            write_json(path, runtime)
    write_json(api, schema)

    ports = {old: port, spec["original_port"]: backend_port}
    for file in ("vite.config.ts", "docs/guide.md", "README.md", "tests/readme.test.mjs",
                 "tests/tool-config.test.mjs", "start.sh", "windows/project.ps1"):
        _ports(front / file, ports)
    base = project["public_path"]
    if base != "/":
        _edit(front / "docs/guide.md", {f":{port}/app": f":{port}{base}app"})
        _edit(front / "tests/readme.test.mjs", {
            rf":{port}\/app": f":{port}" + base.replace("/", r"\/") + "app",
        })
    for env in ENVIRONMENTS:
        path = front / f".env.{env}"
        _ports(path, ports)
        set_env(path, {
            "FRONTEND_PORT": port,
            "PUBLIC_PATH": project["public_path"],
            "API_PROXY_TARGET": f"http://127.0.0.1:{backend_port}",
        })


def _java_web(dest: Path, name: str, version: str) -> None:
    # Keep the inherited platform version (and Maven -pl directory) intact.
    parent = {"<artifactId>platform-parent</artifactId>": f"<artifactId>{name}-parent</artifactId>"}
    _edit(dest / "pom.xml", {
        **parent,
        "<name>java-react-template-backend</name>": f"<name>{name}</name>",
        "<description>Java React Template backend</description>": f"<description>{name}</description>",
    })
    for module in dest.glob("platform-*/pom.xml"):
        _edit(module, parent)
    _edit(dest / "platform-server/pom.xml", {
        "<artifactId>platform-server</artifactId>": f"<artifactId>{name}</artifactId>\n    <name>{name}</name>",
        "<warName>java-react-template-backend</warName>": f"<warName>{name}</warName>",
        "<finalName>java-react-template-backend</finalName>": f"<finalName>{name}</finalName>",
    })
    _edit(dest / "platform-server/src/main/resources/application.yml", {
        "name: Java React Template": f"name: {name}",
        "version: 0.1.0": f"version: {version}",
        "name: java-react-template-backend": f"name: {name}",
        "REDIS_KEY_PREFIX:app-service-platform-java:": f"REDIS_KEY_PREFIX:{name}:",
    })
    for script in ("build.sh", "windows/project.ps1"):
        _edit(dest / script, {"platform-server/target/java-react-template-backend.jar":
                              f"platform-server/target/{name}.jar"})


def _java_service(dest: Path, name: str, version: str) -> None:
    _edit(dest / "pom.xml", {
        "<artifactId>java-service-template</artifactId>\n  <version>0.1.0</version>":
            f"<artifactId>{name}</artifactId>\n  <version>{version}</version>",
        "<name>java-service-template</name>": f"<name>{name}</name>",
        "<finalName>java-service-template</finalName>": f"<finalName>{name}</finalName>",
    })
    _edit(dest / "src/main/resources/application.yml", {"name: java-service-template": f"name: {name}"})
    for script in ("build.sh", "start.sh", "restart.sh", "windows/project.ps1",
                   "scripts/linux/project.sh", "scripts/windows/project.ps1"):
        if (dest / script).is_file():
            _edit(dest / script, {"target/java-service-template.jar": f"target/{name}.jar"})


def _python_package(dest: Path, old: str, name: str, version: str) -> None:
    # Match only the local project, never a dependency with the same version.
    before = f'name = "{old}"\nversion = "0.1.0"'
    after = f'name = "{name}"\nversion = "{version}"'
    _edit(dest / "pyproject.toml", {"[project]\n" + before: "[project]\n" + after})
    source = '\nsource = { virtual = "." }'
    _edit(dest / "uv.lock", {before + source: after + source})


def _python_web(dest: Path, name: str, version: str, namespace: str) -> None:
    _python_package(dest, "python-react-template-backend", name, version)
    for folder in ("core", "observability"):
        changes = {
            'service_name: str = Field(default="python-react-template-backend"':
                f'service_name: str = Field(default="{name}"',
            'service_version: str = Field(default="0.1.0"':
                f'service_version: str = Field(default="{version}"',
        }
        if folder == "observability":
            changes['default="python_react_template"'] = f'default="{namespace}"'
        _edit(dest / f"src/app/{folder}/config.py", changes)
    for file in ("scripts/export_openapi.py", "tests/conftest.py"):
        _edit(dest / file, {
            '"service_name": "python-react-template-backend"': f'"service_name": "{name}"',
            '"service_version": "0.1.0"': f'"service_version": "{version}"',
            '"metrics_namespace": "python_react_template"': f'"metrics_namespace": "{namespace}"',
        })
    for test in ("smoke/test_app_bootstrap.py", "unit/test_observability_config.py", "unit/test_config.py"):
        _edit(dest / "tests" / test, {'"python-react-template-backend"': f'"{name}"'})
    _edit(dest / "tests/unit/test_config.py", {
        '"python_react_template"': f'"{namespace}"',
        '"APP__SERVICE_VERSION", "0.1.0"': f'"APP__SERVICE_VERSION", "{version}"',
    })
    for test in ("integration/test_readiness.py", "unit/test_http_metrics.py"):
        _edit(dest / "tests" / test, {'"python_react_template_': f'"{namespace}_'})


def _python_service(dest: Path, name: str, version: str) -> None:
    _python_package(dest, "python-service-template", name, version)
    _edit(dest / "src/service_app/application.py", {
        'title="python-service-template"': f'title="{name}"',
        'version="0.1.0"': f'version="{version}"',
    })
    _edit(dest / "scripts/package.py", {'"python-service-template.tar.gz"': f'"{name}.tar.gz"'})


def export_base(root: Path, source: Path, manifest: dict, role: str) -> None:
    project = manifest["project"]
    component = manifest["components"][role]
    spec = contract(component["template"])
    template = spec["id"]
    web = template.endswith("-react")
    dest = root / component["dir"]
    src_root = source / spec["source_subdir"]
    exclude = tuple(spec.get("exclude", ()))
    if web:
        frontend = manifest["components"]["frontend"]
        copy_tree(src_root / "backend", dest, exclude=exclude)
        copy_tree(src_root / "frontend", root / frontend["dir"], exclude=exclude)
        extra_docs = [item for item in spec.get("include", ()) if item not in ("backend", "frontend")]
        if extra_docs:
            copy_tree(src_root, root, extra_docs, exclude=exclude)
    else:
        copy_tree(src_root, dest, spec.get("include"), exclude=exclude)

    port = component["ports"]["http"]
    env = {spec["port_key"]: port}
    name = f"{project['id']}-{role}"
    version = project["version"]
    files = ["windows/project.ps1", "start.sh", "scripts/linux/project.sh", "scripts/windows/project.ps1"]
    if web:
        frontend = manifest["components"]["frontend"]
        web_docs(root, template, project["id"], component["dir"], frontend["dir"])
        _ports(root / "docs/development.md", {spec["original_port"]: port})
        _frontend(root / frontend["dir"], spec, project, frontend["ports"]["http"], port)
    else:
        service_docs(root, dest, spec, name)
        files.extend(["restart.sh", "README.md", "docs/operations.md"])
    files.append({
        "java-react": "platform-server/src/main/resources/application.yml",
        "java-service": "src/main/resources/application.yml",
        "python-react": "src/app/core/config.py",
        "python-service": "src/service_app/config.py",
    }[template])
    for file in files:
        if (dest / file).is_file():
            _ports(dest / file, {spec["original_port"]: port})

    if template == "java-react":
        _java_web(dest, name, version)
        env["PYTHON_SERVICE_ENABLED"] = "false"
    elif template == "java-service":
        _java_service(dest, name, version)
    elif template == "python-react":
        namespace = project["id"].replace("-", "_")
        if namespace[0].isdigit():
            namespace = "app_" + namespace
        _python_web(dest, name, version, namespace)
        env.update(APP__SERVICE_NAME=name, APP__SERVICE_VERSION=version,
                   OBSERVABILITY__SERVICE_NAME=name, OBSERVABILITY__SERVICE_VERSION=version,
                   OBSERVABILITY__METRICS_NAMESPACE=namespace)
    else:
        _python_service(dest, name, version)

    for environment in ENVIRONMENTS:
        path = dest / f".env.{environment}"
        _ports(path, {spec["original_port"]: port})
        if template == "java-react":
            env["REDIS_KEY_PREFIX"] = f"{name}:{environment}:"
            write_text(path, read_text(path).replace("local 默认 true，未调用 Python 接口时不会主动连接", "默认关闭，联调前确认调用契约"))
        set_env(path, env)
