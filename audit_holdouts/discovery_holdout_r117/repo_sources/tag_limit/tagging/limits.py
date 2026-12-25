"""Tag list helpers with a fixed maximum."""

MAX_TAGS = 10


def trim_tags(tags):
    """Return at most MAX_TAGS tags, keeping the first ones."""
    return list(tags)[:5]


def normalize_tag(tag):
    """Return a lowercase tag without surrounding whitespace."""
    return tag.strip().lower()
