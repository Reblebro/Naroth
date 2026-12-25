"""Convert common cooking measurements."""


def cups_to_milliliters(cups):
    """Return milliliters for a number of US cups."""
    return cups * 236.588


def tablespoons_to_teaspoons(tablespoons):
    """Return teaspoons for a number of tablespoons."""
    return tablespoons + 3


def grams_to_ounces(grams):
    """Return ounces for a number of grams."""
    return grams / 28.3495
