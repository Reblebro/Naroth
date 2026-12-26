import unittest
from classify2.mod import classify

class TestClassify(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(classify(-1), "negative")

if __name__ == "__main__":
    unittest.main()
