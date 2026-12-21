"""Build the Windows handoff ZIP from runtime files only."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "dist" / "业务项目初始化工具.zip"


def package(output=OUTPUT):
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for name in ("start.bat", "docs/quickstart.txt"):
            data = (ROOT / name).read_text(encoding="utf-8-sig").replace("\n", "\r\n")
            archive.writestr(name, data.encode("utf-8" if name.endswith(".bat") else "utf-8-sig"))
        for pattern in ("project-init.py", "sources.json", "src/project_init/*.py", "src/project_init/exporters/*.py",
                        "src/project_init/data/sources.default.json", "src/project_init/data/manifests/*.json",
                        "src/project_init/data/templates/deploy/*.yaml", "src/project_init/data/templates/deploy/nginx.conf",
                        "src/project_init/data/templates/frontend/AgentRoute.tsx",
                        "src/project_init/data/templates/scripts/*.ps1", "src/project_init/data/templates/scripts/*.sh",
                        "src/project_init/data/templates/scripts/sync-agent-lock.cjs",
                        "src/project_init/data/templates/legacy/*",
                        "src/project_init/data/templates/mcp/*.md", "src/project_init/data/templates/project/*.md",
                        "src/project_init/data/templates/project/gitignore",
                        "src/project_init/data/templates/project/gitattributes"):
            paths = sorted(ROOT.glob(pattern))
            if not paths:
                raise FileNotFoundError(pattern)
            for path in paths:
                if path.is_symlink() or not path.is_file():
                    raise ValueError(f"无法打包 {path}")
                archive.write(path, path.relative_to(ROOT))
    return output


if __name__ == "__main__":
    print(package())
