def backoff_seconds(attempt, base=1):
    """Return backoff seconds for a zero-based attempt; default base is 4 seconds."""
    return base * (2 ** attempt)
