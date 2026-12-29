"""Assemble new projects in isolation. Prepare and check add edits before touching the host."""
from pathlib import Path
import os
from tempfile import TemporaryDirectory
import time

from . import doctor, frontend, light, root_assets, standards, startup, wiring, xinjing
from .common import LEGACY_TEMPLATES, check_path, read_text, write_json, write_text
from .exporters.agent_exporter import export_agent
from .exporters.manifest_exporter import export_component
from .plan import MANIFEST, is_light, replan
from .source import git, resolve


def empty_target(target):
    check_path(target)
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise ValueError(f"目标目录必须不存在或为空 {target}")


def export(root, manifest, sources, roles, old_groups=(), *, progress=None):
    parts = manifest["components"]
    if "startup" in manifest:
        declarations = startup.declarations(manifest, roles, sources)
    pair = None
    if "agent" in roles and parts["agent"].get("frontend_dir"):
        original, pair = frontend.chat_pair(sources)
        if "frontend" not in roles:
            dest = root / parts["frontend"]["dir"]
            if frontend.read_package(dest) != frontend.named_pair(original, manifest["project"]):
                raise ValueError("package.json 或 package-lock.json 与原宿主基线不同，请人工合并，未覆盖")
            package, lock = frontend.named_pair(pair, manifest["project"])
            write_json(dest / "package.json", package)
            write_json(dest / "package-lock.json", lock)
    for role in roles:
        template = parts[role]["template"]
        if progress and not (role == "frontend" and template in LEGACY_TEMPLATES):
            progress(role)
        if role == "frontend" and template not in LEGACY_TEMPLATES:
            export_component(root, sources["app"], manifest, role, pair=pair)
        elif role in ("backend", "algorithm"):
            export_component(root, sources["app"], manifest, role)
        elif role == "agent":
            export_agent(root, sources["agent"], manifest)
        if "startup" in manifest:
            startup.apply_identity(root / parts[role]["dir"], manifest, role, declarations[role], write=True)
            startup.protect_build_context(root / parts[role]["dir"])
    standards.merge(root, sources.get("app"), manifest, old_groups)
    directories = [root / parts[role]["dir"] for role in roles]
    standards.relocate(root, directories)
    if "agent" in roles and manifest["wiring"].get("agent_bridge"):
        backend = parts["backend"]
        if "backend" in roles and backend["template"] == "python-backend":
            wiring.check_python_bridge(root / backend["dir"])
        if "startup" not in manifest:
            wiring.enable_bridge(root / backend["dir"])
    if "agent" in roles and manifest["wiring"]["agent"]:
        if progress:
            progress("chat")
        wiring.wire(root, manifest)
    if "frontend" in roles:
        xinjing.configure(root, manifest)
    write_json(root / MANIFEST, manifest)


def require_valid(root, *, staged=False):
    report = doctor.inspect(root, staged=staged)
    if report.errors:
        raise ValueError("\n".join(report.errors))
    return report


def _move_new_project(root, target):
    # Windows may briefly deny a rename even after the first retry.
    for delay in (0.2, 0.4, 0.8, None):
        try:
            root.rename(target)
            return
        except PermissionError as exc:
            if getattr(exc, "winerror", None) != 5 or delay is None:
                raise
            time.sleep(delay)
            if os.path.lexists(target):
                raise


def create(target, manifest, configs, no_commit, *, progress=None):
    empty_target(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".project-init-", dir=target.parent) as folder:
        work = Path(folder)
        root = work / "project"
        root.mkdir()
        roles = list(manifest["components"])
        mode = manifest["sources"]["mode"]
        if progress:
            progress("sources")
        sources = resolve(manifest, roles, configs, work, mode, use_local_plan=mode == "local")
        export(root, manifest, sources, roles, progress=progress)
        root_assets.render(root, manifest)
        if progress:
            progress("check")
        require_valid(root, staged=True)
        empty_target(target)
        if target.exists():
            for item in root.iterdir():
                _move_new_project(item, target / item.name)
        else:
            _move_new_project(root, target)
    if progress:
        progress("git")
    git(target, "init", "-q")
    report = require_valid(target)
    if "startup" in manifest:
        startup.local(target, manifest, apply=True)
    if not no_commit:
        try:
            git(target, "var", "GIT_AUTHOR_IDENT")
            git(target, "var", "GIT_COMMITTER_IDENT")
        except ValueError:
            report.warnings.append("Git 身份未配置，文件已保留。请设置 user.name 和 user.email 后提交。")
        else:
            require_valid(target)
            git(target, "add", "--all")
            require_valid(target)
            git(target, "commit", "-q", "-m", "chore: initialize project from platform templates",
                "-m", "按所选平台模板初始化项目，集成前请核对 docs/STATUS.md 中的配置和待办。")
    return report


def require_add_compatible(old, capability):
    if old.get("startup", {}).get("schema_version") != 2:
        raise ValueError("旧工程缺少启动声明，请独立评估接管后再追加服务")


def additional_plan(old, capability, port, agent_entries=None):
    manifest = replan(old, capability, port, agent_entries)
    for role, item in old["components"].items():
        manifest["components"][role].update(item)
    manifest["sources"]["repos"] = dict(old["sources"]["repos"])
    return manifest


def safe_target(root, relative):
    current = root
    for part in relative.parts:
        current /= part
        check_path(current)
    return current


def prepare_host(root, stage, originals, directory, names):
    """Stage only the public files owned by this change."""
    for name in names:
        rel = Path(directory) / name
        originals[rel] = safe_target(root, rel).read_bytes()
        (stage / rel).parent.mkdir(parents=True, exist_ok=True)
        (stage / rel).write_bytes(originals[rel])


def changes(root, work, old, manifest, capability, sources):
    stage, previous = work / "changes", work / "previous"
    originals = {Path(MANIFEST): (root / MANIFEST).read_bytes()}
    part = manifest["components"][capability]
    for path in (part["dir"], part.get("frontend_dir")):
        if path and safe_target(root, Path(path)).exists():
            raise ValueError(f"组件目录已存在 {path}")
    if capability == "agent":
        if manifest["wiring"].get("agent_bridge"):
            backend = old["components"]["backend"]
            if backend["template"] == "python-backend":
                wiring.check_python_bridge(root / backend["dir"])
            prepare_host(root, stage, originals, backend["dir"], ("startup.json", ".env.example"))
        if "frontend" in old["components"]:
            directory = old["components"]["frontend"]["dir"]
            if old["components"]["frontend"]["template"] == "react-frontend":
                wiring.check_agent_proxy(root / directory)
            names = ["startup.json", ".env.example"]
            if is_light(manifest):
                names.extend(light.PROXY_FILES)
                if light.chat_home(manifest):
                    light.check_home_baseline(root / directory, sources["app"], manifest["project"]["name"])
                    names.extend(light.HOME_TESTS)
            if part.get("frontend_dir"):
                wiring.check_slots(root / directory, manifest["wiring"]["agent_entries"])
                slot = safe_target(root, Path(directory) / wiring.SLOT_TEST)
                original = sources["app"] / "react-frontend-template" / wiring.SLOT_TEST
                check_path(original)
                if not slot.is_file() or not original.is_file() or read_text(slot) != read_text(original):
                    raise ValueError(f"{slot} 与原槽测试不同，请手工合并")
                names.extend([wiring.REGISTRY, wiring.SLOT_TEST, wiring.STYLELINT, *wiring.GUARDS,
                              "package.json", "package-lock.json"])
            prepare_host(root, stage, originals, directory, names)
    if old["standards"]:
        write_text(previous / "standards/README.md", standards.index(old["standards"]))
    if capability == "agent":
        for role in ("backend", "frontend"):
            if role not in old["components"] or (role == "backend" and not manifest["wiring"].get("agent_bridge")):
                continue
            part = old["components"][role]
            folder = stage / part["dir"]
            data = startup.load(folder, part["template"], startup.schema())
            startup.apply_identity(folder, manifest, role, data, write=True)
    export(stage, manifest, sources, [capability], old["standards"])
    root_assets.render(previous, old)
    root_assets.render(stage, manifest)
    # Only replace generated assets whose previous rendered content is intact.
    files = {}
    preserved = []
    for item in stage.rglob("*"):
        if not item.is_file():
            continue
        rel = item.relative_to(stage)
        target = safe_target(root, rel)
        prior = previous / rel
        if prior.is_file():
            if read_text(item) == read_text(prior):
                continue
            if not target.is_file() or read_text(target) != read_text(prior):
                if rel.suffix == ".md" and target.is_file():
                    preserved.append(rel.as_posix())
                    continue
                raise ValueError(f"根文件存在业务修改，拒绝覆盖 {rel}")
            originals[rel] = target.read_bytes()
        if rel in originals:
            if item.read_bytes() == originals[rel]:
                continue
        elif target.exists():
            raise ValueError(f"文件冲突，拒绝覆盖 {rel}")
        files[rel] = item
    return files, originals, preserved


def add(root, capability, port, configs, mode, agent_entries=None):
    old = doctor.read_manifest(root)
    require_add_compatible(old, capability)
    manifest = additional_plan(old, capability, port, agent_entries)
    require_valid(root)
    with TemporaryDirectory(prefix=".project-add-", dir=root.parent) as folder:
        work = Path(folder)
        sources = resolve(
            manifest, [capability], configs, work, mode or old["sources"]["mode"],
            old_standards=old["standards"],
        )
        files, originals, preserved = changes(root, work, old, manifest, capability, sources)
        for rel, data in originals.items():
            if safe_target(root, rel).read_bytes() != data:
                raise ValueError(f"文件已经变化 {rel}")
        applied, created = [], []
        try:
            for rel in sorted(files, key=lambda p: p == Path(MANIFEST)):
                target = safe_target(root, rel)
                if rel in originals:
                    if target.read_bytes() != originals[rel]:
                        raise ValueError(f"文件已经变化 {rel}")
                elif os.path.lexists(target):
                    raise ValueError(f"文件已存在 {rel}")
                for directory in reversed(target.parents):
                    if directory != root and directory.is_relative_to(root) and not directory.exists():
                        directory.mkdir()
                        created.append(directory)
                if rel in originals:
                    files[rel].replace(target)
                else:
                    # rename() may overwrite another writer's file on POSIX.
                    with target.open("xb") as handle:
                        applied.append(rel)
                        handle.write(files[rel].read_bytes())
                    if os.name != "nt":
                        target.chmod(files[rel].stat().st_mode & 0o777)
                    continue
                applied.append(rel)
            report = require_valid(root)
        except Exception:
            for rel in reversed(applied):
                if rel in originals:
                    (root / rel).write_bytes(originals[rel])
                else:
                    (root / rel).unlink()
            for directory in reversed(created):
                if not any(directory.iterdir()):
                    directory.rmdir()
            raise
    for path in sorted(preserved):
        report.warnings.append(f"保留已修改的 {path}，请按需补充 {capability} 的说明。")
    report.show()
    if "startup" in manifest:
        print("INFO 公开追加完成，开始本机配置同步")
        startup.synchronize(root, manifest)
        print(f"INFO 仅补充 {capability} 的配置，运行 dev check 复查。已有登录与成员授权不变。")
        if capability == "agent" and manifest["wiring"].get("agent_bridge"):
            print("INFO 两端复用 AGENT_BRIDGE_TOKEN。管理员按需单独授予 business:agent:use 和业务查询权，"
                  "无需重新开通首管。按服务版本核对迁移和配对锁，未执行数据库变更。")
    print(f"INFO 已追加 {capability}，共变更 {len(files)} 个文件，未自动提交")
