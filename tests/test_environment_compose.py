from pathlib import Path
import unittest

from project_init.compose import compose, file_override
from project_init.plan import project_plan, startup_plan


class ComposeInputs(unittest.TestCase):
    def test_bridge_can_come_from_service_file(self):
        for base in ("java-react", "python-react"):
            plan = project_plan(Path("bridge"), "Bridge", base, ["agent"])
            plan["startup"] = startup_plan(plan)
            for env in ("production", "local"):
                content = compose(plan, env)
                with self.subTest(base=base, env=env):
                    self.assertNotIn("${AGENT_BRIDGE_BASE_URL", content)
                    self.assertEqual(content.count("AGENT_BRIDGE_BASE_URL:\n"), 1)
                    self.assertIn("AGENT_BRIDGE_BASE_URL:\n", content.split("\n  agent:\n")[1])
                    self.assertNotIn("AGENT_BRIDGE_BASE_URL", file_override("agent"))
                    self.assertIn("AGENT_ENV_FILE", file_override("agent"))
                    if env == "local":
                        self.assertIn("../services/agent/.env.local:/run/config/local.env:ro", content)
