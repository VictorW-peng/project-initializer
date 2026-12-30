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
            database = plan["startup"]["storage"].get(role)
            report[role] = {"verified": False, "reason": "未拉取来源，执行前核对模板声明",
                            "identity": plan["project"]["id"] + "-" + role,
                            "resources": ["PostgreSQL 专库、账号与授权"] if database == "postgresql" else (
                               ["Oracle 服务名、schema 与 DBA 授权"] if database == "oracle" else (
                               ["本机 local 单进程使用 SQLite，test/production 需 PostgreSQL 专库"] if database == "sqlite" else []))}
            continue
        db = data["database"]
        owner = app.get("session_owner", "none")
        sqlite = plan["startup"]["storage"].get(role) == "sqlite"
        fixed = {"role": role, "light": str(owner == "agent").lower(), "session_owner": owner,
                 "bridge": str(bool(plan["wiring"].get("agent_bridge"))).lower(),
                 "login_mode": app.get("login_mode", "local"),
                 "storage": plan["startup"]["storage"].get(role, "none")}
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


def inspect(root, plan, report, *, staged=False):
    if "startup" not in plan:
        if (root / "scripts/startup.py").exists():
            raise ValueError("项目启动标识缺失，核对清单与模板版本")
        report.warnings.append("旧工程没有启动声明，数据库归属和迁移历史未验证。请备份并独立评估接管。")
        return
    if plan["startup"].get("schema_version") != 2:
        report.warnings.append("旧版启动协议，仅可只读检查和比较差异")
        return
    if not staged:
        guard(root, plan)
    from .compose import compose, binding, file_override, PREPARE
    for name, env in (("compose.yaml", "production"), ("compose.dev.yaml", "local")):
        path = root / "deploy" / name
        check_path(path)
        if read_text(path) != compose(plan, env):
            report.errors.append(f"deploy/{name} 与公开组合不符，请核对端口映射、AUTH_COOKIE_PATH、服务身份和迁移模式")
    for role, part in plan["components"].items():
        if read_text(root / "deploy" / f"compose.{role}.file.yaml") != file_override(role):
            report.errors.append(f"{role} 外部文件挂载不符")
        if part["template"] in PREPARE and plan["startup"]["storage"][role] == "postgresql":
            if binding(part) + ":rw" not in read_text(root / "deploy/compose.prepare.yaml"):
                report.errors.append(f"{role} 准备挂载不符")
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


class LocalSyncError(ValueError):
    """A public change succeeded, but its private follow-up needs attention."""

    def __init__(self, message, changes):
        super().__init__(message)
        self.changes = changes


def synchronize(root, plan):
    try:
        records = local(root, plan, apply=True)
    except (ValueError, OSError, TypeError, KeyError):
        raise LocalSyncError("公开变更已完成，本机配置同步失败，请检查 Git、权限与环境文件后重试 dev update", []) from None
    changes = [event for rec in records.values() for event in rec.events]
    if any(r.blocked for r in records.values()):
        raise LocalSyncError("公开变更已完成，本机配置存在冲突，请用 dev update 核对", changes)
    return changes


def protect_build_context(directory):
    # Last matching Docker rule wins. Apply to each actual build context.
    for path in [directory / ".dockerignore", *directory.glob("*.dockerignore")]:
        check_path(path)
        rules = ".env*\n!.env.example\n**/.env*\n**/.startup\n**/.runtime\n**/*.key\n**/*.pem\n**/build.env\n"
        original = read_text(path) if path.exists() else ""
        if not original.endswith(rules):
            write_text(path, original.rstrip() + "\n" + rules)
