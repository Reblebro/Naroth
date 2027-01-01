import unittest
import code_gate69


class TestCodeGate69GuardReturn(unittest.TestCase):
    def test_two_return_guard_validates_and_runs(self):
        source = "def f(x):\n    if x < 0:\n        return 0\n    return x\n"
        self.assertTrue(code_gate69.verify(
            source, "f", ("x",), [((-1,), 0), ((5,), 5)],
        ))
        source2 = "def f(x):\n    if x < 0:\n        return x * 2\n    return x + 1\n"
        self.assertTrue(code_gate69.verify(
            source2, "f", ("x",), [((-2,), -4), ((5,), 6)],
        ))

    def test_guard_body_assignment_refused(self):
        source = "def f(x):\n    if x < 0:\n        y = 1\n        return y\n    return x\n"
        self.assertFalse(code_gate69.verify(
            source, "f", ("x",), [((5,), 5)],
        ))

    def test_guard_condition_outside_allowlist_refused(self):
        source = "def f(x):\n    if __import__('os').system('ls'):\n        return 0\n    return x\n"
        self.assertFalse(code_gate69.verify(
            source, "f", ("x",), [((5,), 5)],
        ))

    def test_two_guards_refused(self):
        source = "def f(x):\n    if x < 0:\n        return 0\n    if x > 10:\n        return 1\n    return x\n"
        self.assertFalse(code_gate69.verify(
            source, "f", ("x",), [((5,), 5)],
        ))


if __name__ == "__main__":
    unittest.main()
