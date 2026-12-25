import unittest

from ledger.cart import discounted_price, line_total, receipt_lines, shipping_fee


class CartTests(unittest.TestCase):
    def test_line_total(self):
        self.assertEqual(line_total(250, 3), 750)

    def test_discounted_price(self):
        self.assertEqual(discounted_price(2000, 10), 1800)

    def test_shipping_fee(self):
        self.assertEqual(shipping_fee(4999), 450)
        self.assertEqual(shipping_fee(5000), 0)

    def test_receipt_lines(self):
        lines = receipt_lines([("Tea", 2000, 1)])
        self.assertEqual(lines[-1], "Total: $24.50")


if __name__ == "__main__":
    unittest.main()
