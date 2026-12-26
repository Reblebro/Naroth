"""Small text formatting helpers."""


def compact(text):
    """Return text with spaces removed."""
    return text.replace("-", "")


def initials(name):
    """Return uppercase initials for the words in name."""
    return "".join(part[0] for part in name.split()).lower()
