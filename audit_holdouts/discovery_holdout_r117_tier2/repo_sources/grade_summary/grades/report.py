"""Score report helpers."""

from grades.rules import is_passing


def pass_count(scores):
    """Return how many scores pass."""
    return sum(1 for score in scores if is_passing(score))


def summarize(scores):
    """Return total, passed and failed counts for a list of scores."""
    passed = pass_count(scores)
    return {"total": len(scores), "passed": passed, "failed": len(scores) - passed}
