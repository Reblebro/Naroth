import unittest
from pathlib import Path
import praxis_repair100 as repair


class CompilerRepairTests(unittest.TestCase):
    def test_compiler_patch_adds_membership_guard(self):
        source = Path("build_report.py").read_text()
        expr = "'cannot open source file' in s"
        out = repair.compiler_patch(source, expr)
        compile(out, "candidate.py", "exec")
        self.assertIn("or ('cannot open source file' in s)", out)
        self.assertIn("'cannot open include file' in s", out)
        namespace = {}
        exec(out, namespace)
        classify = namespace['classify']
        self.assertEqual(classify("cannot open source file: 'main.cpp'", "error"), 'missing_file')
        self.assertEqual(classify("cannot open include file: 'header.h'", "error"), 'missing_file')
        self.assertEqual(classify("cannot open source window", "error"), 'other_error')

    def test_compiler_patch_rejects_other_predicates_and_drift(self):
        source = Path("build_report.py").read_text()
        for expr in ("len(s) == 2", "s == 'x'", "__import__('os') in s"):
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                repair.compiler_patch(source, expr)
        with self.assertRaisesRegex(ValueError, 'compiler baseline changed'):
            repair.compiler_patch(source.replace("cannot open include file", "cannot open other file"),
                                  "'x' in s")


if __name__ == '__main__':
    unittest.main()
