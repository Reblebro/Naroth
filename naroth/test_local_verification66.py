import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import local_verification66 as v


def bundle(root, skipped=False):
    count = 29 if skipped else 30
    tests = ''.join(f'    def test_{i}(self):\n        self.assertTrue(True)\n' for i in range(count))
    if skipped:
        tests += "    @unittest.skip('weakened')\n    def test_skipped(self):\n        self.fail()\n"
    (root / 'test_synthesis65.py').write_text('import unittest\nclass T(unittest.TestCase):\n' + tests)
    (root / 'test_chat65.py').write_text('import unittest\n')
    (root / 'test_exploration_chat.py').write_text('import unittest\n')


class LocalVerificationTests(unittest.TestCase):
    def test_skipped_test_fails_watchdog(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); bundle(root, skipped=True)
            with patch.object(v, 'ROOT', root):
                result = v.brain()
            self.assertEqual(result['tests_run'], 30)
            self.assertEqual(result['status'], 'fail')

    def test_complete_passing_bundle_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); bundle(root)
            with patch.object(v, 'ROOT', root):
                result = v.brain()
            self.assertEqual(result['tests_run'], 30)
            self.assertEqual(result['status'], 'pass')


if __name__ == '__main__':
    unittest.main()
