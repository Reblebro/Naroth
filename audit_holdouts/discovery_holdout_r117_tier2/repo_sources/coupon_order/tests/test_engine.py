import unittest

from promotions.engine import apply_codes, coupon_total


class EngineTests(unittest.TestCase):
    def test_apply_order(self):
        coupons = [
            {"code": "SAVE10", "value": 10},
            {"code": "SAVE25", "value": 25},
            {"code": "SAVE10B", "value": 10},
        ]
        self.assertEqual(apply_codes(coupons), ["SAVE25", "SAVE10", "SAVE10B"])

    def test_empty_codes(self):
        self.assertEqual(apply_codes([]), [])

    def test_coupon_total(self):
        coupons = [{"code": "A", "value": 4}, {"code": "B", "value": 6}]
        self.assertEqual(coupon_total(coupons), 10)


if __name__ == "__main__":
    unittest.main()
