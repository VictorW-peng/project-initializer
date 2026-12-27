"""Integration tests use configured Git sources, never a developer's working copy."""
from unittest import SkipTest

from project_init.source import configuration


def require_repo(key):
    path = configuration(None)[key]["local_path"]
    if not (path / ".git").exists():
        raise SkipTest(f"需要 {key} 本地 Git 模板源")
    return path
