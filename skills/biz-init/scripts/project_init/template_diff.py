"""Generic three-way template diff and safe framework sync primitives."""
import fnmatch
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from . import doctor
from .common import blocked, check_path, contract, read_json, set_env
from .source import resolve_revisions


def _safe_target(root: Path, relative: str) -> Path:
    current = root
    for part in Path(relative).parts:
        current /= part
        check_path(current)
    return current


def _sha256(path: Path) -> str:
    data = path.read_bytes()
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


def _denoise(tree: Path, role: str, spec: dict, manifest: dict) -> None:
    if role == "agent":
        env_example = tree / spec["source_subdir"] / ".env.example"
        if env_example.is_file():
            set_env(env_example, {"SERVER_PORT": manifest["components"][role]["ports"]["http"]})


def _scan_tree(root: Path, *, agent: bool) -> dict[str, Path]:
    if not root.is_dir():
        return {}
    found: dict[str, Path] = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        current = Path(dirpath)
        check_path(current)
        dirnames[:] = sorted(d for d in dirnames if not blocked(d, agent))
        for name in sorted(filenames):
            if blocked(name, agent):
                continue
            path = current / name
            check_path(path)
            if path.is_file():
                rel = path.relative_to(root).as_posix()
                found[rel] = path
    return found


def _collect_scope_maps(tree: Path, part: dict, spec: dict, *, agent: bool) -> dict[str, tuple[str, str, Path]]:
    mapping: dict[str, tuple[str, str, Path]] = {}
    backend_root = tree / spec["source_subdir"]
    backend_prefix = "" if part["dir"] == "." else part["dir"].rstrip("/") + "/"
    for inner, path in _scan_tree(backend_root, agent=agent).items():
        mapping[backend_prefix + inner] = ("backend", inner, path)
    if part.get("frontend_dir") and spec.get("frontend"):
        front_root = tree / spec["frontend"]
        front_prefix = part["frontend_dir"].rstrip("/") + "/"
        for inner, path in _scan_tree(front_root, agent=agent).items():
            mapping[front_prefix + inner] = ("frontend", inner, path)
    return mapping


def _prepare(target: Path, role: str, target_ref: str | None, configs: dict, mode: str,
             work: Path, *, from_commit: str | None = None):
    target = target.resolve()
    manifest = doctor.read_manifest(target)
    components = manifest["components"]
    if role not in components:
        raise ValueError(f"业务项目未安装组件 {role}，已有组件：{', '.join(components)}")
    if role == "frontend":
        raise ValueError("请指定 backend 或独立组件角色进行模板差异对比")
    part = components[role]
    spec = contract(part["template"])
    repo_key = spec["source_repo"]
    is_agent = role == "agent"
    base_rev = from_commit or part.get("source_commit")
    if not base_rev:
        raise ValueError("项目清单缺少旧基线 commit，请用 --from-commit 指定原模板提交")
    resolved_ref = target_ref or configs[repo_key]["ref"]
    paths = [spec["source_subdir"]]
    if part.get("frontend_dir") and spec.get("frontend"):
        paths.append(spec["frontend"])

    trees, shas, source_info = resolve_revisions(
        repo_key,
        {"base": base_rev, "target": resolved_ref},
        configs,
        work,
        mode,
        paths,
        agent=is_agent,
    )
    for tree in trees.values():
        _denoise(tree, role, spec, manifest)

    base_map = _collect_scope_maps(trees["base"], part, spec, agent=is_agent)
    target_map = _collect_scope_maps(trees["target"], part, spec, agent=is_agent)
    protected, merge, entry_globs = _load_rules(spec, trees["target"] / spec["source_subdir"])

    unchanged = 0
    safe_sync = {"add": [], "replace": [], "delete": []}
    conflicts = []
    merge_files = []
    protected_business = []
    entry_changes = []
    migration_additions = []
    frontend_changed = False

    for rel in sorted(base_map.keys() | target_map.keys()):
        base_entry = base_map.get(rel)
        target_entry = target_map.get(rel)
        scope, inner, _ = target_entry or base_entry
        base_hash = _sha256(base_entry[2]) if base_entry else None
        target_hash = _sha256(target_entry[2]) if target_entry else None
        if base_hash == target_hash:
            unchanged += 1
            continue

        if base_hash is None:
            change = "added"
        elif target_hash is None:
            change = "deleted"
        else:
            change = "modified"

        if scope == "frontend":
            frontend_changed = True
        if change in ("added", "deleted") and _match_any(scope, inner, entry_globs):
            entry_changes.append(f"{rel} ({change})")
        if change == "added" and ("/versions/" in f"/{inner}" or "/migrations/" in f"/{inner}"):
            migration_additions.append(rel)

        ours_path = _safe_target(target, rel)
        ours_hash = _sha256(ours_path) if ours_path.is_file() else None

        if _match_any(scope, inner, protected):
            protected_business.append({
                "path": rel,
                "template_change": change,
                "exists_in_project": ours_hash is not None,
            })
            continue
        if _match_any(scope, inner, merge):
            merge_files.append({
                "path": rel,
                "template_change": change,
                "project_modified": ours_hash != base_hash,
                "base_sha256": base_hash,
                "target_sha256": target_hash,
                "ours_sha256": ours_hash,
            })
            continue

        if base_hash is None:
            if ours_hash is None:
                safe_sync["add"].append(rel)
            elif ours_hash == target_hash:
                unchanged += 1
            else:
                conflicts.append({"path": rel, "reason": "added_in_template_and_exists_in_project"})
        elif target_hash is None:
            if ours_hash is None:
                unchanged += 1
            elif ours_hash == base_hash:
                safe_sync["delete"].append(rel)
            else:
                conflicts.append({"path": rel, "reason": "deleted_in_template_but_modified_in_project"})
        else:
            if ours_hash == target_hash:
                unchanged += 1
            elif ours_hash == base_hash:
                safe_sync["replace"].append(rel)
            elif ours_hash is None:
                conflicts.append({"path": rel, "reason": "deleted_in_project_but_modified_in_template"})
            else:
                conflicts.append({"path": rel, "reason": "modified_in_both"})

    warnings = []
    if entry_changes:
        warnings.append(
            f"检测到外层入口文件增删：{', '.join(entry_changes)}，施工时请核对项目根 scripts/、deploy/ 及 doctor 约定。"
        )
    if migration_additions:
        warnings.append(
            f"检测到新增迁移文件：{', '.join(migration_additions)}，请先在测试/副本数据库演练迁移。"
        )
    if manifest["wiring"].get("agent") and role == "agent" and frontend_changed:
        warnings.append("Agent 前端模块有变更，请同步核对 frontend/package.json、依赖锁及 AgentRoute.tsx 接线。")

    result = {
        "schema_version": 1,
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
            "merge_files": len(merge_files),
            "protected_business": len(protected_business),
        },
        "warnings": warnings,
        "safe_sync": safe_sync,
        "conflicts": conflicts,
        "merge_files": merge_files,
        "protected_business": protected_business,
    }
    return result, target, part, target_map


def diff_component(target: Path, role: str, target_ref: str | None, configs: dict, mode: str,
                   *, from_commit: str | None = None) -> dict:
    with TemporaryDirectory(prefix=".project-diff-") as folder:
        result, _, _, _ = _prepare(
            target, role, target_ref, configs, mode, Path(folder), from_commit=from_commit,
        )
        return result


def sync_component(target: Path, role: str, to_commit: str, configs: dict, mode: str,
                   *, from_commit: str | None = None, dry_run: bool = False) -> dict:
    with TemporaryDirectory(prefix=".project-sync-") as folder:
        result, resolved_target, part, target_map = _prepare(
            target, role, to_commit, configs, mode, Path(folder), from_commit=from_commit,
        )
        safe_sync = result["safe_sync"]
        applied = {"added": [], "replaced": [], "deleted": []}
        remaining = {
            "conflicts": result["conflicts"],
            "merge_files": result["merge_files"],
            "protected_business": result["protected_business"],
        }
        if dry_run:
            return {
                "dry_run": True,
                "source": result["source"],
                "applied": applied,
                "planned": safe_sync,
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
            for rel in safe_sync["add"]:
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

            for rel in safe_sync["replace"]:
                dst = _safe_target(resolved_target, rel)
                if not dst.is_file():
                    raise ValueError(f"目标文件已缺失，中止同步 {rel}")
                src = target_map[rel][2]
                old_bytes = dst.read_bytes()
                old_mode = dst.stat().st_mode & 0o777 if os.name != "nt" else None
                backups.append((rel, old_bytes, old_mode))
                dst.write_bytes(src.read_bytes())
                if os.name != "nt":
                    dst.chmod(src.stat().st_mode & 0o777)
                applied["replaced"].append(rel)

            for rel in safe_sync["delete"]:
                dst = _safe_target(resolved_target, rel)
                if not dst.is_file():
                    raise ValueError(f"目标文件已缺失，中止同步 {rel}")
                old_bytes = dst.read_bytes()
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
            "dry_run": False,
            "source": result["source"],
            "applied": applied,
            "remaining": remaining,
            "warnings": result["warnings"],
        }
