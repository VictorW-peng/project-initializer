from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from project_init import doctor, wizard
from project_init.common import read_json, write_json
from project_init.plan import MANIFEST
from project_init.source import configuration


ROOT = Path(__file__).resolve().parents[1]


class WizardTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name) / "我的 项目"
        self.info = ["质量管理系统", str(self.folder), "quality-system"]
        self.settings = Path(work.name) / "sources.json"
        self.enterContext(patch("project_init.source.SETTINGS", self.settings))

    def answer(self, *answers):
        def reply(prompt):
            print(prompt)
            return next(inputs)

        inputs = iter(answers)
        output = StringIO()
        with redirect_stdout(output), patch("builtins.input", reply), \
                patch.object(wizard.assembly, "create", return_value=doctor.Report()) as create:
            self.assertEqual(wizard.main(), 0)
        return output.getvalue(), create

    def test_choices(self):
        for i, base in enumerate(("java-react", "python-react", "java-service", "python-service", "none"), 1):
            with self.subTest(base=base):
                out, create = self.answer(*self.info, str(i), "1，2,3", "1")
                target, plan, _ = create.call_args.args
                self.assertEqual(plan["initializer"], {"created_version": "0.2.0", "current_version": "0.2.0"})
                self.assertIn("check.ps1", out)
                self.assertEqual(target, self.folder / "quality-system")
                self.assertEqual(plan["sources"]["mode"], "git")
                self.assertEqual(plan["project"]["layout"], "monorepo")
                self.assertEqual(plan["project"]["name"], "质量管理系统")
                self.assertEqual("AI 聊天页面" in out, i <= 2)
                self.assertNotIn("monorepo", out)
                for role in ("agent", "algorithm", "mcp"):
                    self.assertIn(role, plan["components"])
                if base == "none":
                    self.assertNotIn("[0] 暂不需要", out)
                    self.assertNotIn("backend", plan["components"])
                else:
                    self.assertEqual(plan["components"]["backend"]["template"], base)

    def test_cancel_is_read_only(self):
        with patch("project_init.assembly.resolve") as resolve:
            out, create = self.answer(*self.info, "1", "0", "", "0")
        self.assertIn("已取消", out)
        self.assertFalse(self.folder.exists())
        resolve.assert_not_called()
        create.assert_not_called()

    def test_configs_resolve_relative_to_their_own_files(self):
        write_json(self.settings, {"app": {"local_path": "local-app"}, "agent": {"ref": "custom"}})
        _, create = self.answer(*self.info, "1", "0", "1")
        self.assertEqual(create.call_args.args[1]["sources"]["mode"], "git")
        self.assertEqual(create.call_args.args[2]["app"]["local_path"], self.settings.parent / "local-app")
        override = self.settings.parent / "other" / "sources.json"
        write_json(override, {"repos": {"agent": {"local_path": "custom-agent"}}})
        repos = configuration(override)
        self.assertEqual(repos["app"]["local_path"], self.settings.parent / "local-app")
        self.assertEqual(repos["agent"]["local_path"], override.parent / "custom-agent")
        self.assertEqual(repos["agent"]["ref"], "custom")

    def test_back_and_edit(self):
        out, create = self.answer(*self.info, "1", "0", "2", "", "", "", "5", "", "0", "3", "1")
        create.assert_called_once()
        target, plan, _ = create.call_args.args
        self.assertEqual(target, self.folder / "quality-system")
        self.assertEqual(list(plan["components"]), ["mcp"])
        self.assertNotIn("React 前端", out.split("第四步")[-1])

    def test_reprompt_and_keep_existing_files(self):
        occupied = self.folder / "quality-system"
        occupied.mkdir(parents=True)
        file = occupied / "business.txt"
        file.write_text("keep")
        out, create = self.answer("", self.info[0], "relative", str(file), str(self.folder),
                                  "../escape", "quality-system", "", "another", "9", "3",
                                  "1,1", "0,1", "4", "0", "1")
        self.assertEqual(file.read_text(), "keep")
        self.assertIn("请更换存放目录", out)
        self.assertEqual(create.call_args.args[0], self.folder / "another")
        self.assertEqual(list(create.call_args.args[1]["components"]), ["backend"])

    def test_git_missing(self):
        output = StringIO()
        with patch.object(wizard.shutil, "which", return_value=None), redirect_stdout(output):
            self.assertEqual(wizard.main(), 1)
        self.assertIn("Git for Windows", output.getvalue())


@unittest.skipUnless(os.name == "nt", "Windows 批处理入口")
class WindowsLauncherTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        self.tool = self.work / "项目 工具"
        shutil.copytree(ROOT / "src/project_init", self.tool / "src/project_init",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copyfile(ROOT / "start.bat", self.tool / "start.bat")
        self.settings = self.tool / "sources.json"
        self.env = dict(os.environ, GIT_ALLOW_PROTOCOL="file", PYTHONPATH="",
                        GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.invalid",
                        GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.invalid")

    def launch(self, answers):
        return subprocess.run(["cmd.exe", "/d", "/c", str(self.tool / "start.bat")],
                              cwd=self.work, env=self.env, input="\n".join(answers) + "\n\n",
                              capture_output=True, encoding="utf-8", timeout=90)

    def test_missing_python(self):
        self.env["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32")
        result = self.launch([])
        self.assertEqual(result.returncode, 1)
        self.assertIn("Python 3.11", result.stdout)

    def test_unavailable_template(self):
        self.env["GIT_ALLOW_PROTOCOL"] = ""
        result = self.launch(["示例项目", str(self.work), "demo", "2", "0", "1"])
        self.assertEqual(result.returncode, 1)
        self.assertIn("模板仓库读取权限", result.stdout)
        self.assertNotIn("Traceback", result.stderr)
        self.assertFalse((self.work / "demo").exists())

    def test_invalid_config_stops_before_prompting(self):
        for content in ('{"source_mode":"offline"}', '{"source_mode":'):
            with self.subTest(content=content):
                self.settings.write_text(content, encoding="utf-8")
                result = self.launch([])
                self.assertEqual(result.returncode, 1)
                self.assertIn("sources.json", result.stdout)
                self.assertNotIn("第一步", result.stdout)
                self.assertNotIn("Traceback", result.stderr)

    def test_missing_local_directory(self):
        write_json(self.settings, {"source_mode": "local", "app": {"local_path": "missing"}})
        result = self.launch(["示例项目", str(self.work), "demo", "2", "0", "1"])
        self.assertEqual(result.returncode, 1)
        self.assertIn("local_path", result.stdout)
        self.assertNotIn("Git clone", result.stdout)
        self.assertFalse((self.work / "demo").exists())

    @unittest.skipUnless(configuration(None)["agent"]["local_path"].is_dir(), "需要本机 Agent 模板")
    def test_local_from_another_directory(self):
        self.env["GIT_ALLOW_PROTOCOL"] = ""
        repo = configuration(None)["agent"]["local_path"]
        write_json(self.settings, {"source_mode": "local", "agent": {"local_path": str(repo)}})
        result = self.launch(["本地智能体", str(self.work), "local-agent", "5", "1", "1"])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("读取本地项目模板", result.stdout)
        manifest = read_json(self.work / "local-agent" / MANIFEST)
        self.assertEqual(manifest["sources"]["mode"], "local")
        self.assertEqual(manifest["sources"]["repos"]["agent"]["mode"], "local")

    @unittest.skipUnless(all((c["local_path"] / ".git").exists() for c in configuration(None).values()),
                         "需要三个本地 Git 模板源")
    def test_start_from_another_directory(self):
        # Route the default URLs to local Git mirrors. No network protocol allowed.
        sources = configuration(None)
        write_json(self.settings, {"source_mode": "git", **{
            key: {"url": config["url"], "ref": config["ref"]} for key, config in sources.items()
        }})
        self.env["GIT_CONFIG_COUNT"] = str(len(sources))
        for i, config in enumerate(sources.values()):
            self.env[f"GIT_CONFIG_KEY_{i}"] = f"url.{config['local_path'].resolve().as_uri()}.insteadOf"
            self.env[f"GIT_CONFIG_VALUE_{i}"] = config["url"]
        result = self.launch(["质量管理系统", str(self.work), "quality-system", "1", "1，2,3", "1"])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("项目初始化成功", result.stdout)
        self.assertIn("$setup-matt-pocock-skills", result.stdout)
        self.assertIn("正在集成聊天页面", result.stdout)
        project = self.work / "quality-system"
        self.assertFalse((project / ".scratch").exists())
        self.assertFalse((project / "docs/agents").exists())
        manifest = read_json(project / MANIFEST)
        self.assertEqual(manifest["initializer"], {"created_version": "0.2.0", "current_version": "0.2.0"})
        self.assertEqual(manifest["sources"]["mode"], "git")
        self.assertEqual(manifest["project"]["name"], "质量管理系统")
        self.assertEqual(set(manifest["components"]), {"backend", "frontend", "agent", "algorithm", "mcp"})
        check = subprocess.run([sys.executable, "-B", str(ROOT / "project-init.py"), "doctor", str(project)],
                               cwd=self.work, env=self.env, capture_output=True, encoding="utf-8")
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)


if __name__ == "__main__":
    unittest.main()
