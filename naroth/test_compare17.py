import sys
import tempfile
import unittest
from pathlib import Path
import compare17


class Compare17Tests(unittest.TestCase):
    def test_load_old_imports_explicit_module(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old_solver.py"
            path.write_text("VALUE = 17\ndef solve(x):\n    return x + 1\n")
            try:
                module = compare17.load_old(path)
                self.assertEqual(module.VALUE, 17)
                self.assertEqual(module.solve(4), 5)
            finally:
                sys.modules.pop("synthesis_baseline", None)

    def test_load_old_raises_for_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(OSError):
                compare17.load_old(Path(tmp) / "missing.py")


if __name__ == '__main__':
    unittest.main()
