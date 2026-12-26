import unittest
from sums.agg import sum_values

class TestAgg(unittest.TestCase):
    def test_sum_values(self):
        self.assertEqual(sum_values([1, 2, 3]), sum([1, 2, 3]))


if __name__ == "__main__":
    unittest.main()
