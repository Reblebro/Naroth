import unittest

from reports.metrics import count_over, count_under, range_size


class MetricTests(unittest.TestCase):
    def test_count_over_percent_limit(self):
        self.assertEqual(count_over([10, 45, 80], "40%"), 2)

    def test_count_over_plain_limit(self):
        self.assertEqual(count_over([1, 5, 9], 4), 2)

    def test_count_under_plain_limit(self):
        self.assertEqual(count_under([1, 5, 9], 6), 2)

    def test_range_size_plain(self):
        self.assertEqual(range_size(3, 7), 5)


if __name__ == "__main__":
    unittest.main()
