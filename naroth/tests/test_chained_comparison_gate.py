import unittest
import code_gate69


class TestChainedComparisonGate(unittest.TestCase):
    def test_two_operator_chain_validates_and_runs(self):
        source = "def f(x, cap):\n    if not 1 <= x < cap:\n        raise ValueError('bad')\n    return x\n"
        self.assertTrue(code_gate69.verify_function(
            source, "f", ["x", "cap"], [((5, 10), 5)],
            raise_cases=[(((0, 10), "ValueError"))],
            extra_exceptions=["ValueError"],
        ))
        source2 = "def f(x, y, z):\n    return 1 <= x < y <= z\n"
        self.assertTrue(code_gate69.verify(
            source2, "f", ("x", "y", "z"), [((2, 3, 4), True)],
        ))

    def test_chain_with_forbidden_operand_refused(self):
        source1 = "def f(x, cap):\n    x.attr = 1\n    return 1 <= x < cap\n"
        self.assertFalse(code_gate69.verify(
            source1, "f", ("x", "cap"), [((5, 10), True)],
        ))
        source2 = "def f(x, cap):\n    import os\n    return 1 <= x < cap\n"
        self.assertFalse(code_gate69.verify(
            source2, "f", ("x", "cap"), [((5, 10), True)],
        ))
        source3 = "def f(x, cap):\n    return 1 <= x < __import__('os').system('ls')\n"
        self.assertFalse(code_gate69.verify(
            source3, "f", ("x", "cap"), [((5, 10), True)],
        ))


if __name__ == "__main__":
    unittest.main()
