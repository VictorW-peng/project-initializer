"""Business-facing project creation. Keep the scriptable CLI independent."""
import os
from pathlib import Path
import re
import shutil

from . import assembly, root_assets
from .plan import BASES, CAPABILITIES, ID, MANIFEST, derive_id, project_plan
from .source import source_settings


TYPES = {
    "java-react": ("Java 全栈应用", "React 页面和 Java 后端，适合管理系统、业务平台。"),
    "python-react": ("Python 全栈应用", "React 页面和 Python 后端，适合数据分析平台、AI 应用。"),
    "java-service": ("Java 后端服务", "只提供接口，不含页面，适合独立的 Java 业务服务。"),
    "python-service": ("Python 后端服务", "只提供接口，不含页面，适合数据处理等 Python 服务。"),
    "none": ("仅创建专项服务", "只开发智能体、算法或 AI 工具，下一步选择具体服务。"),
}
EXTRAS = {
    "agent": ("AI 智能体服务（Agent）", "开发智能问答、知识库助手或业务智能体。"),
    "algorithm": ("算法服务（Algorithm）", "把预测、分类、图像识别等算法封装成独立接口。"),
    "mcp": ("AI 工具服务（MCP）", "把业务查询或操作封装成智能体能调用的工具。"),
}


def ask(label, default=""):
    hint = f" [回车使用 {default}]" if default else ""
    return input(f"{label}{hint} > ").strip() or default


def reserved(path):
    if hasattr(os.path, "isreserved"):
        return os.path.isreserved(path)
    return any(Path(part).is_reserved() or re.search(r'[<>:"|?*\x00-\x1f]|[. ]$', part)
               for part in path.parts if part != path.anchor and part not in (".", ".."))


def location(parent, slug):
    while True:
        raw = ask("项目存放目录（只填上级目录）", str(parent)).strip('"')
        try:
            folder = Path(raw).expanduser()
            if not folder.is_absolute() or reserved(folder):
                print(r"请填写完整的目录路径，例如 D:\Projects。")
                continue
            folder = folder.resolve()
            if not next(p for p in (folder, *folder.parents) if p.exists()).is_dir():
                print("上级路径中有同名文件，请换一个目录。")
                continue
        except (OSError, ValueError, RuntimeError, StopIteration):
            print("无法使用这个目录，请检查盘符和路径。")
            continue
        while True:
            slug = ask("项目英文标识（用作文件夹名，例如 quality-system）", slug).lower()
            if len(slug) > 255:
                print("英文标识过长，请换一个简短的名称。")
                slug = ""
                continue
            if re.fullmatch(ID, slug) and not reserved(Path(slug)):
                break
            print("请用英文字母或数字，单词之间可用一个短横线连接，避开系统保留名称。")
            slug = ""
        target = folder / slug
        try:
            assembly.empty_target(target)
        except (OSError, ValueError) as exc:
            print(f"无法使用该项目目录。{exc}\n请更换存放目录或英文标识。")
            parent = folder
            continue
        print(f"项目将创建在 {target}")
        return target


def choose_type(previous):
    print("\n第二步  选择项目类型（单选）")
    for i, key in enumerate(BASES, 1):
        title, detail = TYPES[key]
        print(f"[{i}] {title}\n    {detail}")
    while True:
        value = ask("请输入编号", previous)
        if value in [str(i) for i in range(1, len(BASES) + 1)]:
            return value
        print("请输入 1 到 5 之间的一个编号。")


def choose_extras(base, previous):
    print("\n第三步  选择扩展能力（可多选）")
    for i, key in enumerate(CAPABILITIES, 1):
        title, detail = EXTRAS[key]
        print(f"[{i}] {title}\n    {detail}")
        if key == "agent" and base.endswith("-react"):
            print("    同时在前端集成聊天页面。")
    required = base == "none"
    if required:
        print("专项服务至少选择一项。")
        if previous == "0":
            previous = ""
    else:
        print("[0] 暂不需要，后续可追加能力。")
    while True:
        value = ask("请输入编号，多个用逗号分隔，例如 1,2", previous)
        if not required and value == "0":
            return "0", []
        if re.fullmatch(r"[1-3](?:(?:\s*[,，、]\s*|\s+)[1-3])*", value):
            indices = re.findall(r"[1-3]", value)
            if len(set(indices)) == len(indices):
                return ",".join(indices), [CAPABILITIES[int(i) - 1] for i in indices]
        print("请从 1、2、3 中选择，编号不能重复。" + ("" if required else "暂不需要请单独输入 0。"))


def confirm(target, base, manifest):
    print("\n第四步  确认项目信息")
    print(f"项目名称    {manifest['project']['name']}\n项目目录    {target}\n项目类型    {TYPES[base][0]}")
    print("\n本次生成的模块")
    parts = manifest["components"]
    if "frontend" in parts:
        print("  + React 前端")
    if "backend" in parts:
        print("  +", "Java 后端" if base.startswith("java") else "Python 后端")
    for key in CAPABILITIES:
        if key in parts:
            print("  +", EXTRAS[key][0])
    if manifest["wiring"]["agent"]:
        print("  + AI 聊天页面")
    print("\n同时生成项目开发规范、部署配置、启停脚本和项目状态文档。")
    origin = "Git 仓库" if manifest["sources"]["mode"] == "git" else "本地目录"
    print(f"模板来源    {origin}")
    print("确认后将获取模板，并在本地初始化 Git 仓库。")
    while True:
        choice = ask("[1] 确认创建    [2] 返回修改    [0] 取消创建")
        if choice in ("1", "2", "0"):
            return choice
        print("请输入 1、2 或 0。")


def run():
    print("========== 业务项目初始化工具 ==========")
    if not shutil.which("git"):
        print("未找到 Git。请安装 Git for Windows 并将 Git 加入 PATH，再重新打开工具。")
        return 1
    try:
        mode, configs = source_settings()
        if mode not in ("git", "local"):
            raise ValueError('source_mode 只能填写 "git" 或 "local"。')
    except (OSError, ValueError) as exc:
        print(f"无法读取模板配置，请检查 start.bat 同目录下的 sources.json。\n{exc}")
        return 1
    name = kind = extras = ""
    target = None
    while True:
        print("\n第一步  填写项目信息")
        while True:
            name = ask("项目名称（例如 质量管理系统）", name)
            if name.isprintable() and name:
                break
            print("请输入项目名称。")
            name = ""
        parent = target.parent if target else Path.home() / "Projects"
        slug = target.name if target else derive_id(name, Path(".")) or ""
        target = location(parent, slug)
        kind = choose_type(kind)
        base = BASES[int(kind) - 1]
        extras, caps = choose_extras(base, extras)
        manifest = project_plan(target, name, base, caps, project_id=target.name, source_mode=mode)
        action = confirm(target, base, manifest)
        if action == "0":
            print("已取消创建。")
            return 0
        if action == "1":
            break

    print("\n第五步  创建项目")
    messages = {
        "sources": "从 Git 获取项目模板" if mode == "git" else "读取本地项目模板",
        "backend": "生成前端和后端工程" if "frontend" in manifest["components"] else "生成后端工程",
        "chat": "集成聊天页面",
        "check": "检查项目完整性",
        "git": "初始化本地 Git 仓库",
        **{key: "生成" + title for key, (title, _) in EXTRAS.items()},
    }

    def progress(stage):
        print(f"正在{messages[stage]}……", flush=True)

    try:
        report = assembly.create(target, manifest, configs, no_commit=False, progress=progress)
    except (OSError, ValueError) as exc:
        print(f"\n项目初始化未完成。{exc}")
        if str(exc).startswith("Git clone"):
            print("请检查网络连接和模板仓库读取权限，必要时联系工具维护人。")
        elif mode == "local" and "源目录" in str(exc):
            print("请检查 sources.json 中对应的 local_path，路径相对于该配置文件。")
        if (target / MANIFEST).is_file():
            print(f"已生成的项目文件保留在 {target}，请先检查该目录。")
        return 1
    print(f"\n项目初始化成功！\n项目位置    {target}")
    print("请先阅读 README.md，再按 docs/STATUS.md 完成配置。")
    print(root_assets.SKILL_HINT)
    for warning in report.warnings:
        if warning.startswith("Git "):
            print(warning)
    return 0


def main():
    try:
        return run()
    except (KeyboardInterrupt, EOFError):
        print("\n已停止操作。")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
