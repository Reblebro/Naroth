import unittest
from ops.combine import combine

class TestCombine(unittest.TestCase):
    def test_combine(self):
        self.assertEqual(combine(2, 2), 4)

if __name__ == "__main__":
    unittest.main()
