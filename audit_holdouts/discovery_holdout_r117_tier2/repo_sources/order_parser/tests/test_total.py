import unittest

from orders.fields import require_positive
from orders.normalize import line_total


class TotalTests(unittest.TestCase):
    def test_line_total_with_quantity(self):
        self.assertEqual(line_total({"price_cents": 250, "quantity": 3}), 750)

    def test_require_positive_ok(self):
        self.assertEqual(require_positive(5, "price_cents"), 5)

    def test_require_positive_rejects_zero(self):
        with self.assertRaises(ValueError):
            require_positive(0, "price_cents")


if __name__ == "__main__":
    unittest.main()
