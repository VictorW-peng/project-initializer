"""Command-line entry point for project-init."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

from . import assembly, doctor, root_assets, startup, template_diff
from .common import read_json
from . import environment
from .plan import AGENT_ENTRIES, BACKENDS, BASES, CAPABILITIES, FRONTENDS, derive_id, project_plan, startup_plan
from .source import describe_sources, resolve, resolved_sources


def parser():
    cli = argparse.ArgumentParser(prog="project-init", description="离线装配业务项目")
    sub = cli.add_subparsers(dest="command", required=True)
    new = sub.add_parser("new", help="新建项目")
    new.add_argument("target", nargs="?", metavar="target_dir")
    for key in ("name", "project-id", "version", "config", "public-path"):
        new.add_argument("--" + key)
    new.add_argument("--frontend", choices=FRONTENDS, help="前端基座（默认交互为 react-frontend）")
    new.add_argument("--backend", choices=BACKENDS, help="业务后端（默认交互为 java-backend）")
    new.add_argument("--base", choices=BASES, help="兼容快捷底座选项（与 --frontend/--backend 互斥）")
    new.add_argument("--login-mode", choices=("local", "xinjing"), help="应用登录方式（默认 local）")
    new.add_argument("--database-type", choices=("postgresql", "sqlite", "oracle"))
    new.add_argument("--separate-agent-db", action="store_true", default=None)
    new.add_argument("--layout", choices=("flat", "monorepo"))
    new.add_argument("--capabilities", nargs="+", action="extend", metavar="CAP")
    new.add_argument("--no-commit", action="store_true", default=None)
    new.add_argument("--interactive", action="store_true", help="交互填写缺失参数并确认")
    add = sub.add_parser("add", help="在已生成的单仓中追加能力")
    add.add_argument("capability", choices=CAPABILITIES)
    add.add_argument("--target", type=Path, default=Path.cwd())
    for cmd in (new, add):
        cmd.add_argument("--agent-entry", dest="agent_entries", action="append", choices=AGENT_ENTRIES,
                         help="可重复选择入口，api 表示仅 API，与网页入口互斥")
        cmd.add_argument("--source-mode", choices=("local", "git"))
        cmd.add_argument("--sources", type=Path)
        cmd.add_argument("--dry-run", action="store_true")
        cmd.add_argument("--port", metavar="ROLE=PORT", action="append", default=[])
    local = sub.add_parser("env", help="只读比较本机环境")
    local.add_argument("target", type=Path, nargs="?", default=Path.cwd())
    local.add_argument("--apply", action="store_true")
    local.add_argument("--json", action="store_true")
    check = sub.add_parser("doctor", help="离线只读检查")
    check.add_argument("target", type=Path, nargs="?", default=Path.cwd())
    check.add_argument("--json", action="store_true", help="输出结构化 JSON 结果")
    src_cmd = sub.add_parser("sources", help="查看当前生效的模板来源与仓库地址（输出 JSON）")
    src_cmd.add_argument("--sources", type=Path)
    diff = sub.add_parser("template-diff", help="扫描模板变更、业务侧框架改动与影响面信号（输出 JSON）")
    diff.add_argument("role", help="组件角色，如 frontend、backend、agent、algorithm")
    diff.add_argument("--target", type=Path, default=Path.cwd())
    diff.add_argument("--ref", help="目标分支、tag 或 commit（默认取配置中的 ref）")
    diff.add_argument("--from-commit", help="旧基线 commit（清单缺失时兜底指定）")
    sync = sub.add_parser("template-sync", help="同步无冲突框架文件或按模板权威对齐框架层（输出 JSON）")
    sync.add_argument("role", help="组件角色，如 frontend、backend、agent、algorithm")
    sync.add_argument("--target", type=Path, default=Path.cwd())
    sync.add_argument("--to", required=True, help="目标分支、tag 或 commit")
    sync.add_argument("--from-commit", help="旧基线 commit（清单缺失时兜底指定）")
    sync.add_argument("--dry-run", action="store_true")
    sync.add_argument(
        "--adopt-template",
        action="store_true",
        help="以新版模板为准对齐全部框架层（覆盖/清理业务侧框架改动，仍严格保护业务区、合并区与清单）",
    )
    for cmd in (diff, sync):
        cmd.add_argument("--source-mode", choices=("local", "git"))
        cmd.add_argument("--sources", type=Path)
    fin = sub.add_parser("template-finalize", help="升级验证通过后原子更新项目清单与组件来源元数据（输出 JSON）")
    fin.add_argument("role", help="组件角色，如 frontend、backend、agent、algorithm")
    fin.add_argument("--target", type=Path, default=Path.cwd())
    fin.add_argument("--sources", type=Path)
    fin.add_argument("--verified-resolution", action="append", default=[],
                     help="已人工解决且复验的定制冲突路径，相对项目根，可重复")
    fin.add_argument("--source-mode", choices=("local", "git"))
    fin.add_argument("--commit", required=True, help="已对齐的目标模板完整 40/64 位 commit SHA")
    fin.add_argument("--ref", help="可选：同步更新来源分支/tag 名称")
    fin.add_argument("--dry-run", action="store_true")
    return cli


def parse_ports(items):
    ports = {}
    for item in items:
        key, sep, raw = item.partition("=")
        if not sep or not raw.isascii() or not raw.isdecimal() or key in ports:
            raise ValueError(f"端口应为不重复的 role=port，收到 {item}")
        ports[key] = int(raw)
    return ports


def capabilities(values):
    items = [name for item in values for name in item.replace(",", " ").split()]
    if len(items) == 1 and items[0].lower() in ("none", "无"):
        return []
    return items


def options(args):
    config = read_json(Path(args.config)) if args.config else {}
    keys = {"name", "project_id", "base", "frontend", "backend", "layout", "capabilities",
            "public_path", "version", "source_mode", "sources", "target_dir", "ports", "no_commit", "agent_entries", "login_mode", "database_type", "separate_agent_db"}
    if unknown := config.keys() - keys:
        raise ValueError(f"未知配置项 {sorted(unknown)}")
    if args.sources is None and config.get("sources") is not None:
        if not isinstance(config["sources"], str) or not config["sources"].strip():
            raise ValueError("sources 应为来源配置文件路径或 null")
        config["sources"] = Path(args.config).resolve().parent / config["sources"]
    for key in keys - {"ports", "capabilities"}:
        v = getattr(args, "target" if key == "target_dir" else key)
        if v is not None:
            config[key] = v
    if args.capabilities:
        config["capabilities"] = capabilities(args.capabilities)
    ports = config.setdefault("ports", {})
    if not isinstance(ports, dict):
        raise ValueError("ports 应为角色与整数端口的映射")
    ports.update(parse_ports(args.port))
    has_selection = bool(config.get("base") or config.get("frontend") or config.get("backend") or config.get("capabilities"))
    interactive = args.interactive or (
        sys.stdin.isatty() and not args.config and (not args.name or not args.target or not has_selection)
    )
    if interactive:
        for key, prompt in (("target_dir", "目标目录"), ("name", "项目显示名")):
            if not config.get(key):
                config[key] = input(prompt + " > ").strip()
        if not config.get("base"):
            if not config.get("frontend"):
                config["frontend"] = input(
                    f"前端基座 ({'/'.join(FRONTENDS)}，默认 react-frontend) > "
                ).strip() or "react-frontend"
            if not config.get("backend"):
                config["backend"] = input(
                    f"业务后端 ({'/'.join(BACKENDS)}，默认 java-backend) > "
                ).strip() or "java-backend"
        if "capabilities" not in config:
            raw_caps = input("AI 与专项能力 (agent algorithm，默认无) > ").strip()
            config["capabilities"] = capabilities([raw_caps])
        if ("agent" in config["capabilities"] and "agent_entries" not in config
                and (config.get("frontend") == "react-frontend" or config.get("base") in
                     ("java-react", "python-react", "react-frontend"))):
            entries = input("助手入口 (drawer page panel widget 或仅 api，无后端时启用轻量应用，留空默认纯对话，有应用后端默认侧栏) > ").strip()
            if entries:
                config["agent_entries"] = capabilities([entries])
        if "layout" not in config:
            config["layout"] = input("布局 (monorepo/flat，默认 monorepo) > ").strip() or "monorepo"
    has_selection = bool(config.get("base") or config.get("frontend") or config.get("backend") or config.get("capabilities"))
    if not config.get("target_dir") or not config.get("name") or not has_selection:
        raise ValueError("需指定目标目录、--name 及组件选择（--frontend/--backend/--capabilities 或 --base），可用 --interactive 启动向导")
    raw = Path(config.pop("target_dir")).expanduser().absolute()
    assembly.empty_target(raw)
    target = raw.resolve()
    if interactive and "project_id" not in config and not derive_id(config["name"], target):
        config["project_id"] = input("项目标识 (小写字母开头 ASCII kebab-case) > ").strip()
    mode, sources = resolved_sources(config.pop("sources", None))
    if "source_mode" not in config:
        config["source_mode"] = mode
    no_commit = config.pop("no_commit", False)
    if not isinstance(no_commit, bool):
        raise ValueError("no_commit 应为布尔值")
    storage = config.pop("database_type", None)
    separate = config.pop("separate_agent_db", False)
    plan = project_plan(target, **config)
    if interactive and "application" in plan["wiring"] and "login_mode" not in config:
        config["login_mode"] = input("应用登录方式 (local/xinjing，默认 local) > ").strip() or "local"
        plan = project_plan(target, **config)
    plan["startup"] = startup_plan(plan, storage, separate)
    return target, plan, sources, no_commit, interactive


def preview(root, manifest, roles, configs, mode, *, old_standards=(), **flags):
    # Unfetched Git refs have no commit yet. Keep these placeholders out of the execution manifest.
    plan = deepcopy(manifest)
    sources = resolve(plan, roles, configs, None, mode, old_standards=old_standards)
    if "startup" in plan:
        data = startup.declarations(plan, roles, sources, preview=True)
        requirements = startup.describe(plan, roles, data)
        if flags.get("add"):
            bridge = "agent" in roles and plan["wiring"].get("agent_bridge")
            requirements.update(added_roles=list(roles),
                                new_configuration=["AGENT_BRIDGE_TOKEN", "AGENT_ID", "AGENT_BRIDGE_APP_ID"]
                                if bridge else [],
                                manual_permissions=["business:agent:use", "业务查询权"] if bridge else [])
            if "agent" in roles:
                requirements["session_change"] = "保留应用登录和首管" if bridge else "按装配结果核对登录入口"
                if requirements["agent"].get("database") == "postgresql":
                    requirements["migration"] = "按新增域及框架版本复核，未连接数据库"
        flags["requirements"] = requirements
    print(json.dumps({"target": root.as_posix(), "source_mode": mode, **flags, **plan},
                     ensure_ascii=False, indent=2))
    return plan


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "env":
            root = args.target.resolve()
            plan = doctor.read_manifest(root)
            records = startup.local(root, plan, args.apply)
            changes = [event for r in records.values() for event in r.events]
            print(json.dumps({"changes": changes}, ensure_ascii=False))
            return int(any(r.blocked for r in records.values()))
        if args.command == "sources":
            print(json.dumps(describe_sources(args.sources), ensure_ascii=False, indent=2))
            return 0
        if args.command == "doctor":
            report = doctor.inspect(args.target.resolve())
            if args.json:
                print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
            else:
                report.show()
            return int(bool(report.errors))
        if args.command == "template-diff":
            root = args.target.resolve()
            doctor.read_manifest(root)
            default_mode, configs = resolved_sources(args.sources)
            mode = args.source_mode or default_mode
            result = template_diff.diff_component(
                root, args.role, args.ref, configs, mode, from_commit=args.from_commit,
            )
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        if args.command == "template-sync":
            root = args.target.resolve()
            doctor.read_manifest(root)
            default_mode, configs = resolved_sources(args.sources)
            mode = args.source_mode or default_mode
            result = template_diff.sync_component(
                root, args.role, args.to, configs, mode,
                from_commit=args.from_commit, dry_run=args.dry_run,
                adopt_template=args.adopt_template,
            )
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        if args.command == "template-finalize":
            root = args.target.resolve()
            manifest = doctor.read_manifest(root)
            configs = resolved_sources(args.sources)[1] if "startup" in manifest else None
            result = template_diff.finalize_component(
                root, args.role, args.commit, ref=args.ref, dry_run=args.dry_run,
                configs=configs, mode=args.source_mode or manifest["sources"]["mode"],
                verified_resolution=args.verified_resolution,
            )
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        if args.command == "new":
            root, manifest, configs, no_commit, interactive = options(args)
            if args.dry_run or interactive:
                mode = manifest["sources"]["mode"]
                plan = preview(root, manifest, list(manifest["components"]), configs, mode, commit=not no_commit)
                if args.dry_run or input("按计划创建项目？[y/N] ").strip().lower() not in ("y", "yes"):
                    return 0
                if mode == "local":
                    manifest = plan
            report = assembly.create(root, manifest, configs, no_commit)
            report.show()
            print(f"INFO 已创建 {root}")
            print(r"INFO 阅读 README.md 和 docs/STATUS.md，运行 .\scripts\setup.ps1 或 bash scripts/setup.sh，"
                  "用 check.ps1 或 check.sh 复查。")
            print(f"INFO {root_assets.SKILL_HINT}")
        else:
            ports = parse_ports(args.port)
            if ports.keys() - {args.capability}:
                raise ValueError("add 仅支持覆盖新增能力的端口")
            root = args.target.resolve()
            port = ports.get(args.capability)
            default_mode, configs = resolved_sources(args.sources)
            mode = args.source_mode or default_mode
            if args.dry_run:
                old = doctor.read_manifest(root)
                assembly.require_add_compatible(old, args.capability)
                plan = assembly.additional_plan(old, args.capability, port, args.agent_entries)
                preview(root, plan, [args.capability], configs, mode,
                        old_standards=old["standards"], add=args.capability, commit=False)
            else:
                assembly.add(root, args.capability, port, configs, mode, args.agent_entries)
        return 0
    except (OSError, ValueError, KeyError, TypeError, EOFError) as exc:
        if args.command == "env" and not (isinstance(exc, ValueError) and type(exc) is ValueError):
            print("ERROR 私有配置读取或写入失败，请核对编码、权限和同步记录", file=sys.stderr)
        else:
            print(f"ERROR {exc}", file=sys.stderr)
        return 1
