"""Check both launcher forms before loading any template source."""
from pathlib import Path
import subprocess
import sys
import unittest


class LauncherTests(unittest.TestCase):
    def test_selected_interpreter(self):
        scripts = Path(__file__).resolve().parents[1] / "skills/biz-init/scripts"
        for launcher in ("runpy.run_path('cli.py',run_name='__main__')",
                         "runpy.run_module('project_init',run_name='__main__')"):
            for minor in (11, 12, 13, 14):
                with self.subTest(launcher=launcher, minor=minor):
                    code = "import sys,runpy;sys.argv=['cli','--help'];"
                    if minor != 13:
                        code += f"sys.version_info=(3,{minor},0);"
                    result = subprocess.run([sys.executable, "-B", "-c", code + launcher],
                                            cwd=scripts, capture_output=True)
                    self.assertEqual(result.returncode, 0 if minor == 13 else 2)
                    if minor != 13:
                        self.assertIn(b"py -3.13", result.stderr)
                        self.assertIn(b"python3.13", result.stderr)
                        self.assertNotIn(b"Traceback", result.stderr)
