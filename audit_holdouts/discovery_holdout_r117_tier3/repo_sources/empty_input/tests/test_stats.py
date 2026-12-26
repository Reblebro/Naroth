import unittest

from stats.aggregate import average, spread


class StatsTests(unittest.TestCase):
    def test_average_empty(self):
        self.assertEqual(average([]), 0)

    def test_average_values(self):
        self.assertEqual(average([2, 4]), 3)

    def test_average_single(self):
        self.assertEqual(average([5]), 5)

    def test_spread(self):
        self.assertEqual(spread([1, 4, 9]), 8)


if __name__ == "__main__":
    unittest.main()
