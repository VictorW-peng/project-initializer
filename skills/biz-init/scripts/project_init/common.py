"""Shared file conventions for template exporters."""
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tomllib

PACKAGE = Path(__file__).resolve().parent
SKILL_ROOT = PACKAGE.parents[1]
DATA = SKILL_ROOT / "assets"
ENVIRONMENTS = ("local", "test", "production")
BLOCKED = {
    ".git", ".scratch", "node_modules", ".venv", ".venv-windows", "target", "dist",
    "coverage", "playwright-report", "test-results", "__pycache__", ".pytest_cache",
    ".ruff_cache", ".mypy_cache", ".runtime", ".startup", ".agent-workspace", ".idea", ".codex-temp",
    ".cache", ".tox", ".storage", "logs", "build", "htmlcov", ".gradle",
}


def resource(name: str) -> Path:
    return DATA / name


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def write_text(path: Path, text: str) -> None:
    original = path.read_bytes() if path.is_file() else b""
    encoding = "utf-8-sig" if original.startswith(b"\xef\xbb\xbf") else "utf-8"
    newline = "\r\n" if b"\r\n" in original else "\n"
    content = text.replace("\r\n", "\n").replace("\n", newline).encode(encoding)
    if content != original or not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def python_project_identity(directory: Path) -> tuple[str, str]:
    """Check the virtual application root before naming a project and during doctor."""
    try:
        project = tomllib.loads(read_text(directory / "pyproject.toml"))["project"]
        packages = tomllib.loads(read_text(directory / "uv.lock"))["package"]
        root, = (pkg for pkg in packages if pkg.get("source") == {"virtual": "."})
        name, version = project["name"], project["version"]
        if (root["name"], root["version"]) != (name, version):
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"{directory.name}/pyproject.toml 与 uv.lock 需包含一致的虚拟根项目名与版本") from exc
    return name, version


def read_json(path: Path) -> dict:
    obj = json.loads(read_text(path))
    if not isinstance(obj, dict):
        raise ValueError(f"{path.name} 必须是 JSON 对象")
    return obj


def write_json(path: Path, data: dict) -> None:
    write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


LEGACY_TEMPLATES = ("java-react", "python-react")
APP_TEMPLATES = (
    "react-frontend", "java-backend", "python-backend", "java-service", "python-service",
)
TEMPLATES = (*APP_TEMPLATES, "agent", *LEGACY_TEMPLATES)


def contract(template: str) -> dict:
    if template not in TEMPLATES:
        raise ValueError(f"未知模板 {template}")
    return read_json(resource(f"manifests/{template}.json"))


def set_env(path: Path, values: dict) -> None:
    body = read_text(path)
    for key, value in values.items():
        line = f"{key}={value}"
        body, n = re.subn(rf"^{re.escape(key)}=.*$", lambda _: line, body, flags=re.M)
        if n > 1:
            raise ValueError(f"{path} 中存在重复配置 {key}")
        if not n:
            body = body.rstrip("\n") + "\n" + line + "\n"
    write_text(path, body)


def blocked(name: str, agent: bool = False) -> bool:
    name = name.casefold()
    if name.startswith(".env"):
        return name != ".env.example" and (agent or name not in {".env." + e for e in ENVIRONMENTS})
    return (name in BLOCKED or (agent and name in {"build.env", "test-host"}) or name in {".coverage", ".ds_store", "id_rsa", "id_ed25519"}
            or name.endswith((".log", ".pyc", ".pyo", ".pid", ".key", ".pfx", ".pem", ".sqlite3")))


def check_path(path: Path) -> None:
    """Reject symlinks and Windows junctions, including dangling links."""
    if os.path.lexists(path):
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"不支持符号链接或重解析点 {path}")


def copy_tree(src: Path, dest: Path, include: list[str] | None = None, *, agent=False, exclude=()) -> None:
    def copy(source, target):
        if blocked(source.name, agent) or (exclude and source.relative_to(src).as_posix() in exclude):
            return
        check_path(source)
        if source.is_dir():
            for child in source.iterdir():
                copy(child, target / child.name)
        elif source.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise ValueError(f"复制目标冲突 {target}")
            shutil.copyfile(source, target)
            if os.name != "nt":
                shutil.copymode(source, target)
        else:
            raise ValueError(f"缺少模板文件或目录 {source}")

    check_path(src)
    if not src.is_dir():
        raise ValueError(f"模板目录不存在 {src}")
    for name in include if include is not None else (p.name for p in src.iterdir()):
        part = src
        for segment in Path(name).parts:
            part /= segment
            check_path(part)
        copy(part, dest / name)
