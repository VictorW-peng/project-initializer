"""Combine public, versioned template declarations. Never run template code."""
import re

from .common import check_path, contract, read_json, read_text, resource, write_text
from .source import git
from .startup_contract import load, parse
from .environment import configure, render, guard
from .common import write_json
from copy import deepcopy


def schema():
    return read_json(resource("startup.schema.json"))


def declarations(manifest, roles, sources, *, preview=False):
    result = {}
    for role in roles:
        part = manifest["components"][role]
        template = part["template"]
        spec = contract(template)
        root = sources.get(spec["source_repo"])
        if root is None:
            continue
        directory = spec["source_subdir"]
        if preview and part["source_commit"]:
            location = f"{part['source_commit']}:{directory}/startup.json"
            try:
                text = git(root, "show", location)
            except ValueError:
                raise ValueError(f"{template}/startup.json 缺失，请选择含启动声明的版本") from None
            result[role] = parse(text, template, schema())
        else:
            result[role] = load(root / directory, template, schema())
    return result


def describe(plan, roles, declarations):
    report = {}
    app = plan["wiring"].get("application", {})
    for role in roles:
        data = declarations.get(role)
        if data is None:
            part = plan["components"][role]
            database = part["template"] in ("java-backend", "python-backend") or (
                role == "agent" and app.get("session_owner") == "agent")
            report[role] = {"verified": False, "reason": "未拉取来源，执行前核对模板声明",
                            "identity": plan["project"]["id"] + "-" + role,
                            "resources": ["PostgreSQL 专库、账号与授权"] if database else []}
            continue
        db = data["database"]
        owner = app.get("session_owner", "none")
        sqlite = plan["startup"]["storage"].get(role) == "sqlite"
        fixed = {"role": role, "light": str(owner == "agent").lower(), "session_owner": owner,
                 "bridge": str(bool(plan["wiring"].get("agent_bridge"))).lower(),
                 "login_mode": app.get("login_mode", "local"),
                 "storage": "sqlite" if sqlite else "postgresql" if db else "none"}
        report[role] = {
            "verified": True, "identity": plan["project"]["id"] + "-" + role, "tools": data["tools"],
            "database": "sqlite" if sqlite else plan["startup"]["storage"].get(role),
            "privileges": db["privileges"] if db and not sqlite else [],
            "inputs": [{"key": item["key"], "when": item["when"], "required": item["required"]}
                       for item in data["inputs"] + data["business_inputs"] if item["scope"] in ("runtime", "public")
                       and all(k not in fixed or fixed[k] in values for k, values in item["when"].items())],
        }
    report["session_owner"] = app.get("session_owner", "none")
    report["pages"] = plan["wiring"].get("agent_entries", [])
    report["wizard"] = "Python 3.13.x (本机根向导和检查，非 Python 服务不增加生产运行时)"
    return report


def inspect(root, plan, report):
    if "startup" not in plan:
        if (root / "scripts/startup.py").exists():
            raise ValueError("项目启动标识缺失，核对清单与模板版本")
        report.warnings.append("旧工程没有启动声明，数据库归属和迁移历史未验证。请备份并独立评估接管。")
        return
    if plan["startup"].get("schema_version") != 2:
        report.warnings.append("旧版启动协议，仅可只读检查和比较差异")
        return
    if (root / ".git").exists():
        guard(root, plan)
    for name in ("compose.yaml", "compose.dev.yaml"):
        path = root / "deploy" / name
        check_path(path)
        body = read_text(path)
        if re.search(r"(?m)^ +(?:- )?(?:DATABASE_MIGRATION_CREDENTIAL_FILE|FIRST_ADMIN_FILE)[:=]", body):
            report.errors.append(f"deploy/{name} 常驻服务不能接收迁移或首管凭据")
        blocks = dict(re.findall(r"(?m)^  (\w+):\n((?:    .*\n?)*)", body))
        for role, part in plan["components"].items():
            if part["template"] not in {"java-backend", "python-backend", "agent"}:
                continue
            block = blocks.get(role, "")
            if f'PROJECT_ID: "{plan["project"]["id"]}"' not in block:
                report.errors.append(f"deploy/{name} {role} PROJECT_ID 与项目不一致")
            if name == "compose.yaml" and re.findall(r"(?m)^ +DATABASE_MIGRATION_MODE: *(.*)$", block) != ['"validate"']:
                report.errors.append(f"deploy/{name} {role} 生产基础编排必须使用 validate")
    for role, part in plan["components"].items():
        directory = root / part["dir"]
        current = root
        for segment in directory.relative_to(root).parts:
            current /= segment
            check_path(current)
        data = load(directory, part["template"], schema())
        apply_identity(directory, plan, role, data)


def apply_identity(directory, plan, role, declaration, *, write=False):
    """Apply only declared public slots, then verify those same slots during doctor."""
    expected = configure(deepcopy(declaration), plan, role)
    example = directory / ".env.example"
    check_path(example)
    sample = render(expected, plan, role, "local")
    if write:
        write_json(directory / "startup.json", expected)
        write_text(example, sample)
        # Last matching Docker rule wins. Apply to each actual build context.
        for path in [directory / ".dockerignore", *directory.glob("*.dockerignore")]:
            check_path(path)
            rules = ".env*\n!.env.example\n**/.env*\n**/.startup\n**/.runtime\n**/*.key\n**/*.pem\n**/build.env\n"
            original = read_text(path) if path.exists() else ""
            if not original.endswith(rules):
                write_text(path, original.rstrip() + "\n" + rules)
    elif declaration != expected or read_text(example) != sample:
        raise ValueError(f"{role} startup.json 派生字段或 .env.example 不匹配")
    project = plan["project"]["id"]
    namespace = project.replace("-", "_")
    for item in declaration["identity"]:
        path = directory / item["path"]
        current = directory
        for segment in path.relative_to(directory).parts:
            current /= segment
            check_path(current)
        old, field = item["expected"], item["field"]
        env = next((e for e in ("local", "test", "production")
                    if e in path.name or old.endswith("_" + e)), "production" if old.endswith("_prod") else "local")
        name = project + "-" + role
        replacement = {
            "project_id": project, "service_name": name, "agent_id": project + "-agent",
            "database_name": f"{namespace}_{env}", "database_user": f"{namespace}_{env}",
            "cache_prefix": f"{name}:{env}:", "metrics_namespace": namespace,
            "placeholder": "REPLACE_WITH_" + field,
        }[item["derive"]]
        error = f"{role}/{item['path']} {field} 身份不符或模板标记缺失"
        text = read_text(path)
        if path.name.startswith(".env"):
            if field not in {"PROJECT_ID", "AGENT_ID", "AGENT_BRIDGE_APP_ID", "APP__SERVICE_NAME",
                             "DATABASE_URL", "DATABASE_USERNAME", "DATABASE__URL", "CACHE_KEY_PREFIX",
                             "REDIS_KEY_PREFIX", "OBSERVABILITY__METRICS_NAMESPACE", "OBSERVABILITY__SERVICE_NAME",
                             "SPRING_APPLICATION_NAME"}:
                raise ValueError(error)
            slots = list(re.finditer(r"(?m)^" + re.escape(field) + r"=(.*)$", text))
            if len(slots) != 1:
                raise ValueError(error)
            slot = slots[0]
            value = slot[1]
            database_url = field in ("DATABASE_URL", "DATABASE__URL")
            if write and value != replacement:
                if database_url:
                    value = re.sub(r"/" + re.escape(old) + r"(?=[?#]|$)", "/" + replacement, value)
                elif value == old:
                    value = replacement
                text = text[:slot.start(1)] + value + text[slot.end(1):]
            if database_url:
                if not re.search(r"/" + re.escape(replacement) + r"(?=[?#]|$)", value):
                    raise ValueError(error)
            elif value != replacement:
                raise ValueError(error)
        else:
            if (not re.fullmatch(r"[A-Za-z0-9_./:-]{3,}", old)
                    or not re.search("template|app_service_platform|REPLACE_WITH", old, re.I)):
                raise ValueError(error)
            if write and old != replacement:
                text = re.sub(r"(?<![A-Za-z0-9_-])" + re.escape(old) + r"(?![A-Za-z0-9_-])",
                              lambda _: replacement, text)
            value = text
        if replacement not in value or (old not in replacement and old in value):
            raise ValueError(error)
        if write:
            write_text(path, text)


def local(root, plan, apply=False):
    from .environment import sync
    if plan.get("startup", {}).get("schema_version") != 2:
        raise ValueError("仅支持 v2 新项目")
    declarations = {role: load(root / part["dir"], part["template"], schema())
                    for role, part in plan["components"].items()}
    return sync(root, plan, declarations, apply=apply)


def synchronize(root, plan):
    try:
        records = local(root, plan, apply=True)
    except (ValueError, OSError, TypeError, KeyError):
        raise ValueError("公开变更已完成，本机配置同步失败，请检查 Git、权限与环境文件后重试 dev update") from None
    if any(r.blocked for r in records.values()):
        raise ValueError("公开变更已完成，本机配置存在冲突，请用 dev update 核对")
    return [event for rec in records.values() for event in rec.events]
