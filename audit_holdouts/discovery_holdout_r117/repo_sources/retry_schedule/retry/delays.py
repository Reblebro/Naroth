"""Retry delay helpers for a small job runner."""

DEFAULT_BASE_SECONDS = 1


def retry_delays(attempts, base_seconds=DEFAULT_BASE_SECONDS):
    """Return the delay in seconds before each retry attempt."""
    if attempts < 0:
        raise ValueError("attempts must not be negative")
    return [base_seconds * (2 ** index) for index in range(attempts)]


def format_duration(seconds):
    """Return minutes and seconds as a short string."""
    minutes, rest = divmod(seconds, 60)
    return f"{minutes}m {rest}s"
