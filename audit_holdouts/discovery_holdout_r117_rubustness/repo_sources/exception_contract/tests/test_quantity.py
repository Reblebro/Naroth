import unittest

from stock.quantity import parse_quantity


class QuantityTests(unittest.TestCase):
    def test_negative_quantity_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_quantity("-2")

    def test_valid_quantity(self):
        self.assertEqual(parse_quantity("4"), 4)

    def test_zero_quantity(self):
        self.assertEqual(parse_quantity("0"), 0)


if __name__ == "__main__":
    unittest.main()
