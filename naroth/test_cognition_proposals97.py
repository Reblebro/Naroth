import ast
import unittest
from pathlib import Path
import cognition_proposals97 as cp


class ProposalValidationTests(unittest.TestCase):
    def test_validate_accepts_safe_predicate(self):
        expr = "len(fields) == 3 and fields[2] == 'kB'"
        root = cp.validate(expr)
        self.assertIsInstance(root, ast.Expression)
        self.assertEqual(ast.unparse(root), expr)

    def test_validate_rejects_unsafe_expression(self):
        expressions = [
            "",
            "len(fields) == " + "1" * 161,
            "__import__('os') == None",
            "len(fields, 1) == 2",
            "fields[__name__] == 1",
            "[x for x in fields]",
            "1.5 == 1",
        ]
        for expr in expressions:
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                cp.validate(expr)

    def test_candidate_text_rewrites_and_behaves(self):
        source = Path("hardware.py").read_text()
        expr = "len(fields) == 3 and fields[2] == 'kB'"
        out = cp.candidate_text(source, expr)
        compile(out, "candidate.py", "exec")
        self.assertIn("if (len(fields) == 3 and fields[2] == 'kB') and fields[0] in", out)
        namespace = {}
        exec(out, namespace)
        self.assertEqual(namespace["memory_values"]("MemTotal: 1024 kB\n"), {"MemTotal": 1024 * 1024})
        self.assertEqual(namespace["memory_values"]("MemTotal: 1024 MB\n"), {})
        self.assertEqual(namespace["memory_values"]("MemTotal: 1024\n"), {})

    def test_candidate_text_rejects_changed_source(self):
        with self.assertRaisesRegex(ValueError, 'source guard changed'):
            cp.candidate_text("def memory_values(text):\n    return {}\n", "len(fields) == 3")

    def test_generate_with_real_checkpoint(self):
        import torch
        import native
        torch.set_num_threads(1)
        model, checkpoint = native.load('seed/best.pt')
        self.assertIn('step', checkpoint)
        text, calls = cp.generate(model, cp.PROMPTS[0], budget=4)
        self.assertIsInstance(text, str)
        self.assertGreaterEqual(calls, 1)
        self.assertLessEqual(calls, 4)
        self.assertNotIn('\x00', text)


if __name__ == '__main__':
    unittest.main()
