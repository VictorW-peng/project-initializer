"""Combine public, versioned template declarations. Never run template code."""
from .common import check_path, contract, read_json, resource
from .source import git
from .startup_contract import load, parse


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
            report[role] = {"verified": False, "reason": "未拉取来源，执行前核对模板声明"}
            continue
        db = data["database"]
        report[role] = {
            "verified": True, "tools": data["tools"],
            "database": db and db["engine"], "privileges": db["privileges"] if db else [],
            "inputs": [{"key": item["key"], "when": item["when"], "required": item["required"]}
                       for item in data["inputs"] if item["scope"] in ("runtime", "public")],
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
    for part in plan["components"].values():
        directory = root / part["dir"]
        current = root
        for segment in directory.relative_to(root).parts:
            current /= segment
            check_path(current)
        load(directory, part["template"], schema())
