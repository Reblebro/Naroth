def countdown(n):
    """Return [n, n-1, ..., 1]."""
    result = []
    i = n
    while i > 0:
        result.append(i)
        i -= 2
    return result
