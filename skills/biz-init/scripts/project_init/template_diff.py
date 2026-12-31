"""Generic three-way template diff and safe framework sync primitives."""
from copy import deepcopy
import json
import fnmatch
import hashlib
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from . import doctor, startup
from .common import (
    APP_TEMPLATES, ENVIRONMENTS, LEGACY_TEMPLATES, blocked, check_path, contract, read_json, set_env, write_json,
)
from .plan import MANIFEST, is_light
from .source import git, resolve_revisions


DEPENDENCY_FILES = {"pyproject.toml", "uv.lock", "package.json", "package-lock.json", "pom.xml"}
CONFIG_FILES = {
    ".env.example", ".env.local", ".env.test", ".env.production",
    "application.yml", "application.yaml", "application.properties",
}
DEFAULT_ENTRY_GLOBS = [
    "*.sh", "*.ps1", "windows/*.ps1", "Dockerfile", "compose.yaml", "compose.override.yaml",
]
FLAT_ROOT_MERGE = (
    ".gitignore",
    ".gitattributes",
    "README.md",
    "AGENTS.md",
    "docs/README.md",
    "docs/STATUS.md",
)


def _is_dependency_file(inner: str) -> bool:
    name = Path(inner).name
    return name in DEPENDENCY_FILES or (name.startswith("requirements") and name.endswith(".txt"))


def _is_config_file(inner: str) -> bool:
    return Path(inner).name in CONFIG_FILES


def _area_key(scope: str, inner: str) -> str:
    parts = inner.split("/")
    area = "." if len(parts) == 1 else "/".join(parts[:-1][:3])
    return f"frontend:{area}" if scope == "frontend" else area


def _safe_target(root: Path, relative: str) -> Path:
    current = root
    for part in Path(relative).parts:
        current /= part
        check_path(current)
    return current


def _sha256(path: Path) -> str:
    return _digest(path.read_bytes())


def _digest(data):
    # Normalize CRLF/LF on non-binary files to avoid cross-platform autocrlf false conflicts.
    if b"\x00" not in data:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def _match_pattern(inner_path: str, pattern: str) -> bool:
    if pattern.endswith("/**"):
        prefix = pattern[:-3].rstrip("/")
        return inner_path == prefix or inner_path.startswith(prefix + "/")
    return fnmatch.fnmatchcase(inner_path, pattern)


def _match_any(scope: str, inner_path: str, patterns: list[str]) -> bool:
    for raw in patterns:
        if raw.startswith("frontend:"):
            if scope == "frontend" and _match_pattern(inner_path, raw[len("frontend:"):]):
                return True
        elif scope == "backend" and _match_pattern(inner_path, raw):
            return True
    return False


def _validate_pattern_list(value, field: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise ValueError(f"upgrade.{field} 必须是非空字符串列表")
    return list(value)


def _load_rules(spec: dict, target_backend_tree: Path) -> tuple[list[str], list[str], list[str]]:
    protected: list[str] = []
    merge: list[str] = []
    entry_globs: list[str] = []
    sources = [spec.get("upgrade")]
    template_json = target_backend_tree / "template.json"
    if template_json.is_file():
        data = read_json(template_json)
        if "upgrade" in data:
            if not isinstance(data["upgrade"], dict):
                raise ValueError("template.json 中的 upgrade 必须是对象")
            sources.append(data["upgrade"])
    for block in sources:
        if not block:
            continue
        if not isinstance(block, dict):
            raise ValueError("upgrade 规则必须是对象")
        protected.extend(_validate_pattern_list(block.get("protected"), "protected"))
        merge.extend(_validate_pattern_list(block.get("merge"), "merge"))
        entry_globs.extend(_validate_pattern_list(block.get("entry_globs"), "entry_globs"))
    return (
        list(dict.fromkeys(protected)),
        list(dict.fromkeys(merge)),
        list(dict.fromkeys(entry_globs)),
    )


def _is_excluded(rel: str, exclude: tuple[str, ...]) -> bool:
    for item in exclude:
        item = item.rstrip("/")
        if rel == item or rel.startswith(item + "/"):
            return True
    return False


def _scan_tree(root: Path, *, agent: bool, exclude: tuple[str, ...] = ()) -> dict[str, Path]:
    if not root.is_dir():
        return {}
    found: dict[str, Path] = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        current = Path(dirpath)
        check_path(current)
        dirnames[:] = sorted(
            d for d in dirnames
            if not blocked(d, agent)
            and not _is_excluded((current / d).relative_to(root).as_posix(), exclude)
        )
        for name in sorted(filenames):
            if blocked(name, agent):
                continue
            path = current / name
            check_path(path)
            if path.is_file():
                rel = path.relative_to(root).as_posix()
                if not _is_excluded(rel, exclude):
                    found[rel] = path
    return found


def _collect_scope_maps(tree: Path, part: dict, spec: dict, *, agent: bool) -> dict[str, tuple[str, str, Path]]:
    mapping: dict[str, tuple[str, str, Path]] = {}
    exclude = tuple(spec.get("exclude", ()))
    backend_root = tree / spec["source_subdir"]
    backend_prefix = "" if part["dir"] == "." else part["dir"].rstrip("/") + "/"
    for inner, path in _scan_tree(backend_root, agent=agent, exclude=exclude).items():
        mapping[backend_prefix + inner] = ("backend", inner, path)
    if part.get("frontend_dir") and spec.get("frontend"):
        front_root = tree / spec["frontend"]
        front_prefix = part["frontend_dir"].rstrip("/") + "/"
        for inner, path in _scan_tree(front_root, agent=agent).items():
            mapping[front_prefix + inner] = ("frontend", inner, path)
    return mapping


def _startup_changes(trees, spec, manifest, role, target):
    modern = manifest.get("startup", {}).get("schema_version") == 2
    if modern:
        folder = _safe_target(target, manifest["components"][role]["dir"])
        local = startup.load(folder, spec["id"], startup.schema())
        business = local["business_inputs"]
    data = {}
    for version, tree in trees.items():
        folder = tree / spec["source_subdir"]
        if modern and (folder / "startup.json").is_file():
            try:
                declaration = startup.load(folder, spec["id"], startup.schema())
            except ValueError:
                if not (role == "agent" and is_light(manifest) and "startup" in manifest):
                    raise
                continue
            declaration["business_inputs"] = business
            startup.parse(json.dumps(declaration), spec["id"], startup.schema())
            if modern:
                startup.apply_identity(folder, manifest, role, declaration, write=True)
                startup.protect_build_context(folder)
            data[version] = declaration
    current = data.get("target", {})
    baseline = data.get("base", {})
    ready = bool(current and baseline and "startup" in manifest)
    prior = {item["key"]: item for item in baseline.get("inputs", [])}
    added = [{key: item[key] for key in ("key", "when", "scope", "remedy")}
             for item in current.get("inputs", [])
             if item["required"] == "blocking" and (prior.get(item["key"], {}).get("required") != "blocking"
                                                    or prior[item["key"]]["when"] != item["when"])]
    report = {"supported": ready, "new_required": added,
              "previous": (baseline.get("database") or {}).get("revisions", []),
              "target": current.get("database"), "database_verified": False}
    return report, data


def _light_files(declaration, files):
    # Both declarations come from isolated Git revisions, never from the working project.
    names = set(declaration["upgrade"]["light_managed"])
    available = {inner for scope, inner, _ in files.values() if scope == "backend"}
    for name in names:
        if (name not in available or not re.fullmatch(
                r"app/business/light/(?:[a-z_][a-z_0-9]*\.py|README\.md|db/(?:__init__|v[0-9]+)\.py"
                r"|db/versions/[0-9]+_[a-z_0-9]+\.py)", name)
                or Path(name).stem in {"ledger", "light_extensions"}):
            raise ValueError("未审核的轻量身份清单")
    return names


def _published(path):
    return ("/versions/" in "/" + path or "/migrations/" in "/" + path
            or "/db/framework/" in "/" + path or "/db/business/" in "/" + path
            or re.fullmatch(r"src/app/db/startup/(?:[0-9]+[.]sql|objects-[0-9]+[.]json)", path) is not None
            or re.fullmatch(r"app/business/light/db/v[0-9]+[.]py", path) is not None)


def _prepare(target: Path, role: str, target_ref: str | None, configs: dict, mode: str,
             work: Path, *, from_commit: str | None = None):
    target = target.resolve()
    manifest = doctor.read_manifest(target)
    components = manifest["components"]
    if role not in components:
        raise ValueError(f"业务项目未安装组件 {role}，已有组件：{', '.join(components)}")
    part = components[role]
    spec = contract(part["template"])
    if part["template"] in LEGACY_TEMPLATES:
        raise ValueError(f"组件 {role}（{part['template']}）属于旧版耦合全栈清单，暂不支持 template-diff / template-sync，请先独立评估旧库接管")
    repo_key = spec["source_repo"]
    is_agent = role == "agent"
    base_rev = from_commit or part.get("source_commit")
    if not base_rev:
        raise ValueError("项目清单缺少旧基线 commit，请用 --from-commit 指定原模板提交")
    resolved_ref = target_ref or configs[repo_key]["ref"]
    paths = [spec["source_subdir"]]
    if part.get("frontend_dir") and spec.get("frontend"):
        paths.append(spec["frontend"])

    paired = ()
    if components.get("agent", {}).get("frontend_dir"):
        if role == "agent":
            paired = ("test-host/package.json",)
        elif role == "frontend":
            paired = ("combinations/react-agent/package.json", "combinations/react-agent/package-lock.json")
    trees, shas, source_info = resolve_revisions(
        repo_key,
        {"base": base_rev, "target": resolved_ref},
        configs,
        work,
        mode,
        paths,
        agent=is_agent, paired=paired,
    )
    modern = manifest.get("startup", {}).get("schema_version") == 2
    startup_report, declarations = _startup_changes(trees, spec, manifest, role, target)
    startup_report["write_blocked"] = (
        modern and (not startup_report["supported"] or shas["base"] != part.get("source_commit"))
        or not modern)
    old_light, new_light = set(), set()
    staged = set()
    if modern and (target / ".git").exists():
        staged = set(git(target, "diff", "--cached", "--name-only", "-z", "--", part["dir"]).split("\0"))
    base_map = _collect_scope_maps(trees["base"], part, spec, agent=is_agent)
    target_map = _collect_scope_maps(trees["target"], part, spec, agent=is_agent)
    protected, merge, entry_globs = _load_rules(spec, trees["target"] / spec["source_subdir"])
    if not protected and not merge:
        raise ValueError(
            f"模板 {part['template']} 尚未配置 upgrade 分区规则（protected/merge），"
            "为防止误覆盖业务代码与配置，暂不支持 template-diff / template-sync"
        )
    if manifest["project"]["layout"] == "flat":
        merge = list(dict.fromkeys([*merge, *FLAT_ROOT_MERGE]))

    unchanged = 0
    expected_files = {}
    safe_sync = {"add": [], "replace": [], "delete": []}
    conflicts = []
    if modern and is_agent and is_light(manifest):
        try:
            old_light = _light_files(declarations["base"], base_map)
            new_light = _light_files(declarations["target"], target_map)
            paths = old_light | new_light
            if len({name.casefold() for name in paths}) != len(paths):
                raise ValueError("清单路径大小写冲突")
        except (KeyError, ValueError):
            old_light, new_light = set(), set()
            startup_report["write_blocked"] = True
            conflicts.append({"path": (Path(part["dir"]) / "startup.json").as_posix(),
                              "reason": "untrusted_light_manifest"})
    framework_overrides = []
    merge_files = []
    protected_business = []
    entry_changes = []
    entry_or_deploy_changed = []
    dependencies_changed = []
    config_changed = []
    migration_additions = []
    framework_areas: dict[str, int] = {}
    frontend_changed = False
    effective_entry_globs = entry_globs or DEFAULT_ENTRY_GLOBS

    def _record_area(scope_name: str, inner_path: str) -> None:
        key = _area_key(scope_name, inner_path)
        framework_areas[key] = framework_areas.get(key, 0) + 1

    for rel in sorted(base_map.keys() | target_map.keys()):
        base_entry = base_map.get(rel)
        target_entry = target_map.get(rel)
        scope, inner, _ = target_entry or base_entry
        base_hash = _sha256(base_entry[2]) if base_entry else None
        target_hash = _sha256(target_entry[2]) if target_entry else None
        expected_files[rel] = base_hash
        is_protected = _match_any(scope, inner, protected)
        is_merge = _match_any(scope, inner, merge)
        if modern and base_hash and _published(inner) and base_hash != target_hash:
            conflicts.append({"path": rel, "reason": "immutable_revision"})
            startup_report["write_blocked"] = True
            continue
        if modern and rel in staged and (base_hash != target_hash or inner in old_light | new_light):
            conflicts.append({"path": rel, "reason": "staged_change"})
            continue
        if scope != "frontend" and inner in old_light | new_light:
            if (target_entry and inner not in new_light) or (base_entry and inner not in old_light):
                conflicts.append({"path": rel, "reason": "light_ownership_changed"})
                continue
            if not base_entry:
                ours = _safe_target(target, rel)
                if os.path.lexists(ours) and (not ours.is_file() or _sha256(ours) != target_hash):
                    conflicts.append({"path": rel, "reason": "new_light_path_occupied"})
                    continue
            if base_entry and base_hash == target_hash:
                ours = _safe_target(target, rel)
                if not ours.is_file() or _sha256(ours) != base_hash:
                    conflicts.append({"path": rel, "reason": "custom_light_file"})
                    continue
            is_protected = False
        if modern and inner in {"startup.json", ".env.example"}:
            is_merge = False
            ours = _safe_target(target, rel)
            if inner == "startup.json" and ours.is_file() and base_entry:
                current = read_json(ours)
                if current == read_json(base_entry[2]):
                    base_entry[2].write_bytes(ours.read_bytes())
                    base_hash = expected_files[rel] = _sha256(ours)
                if target_entry and current == read_json(target_entry[2]):
                    target_hash = _sha256(ours)
        if modern and inner == "template.json":
            is_merge = True
            ours = _safe_target(target, rel)
            if not target_hash or not ours.is_file() or _sha256(ours) != target_hash:
                startup_report.setdefault("metadata_pending", []).append(rel)
        if base_hash == target_hash:
            if is_protected or is_merge:
                unchanged += 1
                continue
            ours_path = _safe_target(target, rel)
            ours_hash = _sha256(ours_path) if ours_path.is_file() else None
            if ours_hash == base_hash:
                unchanged += 1
            else:
                # Adoption must recheck the project version seen during this scan.
                expected_files[rel] = ours_hash
                framework_overrides.append({
                    "path": rel,
                    "reason": "deleted_in_project_only" if ours_hash is None else "modified_in_project_only",
                    "template_change": "unchanged",
                    "overlaps_template_change": False,
                    "adopt_action": "add" if ours_hash is None else "replace",
                })
            continue

        if base_hash is None:
            change = "added"
        elif target_hash is None:
            change = "deleted"
        else:
            change = "modified"

        if scope == "frontend":
            frontend_changed = True
        if _is_dependency_file(inner):
            dependencies_changed.append(rel)
        if _is_config_file(inner):
            config_changed.append(rel)
        if _match_any(scope, inner, effective_entry_globs) or _match_pattern(inner, "deploy/**"):
            entry_or_deploy_changed.append(rel)
        if change in ("added", "deleted") and _match_any(scope, inner, effective_entry_globs):
            entry_changes.append(f"{rel} ({change})")
        if change == "added" and _published(inner):
            migration_additions.append(rel)

        ours_path = _safe_target(target, rel)
        ours_hash = _sha256(ours_path) if ours_path.is_file() else None

        if is_protected:
            protected_business.append({
                "path": rel,
                "template_change": change,
                "exists_in_project": ours_hash is not None,
            })
            continue
        if is_merge:
            merge_files.append({
                "path": rel,
                "template_change": change,
                "project_modified": ours_hash != base_hash,
            })
            continue

        if base_hash is None:
            if ours_hash is None:
                safe_sync["add"].append(rel)
                _record_area(scope, inner)
            elif ours_hash == target_hash:
                unchanged += 1
            else:
                reason = "added_in_template_and_exists_in_project"
                conflicts.append({"path": rel, "reason": reason})
                framework_overrides.append({
                    "path": rel,
                    "reason": reason,
                    "template_change": change,
                    "overlaps_template_change": True,
                    "adopt_action": "replace",
                })
                _record_area(scope, inner)
        elif target_hash is None:
            if ours_hash is None:
                unchanged += 1
            elif ours_hash == base_hash:
                safe_sync["delete"].append(rel)
                _record_area(scope, inner)
            else:
                reason = "deleted_in_template_but_modified_in_project"
                conflicts.append({"path": rel, "reason": reason})
                framework_overrides.append({
                    "path": rel,
                    "reason": reason,
                    "template_change": change,
                    "overlaps_template_change": True,
                    "adopt_action": "delete",
                })
                _record_area(scope, inner)
        else:
            if ours_hash == target_hash:
                unchanged += 1
            elif ours_hash == base_hash:
                safe_sync["replace"].append(rel)
                _record_area(scope, inner)
            elif ours_hash is None:
                reason = "deleted_in_project_but_modified_in_template"
                conflicts.append({"path": rel, "reason": reason})
                framework_overrides.append({
                    "path": rel,
                    "reason": reason,
                    "template_change": change,
                    "overlaps_template_change": True,
                    "adopt_action": "add",
                })
                _record_area(scope, inner)
            else:
                reason = "modified_in_both"
                conflicts.append({"path": rel, "reason": reason})
                framework_overrides.append({
                    "path": rel,
                    "reason": reason,
                    "template_change": change,
                    "overlaps_template_change": True,
                    "adopt_action": "replace",
                })
                _record_area(scope, inner)

    warnings = []
    if startup_report["target"]:
        warnings.append("数据库未验证。升级前备份并核对各域版本、应用账号及权限，开发启动执行 prepare，"
                        "正式环境默认只校验。失败时停止发布，按服务恢复说明还原兼容版本与备份。")
    if not startup_report["supported"]:
        warnings.append("缺少可信启动声明。离线不推断数据库归属和迁移历史，请先备份并独立评估接管。")
    if startup_report["write_blocked"]:
        warnings.append("启动基线或历史修订冲突，禁止同步和推进来源。")
    for name in paired:
        before, after = trees["base"] / name, trees["target"] / name
        if (before.is_file() != after.is_file()
                or (before.is_file() and before.read_bytes() != after.read_bytes())):
            dependencies_changed.append(name)
            warnings.append(f"{name} 组合依赖有变更，需人工核对宿主、助手和配对锁，不能自动同步或刷新锁。")
    if framework_overrides:
        non_overlap = sum(1 for item in framework_overrides if not item["overlaps_template_change"])
        overlap = len(framework_overrides) - non_overlap
        warnings.append(
            f"检测到 {len(framework_overrides)} 处业务侧框架层改动（其中 {non_overlap} 处上游未改、{overlap} 处与上游重叠），按模板覆盖前请先评估是否需沉淀回模板。"
        )
    if entry_changes:
        warnings.append(
            f"检测到外层入口文件增删：{', '.join(entry_changes)}，施工时请核对项目根 scripts/、deploy/ 及 doctor 约定。"
        )
    if migration_additions:
        warnings.append(
            f"检测到新增迁移文件：{', '.join(migration_additions)}，请先在测试/副本数据库演练迁移。"
        )
    if manifest["wiring"].get("agent") and role == "agent" and frontend_changed:
        front_dir = manifest["components"].get("frontend", {}).get("dir", "frontend")
        entry = "AgentRoute.tsx" if "page" in manifest["wiring"]["agent_entries"] else "AgentSlot.tsx"
        warnings.append(f"Agent 前端模块有变更，请同步核对 {front_dir}/package.json、依赖锁及 {entry} 接线。")
    if any(Path(item["path"]).name == "template.json" for item in merge_files):
        warnings.append(
            f"{role} 的模板版本（template.json）已变化，验证通过后请同步 template.json 并运行 template-finalize 更新 application.json 与项目清单。"
        )

    result = {
        "schema_version": 1,
        "startup": startup_report,
        "project_id": manifest["project"]["id"],
        "role": role,
        "template": part["template"],
        "layout": manifest["project"]["layout"],
        "source": {
            **source_info,
            "base_commit": shas["base"],
            "target_ref": resolved_ref,
            "target_commit": shas["target"],
        },
        "summary": {
            "unchanged": unchanged,
            "safe_add": len(safe_sync["add"]),
            "safe_replace": len(safe_sync["replace"]),
            "safe_delete": len(safe_sync["delete"]),
            "conflicts": len(conflicts),
            "framework_overrides": len(framework_overrides),
            "merge_files": len(merge_files),
            "protected_business": len(protected_business),
        },
        "impact_signals": {
            "framework_changed_files": (
                len(safe_sync["add"]) + len(safe_sync["replace"]) + len(safe_sync["delete"]) + len(conflicts)
            ),
            "framework_areas": dict(sorted(framework_areas.items())),
            "framework_overrides_count": len(framework_overrides),
            "dependencies_changed": dependencies_changed,
            "config_changed": config_changed,
            "migrations_added": migration_additions,
            "entry_or_deploy_changed": entry_or_deploy_changed,
            "frontend_changed": frontend_changed,
            "business_reference_changed": [item["path"] for item in protected_business],
        },
        "warnings": warnings,
        "safe_sync": safe_sync,
        "conflicts": conflicts,
        "framework_overrides": framework_overrides,
        "merge_files": merge_files,
        "protected_business": protected_business,
    }
    return result, target, part, target_map, expected_files


def diff_component(target: Path, role: str, target_ref: str | None, configs: dict, mode: str,
                   *, from_commit: str | None = None) -> dict:
    with TemporaryDirectory(prefix=".project-diff-") as folder:
        result, _, _, _, _ = _prepare(
            target, role, target_ref, configs, mode, Path(folder), from_commit=from_commit,
        )
        return result


def sync_component(target: Path, role: str, to_commit: str, configs: dict, mode: str,
                   *, from_commit: str | None = None, dry_run: bool = False,
                   adopt_template: bool = False) -> dict:
    with TemporaryDirectory(prefix=".project-sync-") as folder:
        result, resolved_target, part, target_map, expected_files = _prepare(
            target, role, to_commit, configs, mode, Path(folder), from_commit=from_commit,
        )
        if result["startup"]["write_blocked"]:
            raise ValueError("启动基线或历史修订冲突，先核对 template-diff 并独立评估接管")
        if adopt_template and (result["conflicts"] or any(
                _published(target_map[item["path"]][1]) for item in result["framework_overrides"])):
            raise ValueError("存在升级冲突或已发布修订，不能强制覆盖。请先核对 template-diff")
        safe_sync = result["safe_sync"]
        effective_sync = {
            "add": list(safe_sync["add"]),
            "replace": list(safe_sync["replace"]),
            "delete": list(safe_sync["delete"]),
        }
        adopted_overrides: list[str] = []
        if adopt_template:
            for item in result["framework_overrides"]:
                action = item["adopt_action"]
                rel = item["path"]
                effective_sync[action].append(rel)
                adopted_overrides.append(rel)
            for action in ("add", "replace", "delete"):
                effective_sync[action] = sorted(dict.fromkeys(effective_sync[action]))
            adopted_overrides = sorted(dict.fromkeys(adopted_overrides))
            remaining = {
                "conflicts": [],
                "framework_overrides": [],
                "merge_files": result["merge_files"],
                "protected_business": result["protected_business"],
            }
        else:
            remaining = {
                "conflicts": result["conflicts"],
                "framework_overrides": result["framework_overrides"],
                "merge_files": result["merge_files"],
                "protected_business": result["protected_business"],
            }
        applied = {"added": [], "replaced": [], "deleted": []}
        if dry_run:
            return {
                "startup": result["startup"],
                "dry_run": True,
                "adopt_template": adopt_template,
                "source": result["source"],
                "applied": applied,
                "planned": effective_sync,
                "adopted_overrides": adopted_overrides,
                "remaining": remaining,
                "warnings": result["warnings"],
            }

        backups: list[tuple[str, bytes | None, int | None]] = []
        created_dirs: list[Path] = []
        component_root = resolved_target if part["dir"] == "." else resolved_target / part["dir"]
        frontend_root = resolved_target / part["frontend_dir"] if part.get("frontend_dir") else None
        stop_dirs = {resolved_target, component_root}
        if frontend_root is not None:
            stop_dirs.add(frontend_root)

        try:
            for rel in effective_sync["add"]:
                dst = _safe_target(resolved_target, rel)
                if os.path.lexists(dst):
                    raise ValueError(f"目标文件已变化，中止同步 {rel}")
                src = target_map[rel][2]
                for directory in reversed(dst.parents):
                    if directory != resolved_target and directory.is_relative_to(resolved_target) and not directory.exists():
                        directory.mkdir()
                        created_dirs.append(directory)
                data = src.read_bytes()
                with dst.open("xb") as handle:
                    backups.append((rel, None, None))
                    handle.write(data)
                if os.name != "nt":
                    dst.chmod(src.stat().st_mode & 0o777)
                applied["added"].append(rel)

            for rel in effective_sync["replace"]:
                dst = _safe_target(resolved_target, rel)
                if not dst.is_file():
                    raise ValueError(f"目标文件已缺失，中止同步 {rel}")
                src = target_map[rel][2]
                old_bytes = dst.read_bytes()
                if result["startup"]["supported"] and _digest(old_bytes) != expected_files[rel]:
                    raise ValueError(f"目标文件已变化，中止同步 {rel}")
                old_mode = dst.stat().st_mode & 0o777 if os.name != "nt" else None
                backups.append((rel, old_bytes, old_mode))
                dst.write_bytes(src.read_bytes())
                if os.name != "nt":
                    dst.chmod(src.stat().st_mode & 0o777)
                applied["replaced"].append(rel)

            for rel in effective_sync["delete"]:
                dst = _safe_target(resolved_target, rel)
                if not dst.is_file():
                    raise ValueError(f"目标文件已缺失，中止同步 {rel}")
                old_bytes = dst.read_bytes()
                if result["startup"]["supported"] and _digest(old_bytes) != expected_files[rel]:
                    raise ValueError(f"目标文件已变化，中止同步 {rel}")
                old_mode = dst.stat().st_mode & 0o777 if os.name != "nt" else None
                backups.append((rel, old_bytes, old_mode))
                dst.unlink()
                applied["deleted"].append(rel)
                parent = dst.parent
                while parent not in stop_dirs and parent.is_relative_to(resolved_target):
                    if any(parent.iterdir()):
                        break
                    parent.rmdir()
                    parent = parent.parent
        except Exception:
            for rel, old_bytes, old_mode in reversed(backups):
                path = resolved_target / rel
                if old_bytes is None:
                    if path.exists():
                        path.unlink()
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(old_bytes)
                    if os.name != "nt" and old_mode is not None:
                        path.chmod(old_mode)
            for directory in reversed(created_dirs):
                if directory.is_dir() and not any(directory.iterdir()):
                    directory.rmdir()
            raise

        return {
            "startup": result["startup"],
            "dry_run": False,
            "adopt_template": adopt_template,
            "source": result["source"],
            "applied": applied,
            "adopted_overrides": adopted_overrides,
            "remaining": remaining,
            "warnings": result["warnings"],
        }


def finalize_component(target: Path, role: str, commit: str, *, ref: str | None = None,
                       dry_run: bool = False, configs=None, mode="local", verified_resolution=()) -> dict:
    """Atomically update project-manifest.json and component application.json after full upgrade."""
    target = target.resolve()
    manifest = doctor.read_manifest(target)
    components = manifest["components"]
    if role not in components:
        raise ValueError(f"业务项目未安装组件 {role}，已有组件：{', '.join(components)}")
    part = components[role]
    if part["template"] in LEGACY_TEMPLATES:
        raise ValueError(f"组件 {role}（{part['template']}）属于旧版耦合全栈清单，暂不支持 template-finalize")
    normalized_commit = commit.strip().lower() if isinstance(commit, str) else ""
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", normalized_commit):
        raise ValueError(f"commit 必须是完整的 40 或 64 位十六进制 SHA，收到 {commit!r}")
    if ref is not None and (not isinstance(ref, str) or not re.fullmatch(r"[\w][\w./-]*", ref) or ".." in ref):
        raise ValueError(f"无效的来源 ref {ref!r}")

    if manifest.get("startup", {}).get("schema_version") != 2 and not dry_run:
        raise ValueError("旧项目仅允许只读比较")
    if verified_resolution and "startup" not in manifest:
        raise ValueError("存量项目不能确认现代启动项目的升级冲突")
    if "startup" in manifest:
        if not configs:
            raise ValueError("需提供可信模板来源复查升级状态")
        comparison = diff_component(target, role, normalized_commit, configs, mode)
        verified = set(verified_resolution)
        for conflict in comparison["conflicts"]:
            path = conflict["path"]
            if path not in verified or conflict["reason"] not in {"custom_light_file", "modified_in_both"}:
                raise ValueError(f"未解决的升级冲突 {path}，保留原来源")
            local = _safe_target(target, path)
            if (not local.is_file() or _published(path.removeprefix(part["dir"] + "/"))
                    or re.search(rb"(?m)^(?:<<<<<<< |=======\r?$|>>>>>>> )", local.read_bytes())):
                raise ValueError(f"不能接受此冲突的解决结果 {path}")
            verified.remove(path)
        if (verified or comparison["startup"]["write_blocked"] or comparison["startup"].get("metadata_pending")
                or any(comparison["safe_sync"].values())):
            raise ValueError("升级仍有冲突、待同步文件或未合并的启动声明，保留原来源")
    spec = contract(part["template"])
    repo_key = spec["source_repo"]
    repo_roles = [r for r, item in components.items() if contract(item["template"])["source_repo"] == repo_key]

    new_manifest = deepcopy(manifest)
    new_manifest["components"][role]["source_commit"] = normalized_commit
    repo_record = new_manifest["sources"]["repos"][repo_key]
    all_aligned = all(
        new_manifest["components"][item_role]["source_commit"] == normalized_commit
        for item_role in repo_roles
    )
    if all_aligned or repo_record.get("commit") is None:
        repo_record["commit"] = normalized_commit
        if ref is not None:
            repo_record["ref"] = ref

    dst = target if part["dir"] == "." else target / part["dir"]
    app_path = dst / "application.json"
    app_update = None
    if role == "agent" and app_path.is_file():
        app_update = read_json(app_path)
        app_update["source"] = {**deepcopy(repo_record), "commit": normalized_commit}
    elif part["template"] in APP_TEMPLATES and app_path.is_file() and (dst / "template.json").is_file():
        app_update = read_json(app_path)
        tpl = read_json(dst / "template.json")
        app_update["template"] = tpl["repository"]
        app_update["template_dir"] = tpl["directory"]
        app_update["baseline"] = {"version": tpl["version"], "commit": normalized_commit}

    planned: list[tuple[Path, dict]] = [(target / MANIFEST, new_manifest)]
    if app_update is not None:
        planned.append((app_path, app_update))
    updated_files = [path.relative_to(target).as_posix() for path, _ in planned]
    if dry_run:
        return {
            "dry_run": True,
            "role": role,
            "commit": normalized_commit,
            "updated_files": updated_files,
            "source": repo_record,
        }

    backups = [(path, path.read_bytes()) for path, _ in planned]
    try:
        for path, payload in planned:
            write_json(path, payload)
        report = doctor.inspect(target)
        if report.errors:
            raise ValueError("元数据更新后离线体检未通过，已回滚：\n" + "\n".join(report.errors))
    except Exception:
        for path, original in reversed(backups):
            path.write_bytes(original)
        raise

    result = {
        "dry_run": False,
        "role": role,
        "commit": normalized_commit,
        "updated_files": updated_files,
        "source": repo_record,
        "doctor": report.to_dict(),
    }
    try:
        result["local_changes"] = startup.synchronize(target, new_manifest)
    except startup.LocalSyncError as exc:
        result.update(local_changes=exc.changes, local_error=str(exc))
    return result
