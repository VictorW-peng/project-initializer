"""Resolve only selected sources. Never persist a machine-specific checkout URL."""
from io import BytesIO
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
from urllib.parse import urlsplit
from zipfile import ZipFile

from .common import PACKAGE, blocked, check_path, contract, read_json, resource


# Only the source distribution has a tool root. Never search the caller's cwd or site-packages.
SETTINGS = PACKAGE.parents[1] / "sources.json" if PACKAGE.parent.name == "src" else None


def git(cwd, *args, binary=False, **kwargs):
    env = {k: v for k, v in os.environ.items() if k not in
           {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY"}}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, env=env, **kwargs)
    if proc.returncode:
        raise ValueError(f"Git {args[0]} 失败，{proc.stderr.decode('utf-8', 'replace').strip()}")
    return proc.stdout if binary else proc.stdout.decode("utf-8").strip()


def _merge_sources(configs, file):
    settings = read_json(file)
    mode = settings.pop("source_mode", "git")
    repos = settings.get("repos", settings)
    if not isinstance(repos, dict) or repos.keys() - {"app", "agent", "mcp"}:
        raise ValueError(f"{file.name} 仅支持 source_mode、app、agent、mcp")
    for key, update in repos.items():
        if not isinstance(update, dict) or update.keys() - {"local_path", "url", "ref"}:
            raise ValueError(f"{file.name} 中的 {key} 来源配置无效")
        if "local_path" in update:
            path = update["local_path"]
            if not isinstance(path, str) or not path.strip():
                raise ValueError(f"{file.name} 中的 {key}.local_path 应为非空路径")
            update["local_path"] = Path(os.path.abspath(file.parent / path))
        configs.setdefault(key, {}).update(update)
    return mode


def source_settings():
    configs = {}
    _merge_sources(configs, resource("sources.default.json"))
    mode = _merge_sources(configs, SETTINGS) if SETTINGS and SETTINGS.exists() else "git"
    return mode, configs


def configuration(file: Path | None):
    _, configs = source_settings()
    if file:
        _merge_sources(configs, file)
    return configs


def public_url(url):
    if not isinstance(url, str) or not url.isprintable():
        raise ValueError("无效的仓库 URL")
    parts = urlsplit(url)
    if parts.scheme in ("http", "https", "ssh", "git") and parts.hostname:
        if parts.username is not None or parts.password is not None or parts.query or parts.fragment:
            raise ValueError("请使用不含账号、凭据和查询参数的仓库 URL")
        return url
    # A local Git mirror is useful for air-gapped installations and tests.
    if parts.scheme == "file" or Path(url).is_absolute() or url.startswith("."):
        return ""
    raise ValueError("请指定 HTTPS、Git、SSH URL 或本地 Git 仓路径")


def required(manifest, roles):
    keys = {contract(manifest["components"][r]["template"])["source_repo"] for r in roles}
    if any(contract(manifest["components"][r]["template"])["standards"] for r in roles):
        keys.add("app")
    return sorted(keys)


def snapshot(repo: Path, revision: str, dest: Path, paths: list[str]):
    """Read committed files only, even if tracked environment files are dirty."""
    contents = git(repo, "archive", "--format=zip", revision, "--", *paths, binary=True)
    with ZipFile(BytesIO(contents)) as archive:
        for item in archive.infolist():
            rel = PurePosixPath(item.filename)
            if rel.is_absolute() or ".." in rel.parts or re.search(r"[:\\]", item.filename):
                raise ValueError(f"模板路径非法 {rel}")
            if item.is_dir() or any(blocked(name) for name in rel.parts):
                continue
            if stat.S_ISLNK(item.external_attr >> 16):
                raise ValueError(f"模板包含符号链接 {rel}")
            path = dest / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as output:
                output.write(archive.read(item))
            if os.name != "nt" and (item.external_attr >> 16) & 0o111:
                path.chmod(0o755)


def resolve(manifest, roles, configs, work: Path | None, mode, *, use_local_plan=False):
    """With work=None perform a read-only local plan, never clone or export."""
    results = {}
    repos = manifest["sources"]["repos"]
    for key in required(manifest, roles):
        config = configs[key]
        url, ref = config["url"], config["ref"]
        shared = public_url(url)
        if not isinstance(ref, str) or not re.fullmatch(r"[\w][\w./-]*", ref) or ".." in ref:
            raise ValueError(f"无效来源 ref {key}")
        revision = None
        if mode == "local" or work is not None:
            if mode == "git":
                repo = work / ("clone-" + key)
                git(None, "clone", "--quiet", "--depth", "1", "--branch", ref, "--", url, str(repo))
            else:
                repo = config["local_path"].resolve()
            if not repo.is_dir():
                raise ValueError(f"缺少 {key} 源目录 {repo}，请用 --sources 配置")
            paths = {contract(manifest["components"][role]["template"])["source_subdir"]
                     for role in roles if contract(manifest["components"][role]["template"])["source_repo"] == key}
            if key == "app":
                paths.add("standards")
            if key == "agent" and manifest["wiring"]["agent"]:
                paths.add("frontend-module")
            if (repo / ".git").exists():
                if use_local_plan and key in repos:
                    # Archive the exact commit the user approved, even if HEAD moved.
                    revision = repos[key]["commit"]
                    if not revision:
                        raise ValueError(f"{key} 的来源类型已变化，请重新预览")
                else:
                    revision = git(repo, "rev-parse", "--verify", "HEAD")
                    if mode == "local":
                        ref = git(repo, "branch", "--show-current") or "HEAD"
                        if git(repo, "status", "--porcelain"):
                            print(f"WARNING {key} 存在未提交改动，仅导出 HEAD", file=sys.stderr)
                if work is not None:
                    tree = work / ("tree-" + key)
                    snapshot(repo, revision, tree, sorted(paths))
                    repo = tree
            else:
                ref = "directory"
            for subdir in paths:
                check_path(repo / subdir)
                if not (repo / subdir).is_dir():
                    raise ValueError(f"缺少 {key} 模板目录 {subdir}")
            results[key] = repo
        record = {"mode": mode, "ref": ref, "url": shared, "commit": revision}
        if key in repos and repos[key]["commit"] != revision and (work or mode == "local"):
            raise ValueError(f"已有 {key} 来源与当前提交不同，请提供原版本目录或 ref")
        repos.setdefault(key, record)
        for role in roles:
            part = manifest["components"][role]
            if contract(part["template"])["source_repo"] == key:
                part["source_commit"] = revision
    return results
