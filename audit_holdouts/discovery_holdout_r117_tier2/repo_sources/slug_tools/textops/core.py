"""Current word helpers."""


def word_count(text):
    """Return the number of words in text."""
    return len([part for part in text.split(" ") if part])
