import unittest

import billing.fees as pricing_rules


class FeeTests(unittest.TestCase):
    def test_zero_amount_has_no_fee(self):
        self.assertEqual(pricing_rules.late_fee(0), 0)

    def test_small_amount_has_no_fee(self):
        self.assertEqual(pricing_rules.late_fee(9), 0)

    def test_standard_late_fee(self):
        self.assertEqual(pricing_rules.late_fee(100), 5)


if __name__ == "__main__":
    unittest.main()
