import unittest
from pairs.split import first_last

class TestSplit(unittest.TestCase):
    def test_first_last(self):
        self.assertEqual(first_last([1, 2, 3]), 4)
        self.assertEqual(first_last([10, 20, 30, 40]), 50)

if __name__ == "__main__":
    unittest.main()
