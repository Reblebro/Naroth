"""Summarise test result mappings."""


def summary_line(result):
    """Return a short text line for a result mapping with passed, failed, skipped keys."""
    passed = result.get("pass", 0)
    failed = result.get("failed", 0)
    skipped = result.get("skipped", 0)
    total = result.get("total")
    if total is None:
        total = passed + failed + skipped
    return f"{passed} passed, {failed} failed, {skipped} skipped ({total} total)"
