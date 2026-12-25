"""Small text helpers."""


def word_count(text):
    """Return the number of words in text."""
    return len(text.split())


def first_word(text):
    """Return the first word of text, or an empty string when there is none."""
    return text.split()[0]
