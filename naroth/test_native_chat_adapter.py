import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import native_chat_adapter as a


class Input:
    def __init__(self, raw):
        self.buffer = io.BytesIO(raw)


class NativeChatAdapterTests(unittest.TestCase):
    def run_main(self, args, stdin=None):
        old = sys.argv
        sys.argv = ['native_chat_adapter.py', *args]
        buf = io.StringIO()
        ctx = patch.object(sys, 'stdin', Input(stdin)) if stdin is not None else contextlib.nullcontext()
        try:
            with ctx, contextlib.redirect_stdout(buf):
                a.main()
        finally:
            sys.argv = old
        return json.loads(buf.getvalue())

    def test_workshop_env_guard_and_main_cli(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('SETH_NATIVE_CHAT_DIR', None)
            self.assertIsNone(a.workshop())
            os.environ['SETH_NATIVE_CHAT_DIR'] = 'relative/path'
            self.assertIsNone(a.workshop())
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for name in ('launch.sh', 'run59.py', 'manifest-v59.json',
                             'expression59.pt', 'body59.pt', 'v54.pt', 'v55.pt'):
                    (root / name).write_bytes(b'fixture')
                os.environ['SETH_NATIVE_CHAT_DIR'] = str(root)
                self.assertEqual(a.workshop(), root)
                (root / 'v55.pt').unlink()
                self.assertIsNone(a.workshop())
        status = self.run_main(['--status'])
        self.assertEqual(status['model'], 'seth-native-experimental')
        self.assertTrue(status['available'])
        self.assertFalse(status['busy'])
        self.assertTrue(status['symbolic_available'])
        supplied = self.run_main([], stdin=json.dumps({'message': 'count odd values in numbers'}).encode())
        self.assertEqual(supplied['status'], 'suggestion')
        self.assertEqual(supplied['method'], 'symbolic65')
        self.assertFalse(supplied['verified'])
        self.assertTrue(supplied['syntax_only'])
        invalid = self.run_main([], stdin=b'{bad')
        self.assertEqual(invalid['status'], 'invalid')


if __name__ == '__main__':
    unittest.main()
