import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import native

ROWS = [
    ['native', 'encode', ['x'], native.encode('x')],
    ['native', 'decode', [native.encode('hello')], 'hello'],
]


class HarnessTests(unittest.TestCase):
    def load(self):
        saved_fd = os.dup(2)
        old_path = list(sys.path)
        try:
            with patch.object(Path, 'read_text', lambda self, *a, **k: json.dumps(dict(rows=ROWS, regression=False))):
                import selfdev_harness97
            return selfdev_harness97
        finally:
            os.dup2(saved_fd, 2)
            os.close(saved_fd)
            sys.path[:] = old_path

    def test_cases_and_real_regression_groups(self):
        h = self.load()
        with patch.object(h, 'CONFIG', dict(rows=ROWS, regression=False)):
            cases = h.Cases()
            cases.test_first()
            cases.test_second()
            cases.check(ROWS)
        regression = h.Regression()
        with contextlib.redirect_stderr(io.StringIO()):
            regression.test_logs()
            regression.test_build()


if __name__ == '__main__':
    unittest.main()
