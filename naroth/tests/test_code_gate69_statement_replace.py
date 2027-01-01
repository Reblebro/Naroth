import unittest
import code_gate69


class TestCodeGate69StatementReplace(unittest.TestCase):
    SOURCE = "def f(x):\n    y = x + 1\n    if y > 5:\n        return y\n    return x\n"

    def test_return_statement_replaced(self):
        self.assertTrue(code_gate69.verify_statement_replace(
            self.SOURCE, "f", 5, 4, "return x * 2",
            params=["x"], cases=[((3,), 6), ((10,), 11)],
        ))

    def test_if_condition_replaced(self):
        self.assertTrue(code_gate69.verify_statement_replace(
            self.SOURCE, "f", 3, 4, "if y > 10:\n        return y",
            params=["x"], cases=[((3,), 3), ((12,), 13)],
        ))

    def test_assignment_value_replaced(self):
        self.assertTrue(code_gate69.verify_statement_replace(
            self.SOURCE, "f", 2, 4, "y = x * 2",
            params=["x"], cases=[((3,), 6), ((10,), 20)],
        ))

    def test_extra_line_refused(self):
        self.assertFalse(code_gate69.verify_statement_replace(
            self.SOURCE, "f", 5, 4, "return x\nreturn x * 2",
            params=["x"], cases=[((3,), 6)],
        ))

    def test_forbidden_replacement_refused(self):
        self.assertFalse(code_gate69.verify_statement_replace(
            self.SOURCE, "f", 5, 4, "return __import__('os').system('ls')",
            params=["x"], cases=[((3,), 6)],
        ))


if __name__ == "__main__":
    unittest.main()
