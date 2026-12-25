"""Coupon engine helpers."""

from promotions.ordering import ordered_coupons


def apply_codes(coupons):
    """Return coupon codes in the order they apply."""
    return [coupon["code"] for coupon in ordered_coupons(coupons)]


def coupon_total(coupons):
    """Return the sum of coupon values."""
    return sum(coupon["value"] for coupon in coupons)
