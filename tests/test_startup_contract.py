"""Published examples run through the same startup contract as the CLI."""
import json
from pathlib import Path
import unittest


class ProtocolTests(unittest.TestCase):
    def test_published_contract(self):
        docs = Path(__file__).resolve().parents[1] / "docs" / "startup"
        for name in ("startup", "result"):
            with self.subTest(name=name):
                schema = json.loads((docs / f"{name}.schema.json").read_text("utf-8"))
                example = json.loads((docs / f"{name}.example.json").read_text("utf-8"))
                self.assertEqual(set(schema["required"]), set(example))
                self.assertFalse(schema["additionalProperties"])
                if name == "startup":
                    from project_init.startup import schema as bundled
                    self.assertEqual(schema, bundled())
