import unittest
from classify.mod import classify

class TestClassify(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(classify(-3), "negative")


if __name__ == "__main__":
    unittest.main()
