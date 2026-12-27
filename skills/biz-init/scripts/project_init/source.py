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


# Sources override priority: --sources > PROJECT_INIT_SOURCES > ~/.project-initializer/sources.json > assets/sources.json.
DEFAULT_SOURCES = resource("sources.json")
USER_SOURCES = None
ENV_SOURCES = "PROJECT_INIT_SOURCES"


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
    mode = settings.pop("source_mode", None)
    if "repos" in settings and len(settings) != 1:
        raise ValueError(f"{file.name} 请统一在 repos 内配置来源")
    repos = settings.get("repos", settings)
    if not isinstance(repos, dict) or repos.keys() - {"app", "agent"}:
        raise ValueError(f"{file.name} 仅支持 source_mode、app、agent")
    for key, update in repos.items():
        if not isinstance(update, dict) or update.keys() - {"local_path", "url", "ref"}:
            raise ValueError(f"{file.name} 中的 {key} 来源配置无效")
        if "local_path" in update:
            path = update["local_path"]
            if not isinstance(path, str) or not path.strip():
                raise ValueError(f"{file.name} 中的 {key}.local_path 应为非空路径")
            expanded = Path(path).expanduser()
            update["local_path"] = Path(os.path.abspath(expanded if expanded.is_absolute() else file.parent / expanded))
        configs.setdefault(key, {}).update(update)
    return mode


def _user_sources_path() -> Path | None:
    if USER_SOURCES is not None:
        return USER_SOURCES
    try:
        return Path.home() / ".project-initializer" / "sources.json"
    except RuntimeError:
        return None


def source_settings():
    configs = {}
    mode = _merge_sources(configs, DEFAULT_SOURCES) or "git"
    user_path = _user_sources_path()
    if user_path is not None and user_path.is_file():
        mode = _merge_sources(configs, user_path) or mode
    env_path = os.environ.get(ENV_SOURCES, "").strip()
    if env_path:
        path = Path(env_path).expanduser()
        if not path.is_file():
            raise ValueError(f"{ENV_SOURCES} 指向的配置文件不存在 {path}")
        mode = _merge_sources(configs, path) or mode
    if mode not in ("git", "local"):
        raise ValueError('source_mode 仅支持 "git" 或 "local"')
    return mode, configs


def resolved_sources(file: Path | None = None):
    mode, configs = source_settings()
    if file:
        mode = _merge_sources(configs, file) or mode
        if mode not in ("git", "local"):
            raise ValueError('source_mode 仅支持 "git" 或 "local"')
    return mode, configs


def configuration(file: Path | None):
    _, configs = resolved_sources(file)
    return configs


def describe_sources(file: Path | None = None) -> dict:
    mode, configs = resolved_sources(file)
    user_path = _user_sources_path()
    repos = {}
    for key in ("app", "agent"):
        cfg = configs[key]
        local_path = cfg["local_path"]
        repos[key] = {
            "url": cfg["url"],
            "ref": cfg["ref"],
            "local_path": str(local_path),
            "local_exists": local_path.is_dir(),
        }
    return {
        "source_mode": mode,
        "user_config_path": str(user_path) if user_path is not None else None,
        "user_config_exists": bool(user_path is not None and user_path.is_file()),
        "repos": repos,
    }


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


def required(manifest, roles, old_standards=()):
    keys = {contract(manifest["components"][r]["template"])["source_repo"] for r in roles}
    needed = set()
    for r in roles:
        needed.update(contract(manifest["components"][r]["template"])["standards"])
    if needed - set(old_standards) or ("agent" in roles and manifest["components"]["agent"].get("frontend_dir")):
        keys.add("app")
    return sorted(keys)


def snapshot(repo: Path, revision: str, dest: Path, paths: list[str], *, agent: bool = False):
    """Read committed files only, even if tracked environment files are dirty."""
    contents = git(repo, "archive", "--format=zip", revision, "--", *paths, binary=True)
    with ZipFile(BytesIO(contents)) as archive:
        for item in archive.infolist():
            rel = PurePosixPath(item.filename)
            if rel.is_absolute() or ".." in rel.parts or re.search(r"[:\\]", item.filename):
                raise ValueError(f"模板路径非法 {rel}")
            if item.is_dir() or any(blocked(name, agent) for name in rel.parts):
                continue
            if stat.S_ISLNK(item.external_attr >> 16):
                raise ValueError(f"模板包含符号链接 {rel}")
            path = dest / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as output:
                output.write(archive.read(item))
            if os.name != "nt" and (item.external_attr >> 16) & 0o111:
                path.chmod(0o755)


def _check_revision(rev: str, label: str) -> str:
    if not isinstance(rev, str) or not rev or not rev.isprintable() or re.search(r"\s", rev) or rev.startswith("-"):
        raise ValueError(f"无效的 {label} 版本标识 {rev!r}")
    return rev


def _resolve_git_revisions(repo: Path, url: str, revisions: dict[str, str]) -> dict[str, str]:
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q")
    git(repo, "remote", "add", "origin", url)
    shas: dict[str, str] = {}
    fetched_full = False
    for label, rev in revisions.items():
        if not fetched_full:
            try:
                git(repo, "fetch", "--quiet", "--depth", "1", "origin", rev)
            except ValueError:
                git(repo, "fetch", "--quiet", "origin")
                fetched_full = True
            else:
                sha = git(repo, "rev-parse", "--verify", "FETCH_HEAD^{commit}")
                git(repo, "update-ref", f"refs/project-init/{label}", sha)
                shas[label] = sha
                continue
        for candidate in (f"refs/remotes/origin/{rev}^{{commit}}", f"{rev}^{{commit}}"):
            try:
                shas[label] = git(repo, "rev-parse", "--verify", candidate)
                break
            except ValueError:
                continue
        else:
            raise ValueError(f"无法在远端仓库解析 {label} 版本 {rev!r}")
    return shas


def resolve_revisions(repo_key: str, revisions: dict[str, str], configs: dict, work: Path,
                      mode: str, paths: list[str], *, agent: bool = False,
                      paired: tuple[str, ...] = ()) -> tuple[dict[str, Path], dict[str, str], dict]:
    """Export multiple committed revisions of one source repo into isolated temp trees."""
    if mode not in ("local", "git"):
        raise ValueError(f"无效来源模式 {mode}")
    config = configs[repo_key]
    url = config["url"]
    shared = public_url(url)
    checked = {label: _check_revision(rev, label) for label, rev in revisions.items()}
    if mode == "local":
        repo = config["local_path"].resolve()
        if not repo.is_dir() or not (repo / ".git").exists():
            raise ValueError(f"缺少 {repo_key} Git 源仓库 {repo}，请配置 --sources 或切换 --source-mode git")
        shas = {}
        for label, rev in checked.items():
            try:
                shas[label] = git(repo, "rev-parse", "--verify", f"{rev}^{{commit}}")
            except ValueError as exc:
                raise ValueError(f"本地 {repo_key} 仓库找不到提交 {rev!r}，请先 git fetch 或核对提交") from exc
    else:
        repo = work / f"repo-{repo_key}"
        shas = _resolve_git_revisions(repo, url, checked)
    trees: dict[str, Path] = {}
    unique_paths = sorted(set(paths))
    for label, sha in shas.items():
        tree = work / f"tree-{repo_key}-{label}"
        tree.mkdir(parents=True, exist_ok=True)
        snapshot(repo, sha, tree, unique_paths, agent=agent)
        # Only specific public dependency declarations outside the component are compared.
        for name in paired:
            if git(repo, "ls-tree", "--name-only", sha, "--", name) == name:
                snapshot(repo, sha, tree, [name])
        trees[label] = tree
    return trees, shas, {"repo": repo_key, "mode": mode, "url": shared}


def resolve(manifest, roles, configs, work: Path | None, mode, *, use_local_plan=False, old_standards=()):
    """With work=None perform a read-only local plan, never clone or export."""
    results = {}
    repos = manifest["sources"]["repos"]
    ui = "agent" in roles and bool(manifest["components"]["agent"].get("frontend_dir"))
    baseline = manifest["components"].get("frontend", {}).get("source_commit") if ui and "frontend" not in roles else None
    component_keys = {contract(manifest["components"][role]["template"])["source_repo"] for role in roles}
    for key in required(manifest, roles, old_standards=old_standards):
        config = configs[key]
        url, ref = config["url"], config["ref"]
        shared = public_url(url)
        if not isinstance(ref, str) or not re.fullmatch(r"[\w][\w./-]*", ref) or ".." in ref:
            raise ValueError(f"无效来源 ref {key}")
        revision = None
        if mode == "local" or work is not None:
            paths = {contract(manifest["components"][role]["template"])["source_subdir"]
                     for role in roles if contract(manifest["components"][role]["template"])["source_repo"] == key}
            if key == "app":
                if key in component_keys:
                    paths.add("standards")
                if ui:
                    paths.update(("react-frontend-template", "combinations/react-agent"))
            if key == "agent" and ui:
                paths.add("frontend-module")
            pinned = baseline if key == "app" else None
            if mode == "git":
                repo = work / ("clone-" + key)
                revision = _resolve_git_revisions(repo, url, {"target": pinned or ref})["target"]
            else:
                repo = config["local_path"].resolve()
                if not repo.is_dir():
                    raise ValueError(f"缺少 {key} 源目录 {repo}，请用 --sources 配置")
                if (repo / ".git").exists():
                    if pinned:
                        revision = git(repo, "rev-parse", "--verify", f"{pinned}^{{commit}}")
                    elif use_local_plan and key in repos:
                        # Archive the exact commit the user approved, even if HEAD moved.
                        revision = repos[key]["commit"]
                        if not revision:
                            raise ValueError(f"{key} 的来源类型已变化，请重新预览")
                    elif key not in component_keys and key in repos and repos[key].get("commit"):
                        try:
                            revision = git(repo, "rev-parse", "--verify", f"{repos[key]['commit']}^{{commit}}")
                        except ValueError:
                            revision = git(repo, "rev-parse", "--verify", "HEAD")
                    else:
                        revision = git(repo, "rev-parse", "--verify", "HEAD")
                        ref = git(repo, "branch", "--show-current") or "HEAD"
                        if git(repo, "status", "--porcelain"):
                            print(f"WARNING {key} 存在未提交改动，仅导出 HEAD", file=sys.stderr)
                else:
                    if pinned:
                        raise ValueError("追加聊天入口需原宿主 Git 基线，不能改用无版本目录")
                    ref = "directory"
            references = []
            if ui and key == "agent":
                references = ["test-host/package.json"]
            if ui and key == "app":
                references = ["combinations/react-agent/package.json", "combinations/react-agent/package-lock.json"]
            if revision and work is not None:
                tree = work / ("tree-" + key)
                snapshot(repo, revision, tree, sorted(paths), agent=(key == "agent"))
                if ui and key == "agent":
                    snapshot(repo, revision, tree, references)
                repo = tree
            if revision and work is None:
                # A dirty working copy must not make an incomplete Git snapshot look usable.
                for name in sorted(paths) + references:
                    if not git(repo, "ls-tree", "--name-only", revision, "--", name):
                        raise ValueError(f"{key} 所选版本缺少 {name}")
            else:
                for name in sorted(paths) + references:
                    item = repo
                    for segment in Path(name).parts:
                        item /= segment
                        check_path(item)
                    if not (item.is_file() if name in references else item.is_dir()):
                        raise ValueError(f"缺少 {key} 模板文件或目录 {name}")
            results[key] = repo
        record = {"mode": mode, "ref": ref, "url": shared, "commit": revision}
        if key not in repos:
            repos[key] = record
        elif repos[key].get("commit") is None and revision is not None:
            repos[key]["commit"] = revision
        for role in roles:
            part = manifest["components"][role]
            if contract(part["template"])["source_repo"] == key:
                part["source_commit"] = revision
    return results
