import unittest

from cart.charges import discount_from_text, subtotal_from_text, tax_from_text


class TaxTests(unittest.TestCase):
    def test_tax_with_thousands_separator(self):
        self.assertEqual(tax_from_text("1,200"), 120)

    def test_discount_plain(self):
        self.assertEqual(discount_from_text("500"), 25)

    def test_subtotal_plain(self):
        self.assertEqual(subtotal_from_text("350"), 350)


if __name__ == "__main__":
    unittest.main()
