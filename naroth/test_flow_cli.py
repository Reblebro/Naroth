import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import flow_brief
import function_flow

SOURCE = 'def add(x, y):\n    z = x + y\n    return z\n'


class FlowCliTests(unittest.TestCase):
    def test_flow_brief_main_prints_brief_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'example.py'
            source.write_text(SOURCE)
            stdout = io.StringIO()
            with patch.object(sys, 'argv', ['flow_brief.py', str(source), 'add']), \
                    redirect_stdout(stdout):
                flow_brief.main()
        result = json.loads(stdout.getvalue())
        digest = hashlib.sha256(SOURCE.encode()).hexdigest()
        self.assertEqual(result['format'], 'flow-brief-v1')
        self.assertEqual(result['entry'], 'add')
        self.assertEqual(result['sha256'], digest)
        self.assertEqual(result['source'], SOURCE)
        self.assertEqual(result['value_inputs'], ['x', 'y'])
        self.assertEqual(result['control_inputs'], [])
        self.assertEqual(result['return_inputs'], ['x', 'y'])
        self.assertEqual([node['name'] for node in result['input_nodes']], ['x', 'y'])
        self.assertGreater(len(result['evidence']), 0)
        self.assertEqual(result['calls'], [])
        self.assertFalse(result['executed'])
        self.assertIn('Static syntactic provenance only', result['scope'])

    def test_function_flow_main_prints_flow_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'example.py'
            source.write_text(SOURCE)
            stdout = io.StringIO()
            with patch.object(sys, 'argv', ['function_flow.py', str(source), 'add']), \
                    redirect_stdout(stdout):
                function_flow.main()
        result = json.loads(stdout.getvalue())
        digest = hashlib.sha256(SOURCE.encode()).hexdigest()
        self.assertEqual(result['entry'], 'add')
        self.assertEqual(result['sha256'], digest)
        self.assertEqual(result['value_inputs'], ['x', 'y'])
        self.assertEqual(result['control_inputs'], [])
        self.assertEqual(result['return_inputs'], ['x', 'y'])
        self.assertEqual(result['returned']['kind'], 'operation')
        self.assertEqual(result['returned']['name'], 'add')
        self.assertEqual(result['calls'], [])
        self.assertGreater(result['steps'], 0)
        self.assertFalse(result['executed'])
        self.assertIn('Static syntactic value provenance', result['scope'])


if __name__ == '__main__':
    unittest.main()
