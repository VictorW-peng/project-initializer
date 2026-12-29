"""Contract vectors shared by the generator, project runner and template maintainers."""
from pathlib import Path
import json
import unittest

from project_init import startup_contract as contract
from project_init.startup import schema

DOCS = Path(__file__).resolve().parents[1] / 'docs/startup'


def fixture(name):
    return json.loads((DOCS / (name + '.json')).read_text('utf8'))


class StartupV2(unittest.TestCase):
    def test_reject_unavailable_or_unsafe_declarations(self):
        for change in fixture('invalid.cases'):
            doc = fixture('startup.example')
            target = doc
            for key in change['path'][:-1]:
                target = target[key]
            target[change['path'][-1]] = change['value']
            with self.subTest(change=change), self.assertRaises(ValueError):
                contract.parse(json.dumps(doc), 'python-service', schema())
        original = fixture('startup.example')
        self.assertEqual(original, contract.parse(json.dumps(original), 'python-service', schema()))

    def test_shared_loading_examples(self):
        cases = fixture('env.cases')
        for case in cases['valid']:
            self.assertEqual(contract.parse_env(case['text']), case['values'])
            for key, value in case['values'].items():
                self.assertEqual(contract.parse_env(contract.assignment(key, value)), {key: value})
        for text in cases['invalid']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                contract.parse_env(text)
        for arg, proc in [('', None), ('test', 'production'), (None, ''), ('staging', None)]:
            with self.assertRaises(ValueError):
                contract.environment(arg, proc)
        self.assertEqual(contract.environment(None, None), 'local')
        self.assertEqual(contract.effective('K', {'K': ''}, {'K': 'a'}, 'b'), '')
        self.assertEqual(contract.effective('K', {}, {'K': ''}, 'b'), '')
