import unittest
from weights.parse import weight_grams

class TestParse(unittest.TestCase):
    def test_weight_grams(self):
        self.assertEqual(weight_grams("1,200g"), 1200)


if __name__ == "__main__":
    unittest.main()
