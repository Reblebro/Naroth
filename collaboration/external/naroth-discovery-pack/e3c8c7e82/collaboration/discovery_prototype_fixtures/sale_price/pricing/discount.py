"""Price discount helpers."""


def sale_price(amount, percent=20):
    return amount - amount * percent // 100
