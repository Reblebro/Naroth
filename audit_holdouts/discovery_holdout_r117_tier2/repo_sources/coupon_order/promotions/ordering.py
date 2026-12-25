"""Coupon ordering helpers."""


def ordered_coupons(coupons):
    """Return coupons sorted by highest value first, then by code."""
    return sorted(coupons, key=lambda item: (item["value"], item["code"]))
