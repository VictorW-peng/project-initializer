"""Offline checks for the standard React package and its matching npm lock."""
from pathlib import Path

from .common import check_path, read_json


def read_package(front: Path):
    """Check the source before rewriting its name, or a generated project in place."""
    for name in ("package.json", "package-lock.json"):
        check_path(front / name)
    package = read_json(front / "package.json")
    path = front / "package-lock.json"
    lock = read_json(path)
    packages = lock.get("packages")
    root = packages.get("") if isinstance(packages, dict) else None
    if not isinstance(root, dict):
        raise ValueError(f'{path} 缺少 packages[""]')
    for key in ("name", "version"):
        value = package.get(key)
        if not isinstance(value, str) or not value.strip() or value != lock.get(key) or value != root.get(key):
            raise ValueError(f"{path} 顶层、锁根与 package.json 的 {key} 不一致")
    for key in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
        declared = package.get(key, {})
        locked = root.get(key, {})
        if not isinstance(declared, dict) or not isinstance(locked, dict):
            raise ValueError(f"{path} 或 package.json 的 {key} 必须是对象")
        if declared == locked:
            continue
        raise ValueError(f"{path} 锁根与 package.json 的 {key} 不一致")
    return package, lock


# Agent public module imports, excluding React and React DOM supplied by the host.
CHAT_PACKAGES = {
    "dependencies": ("clsx", "katex", "lucide-react", "mdast-util-find-and-replace",
                     "mdast-util-from-markdown", "mdast-util-gfm", "mdast-util-math",
                     "mermaid", "micromark-extension-gfm", "micromark-extension-llm-math", "prismjs"),
    "devDependencies": ("@types/katex", "@types/prismjs"),
}


def check_chat_dependencies(package, lock):
    for group, names in CHAT_PACKAGES.items():
        for name in names:
            if not package.get(group, {}).get(name) or not lock["packages"].get("node_modules/" + name, {}).get("version"):
                raise ValueError(f"package.json / package-lock.json 缺少聊天依赖 {name}")


def chat_pair(sources):
    """The host and combination are from one snapshot. Never synthesize an npm lock."""
    original = read_package(sources["app"] / "react-frontend-template")
    host = read_json(sources["agent"] / "test-host/package.json")
    if set(host.get("dependencies", {})) != {*CHAT_PACKAGES["dependencies"], "react", "react-dom"}:
        raise ValueError("test-host/package.json 运行依赖已变化，请核对助手和宿主版本")
    combo = sources["app"] / "combinations/react-agent"
    package, lock = read_package(combo)
    check_chat_dependencies(package, lock)
    expected = {**original[0]}
    for group, names in CHAT_PACKAGES.items():
        expected[group] = dict(expected[group])
        for name in names:
            version = host.get(group, {}).get(name)
            if not version or expected[group].setdefault(name, version) != version or package[group].get(name) != version:
                raise ValueError(f"combinations/react-agent/package.json 与宿主或同版 test-host 不匹配 {name}")
    if package != expected:
        raise ValueError("combinations/react-agent/package.json 与标准 React 宿主不匹配")
    return original, (package, lock)


def named_pair(pair, project):
    package, lock = pair
    identity = {"name": project["id"] + "-frontend", "version": project["version"]}
    package.update(identity, description=project["name"])
    lock.update(identity)
    lock["packages"][""].update(identity)
    return package, lock
