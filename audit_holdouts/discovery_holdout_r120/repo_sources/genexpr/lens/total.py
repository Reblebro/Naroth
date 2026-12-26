def total_length(words):
    """Return total character count."""
    return sum(len(w) + 1 for w in words)
