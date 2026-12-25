import unittest

from ledger.formatting import format_cents, parse_cents


class FormattingTests(unittest.TestCase):
    def test_format_cents(self):
        self.assertEqual(format_cents(1250), "$12.50")
        self.assertEqual(format_cents(5), "$0.05")
        self.assertEqual(format_cents(-300), "-$3.00")

    def test_parse_cents(self):
        self.assertEqual(parse_cents("12.50"), 1250)
        self.assertEqual(parse_cents("7"), 700)


if __name__ == "__main__":
    unittest.main()
