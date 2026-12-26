import unittest
from kinds.kind import kind

class TestKind(unittest.TestCase):
    def test_kind(self):
        self.assertEqual(kind(2), "number")
        self.assertEqual(kind("x"), "text")
        self.assertEqual(kind(3.14), "other")

if __name__ == "__main__":
    unittest.main()
