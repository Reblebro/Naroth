import unittest

from orders.lines import line_amount


class LineTests(unittest.TestCase):
    def test_order_aggregate(self):
        items = [
            {"unit": 4, "count": 2, "coupon": None},
            {"unit": 3, "count": 3, "coupon": "SAVE5"},
            {"unit": 5, "count": 1, "coupon": None},
        ]
        self.assertEqual(sum(line_amount(item) for item in items), 17)

    def test_plain_line_amount(self):
        self.assertEqual(line_amount({"unit": 4, "count": 2}), 8)

    def test_zero_units(self):
        self.assertEqual(line_amount({"unit": 7, "count": 0}), 0)

    def test_sum_of_empty(self):
        self.assertEqual(sum(line_amount(item) for item in []), 0)


if __name__ == "__main__":
    unittest.main()
