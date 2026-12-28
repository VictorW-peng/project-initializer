"""Read public startup data only. Shipped unchanged with generated projects."""
import json
from pathlib import Path, PurePosixPath
import re


PROFILES = {"java-backend": "application", "python-backend": "application", "agent": "agent",
            "react-frontend": "frontend", "java-service": "service", "python-service": "service"}
SOURCE_ORDER = {"native": ["process", "environment_private", "private", "public"],
                "compose": ["container_process", "container_private", "environment_private", "private", "public"],
                "deployment": ["runtime_injection"]}
MODEL = {"OPENAI_BASE_URL", "OPENAI_MODEL", "OPENAI_API_KEY"}


def unique(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("duplicate key")
    return record


def relative(path):
    parts = path.split("/")
    if (re.search(r'[\\:*?"<>|\x00-\x1f]', path) or any(not p or p.rstrip(". ") != p for p in parts)
            or PurePosixPath(path).is_absolute()):
        raise ValueError("unsafe relative path")
    return path


def public_identity(path, template):
    if path.startswith(".env"):
        return path == ".env.example" if template == "agent" else path in {
            ".env.local", ".env.test", ".env.production"}
    return path in {
        "app-server/src/main/resources/application.yml",
        "app-server/src/main/resources/application-local.yml",
        "app-server/src/main/resources/application-test.yml",
        "app-server/src/main/resources/application-production.yml",
        "docs/database/create-database-and-user.template.sql",
        "src/app/core/config.py", "src/app/observability/config.py", "Dockerfile",
        "compose.yaml", "README.md", "docs/guide.md", "docs/development.md",
        "scripts/linux/project.sh", "scripts/windows/project.ps1",
    }


def validate_shape(value, rule, field="startup.json"):
    """Validate only the keywords used by our fixed, bundled v1 schema."""
    if "anyOf" in rule:
        if value is not None:
            validate_shape(value, rule["anyOf"][1], field)
        return
    if "const" in rule:
        if type(value) is not int or value != rule["const"]:
            raise ValueError(field)
    if "enum" in rule and value not in rule["enum"]:
        raise ValueError(field)
    kind = rule.get("type")
    if not kind:
        return
    if type(value) is not {"object": dict, "array": list, "string": str, "boolean": bool}[kind]:
        raise ValueError(field)
    if kind == "object":
        if set(rule["required"]) - value.keys() or value.keys() - rule["properties"].keys():
            raise ValueError(field + " fields")
        for key, item in value.items():
            validate_shape(item, rule["properties"][key], field + "." + key)
    elif kind == "array":
        if len(value) < rule.get("minItems", 0):
            raise ValueError(field)
        seen = set()
        for index, item in enumerate(value):
            validate_shape(item, rule["items"], f"{field}[{index}]")
            record = json.dumps(item, sort_keys=True)
            if record in seen:
                raise ValueError(field + " duplicate")
            seen.add(record)
    elif kind == "string":
        if not value.strip() or not value.isprintable() or not re.fullmatch(rule.get("pattern", ".+"), value):
            raise ValueError(field)


def parse(text, template, schema):
    try:
        data = json.loads(text, object_pairs_hook=unique)
        validate_shape(data, schema)
        if data["template"] != template or data["profile"] != PROFILES[template]:
            raise ValueError("template/profile")
        database = data["database"]
        if (database is not None) != (data["profile"] in {"agent", "application"}):
            raise ValueError("database")
        if database:
            relative(database["dba"])
            if "prepare" not in data["actions"]:
                raise ValueError("actions.prepare")
        for item in data["identity"]:
            path = relative(item["path"])
            if not public_identity(path, template):
                raise ValueError("identity.path")
        for paths in data["upgrade"].values():
            for path in paths:
                relative(path)
            if len({p.casefold() for p in paths}) != len(paths):
                raise ValueError("upgrade duplicate")
        keys = set()
        for item in data["inputs"]:
            key = item["key"]
            if key in keys or not item["sources"]:
                raise ValueError("inputs duplicate or missing sources")
            keys.add(key)
            restricted = {"FIRST_ADMIN_FILE": "first_admin", "DATABASE_MIGRATION_CREDENTIAL_FILE": "migration"}
            if key in restricted and item["scope"] != restricted[key]:
                raise ValueError("inputs.scope")
            if item.get("generate") and (key, item["generate"]) not in {
                    ("TOKEN_SECRET", "token"), ("AGENT_BRIDGE_TOKEN", "bridge")}:
                raise ValueError("inputs.generate")
            secret = item["sensitive"] or item["kind"] == "secret" or key.endswith(
                ("_TOKEN", "_KEY", "_PASSWORD", "_SECRET", "DATABASE__URL", "POSTGRESQL_DATABASE_URL"))
            if data["profile"] == "frontend" and secret:
                raise ValueError("frontend secret")
            for target, names in item["sources"].items():
                if item["scope"] in ("migration", "first_admin"):
                    allowed = ["migration_file"] if item["scope"] == "migration" else ["admin_tty", "admin_file"]
                else:
                    allowed = SOURCE_ORDER[target]
                    if template == "agent":
                        allowed = [x for x in allowed if x not in ("private", "public")]
                if names != [n for n in allowed if n in names] or (secret and "public" in names):
                    raise ValueError("inputs.sources")
        return data
    except (ValueError, TypeError, KeyError, RecursionError) as exc:
        raise ValueError(f"{template}/startup.json 声明无效，核对版本、字段和来源规则 ({exc})") from None


def load(directory: Path, template, schema):
    path = directory / "startup.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{template}/startup.json 缺失或不是普通文件，请核对模板版本")
    return parse(path.read_text("utf-8-sig"), template, schema)
