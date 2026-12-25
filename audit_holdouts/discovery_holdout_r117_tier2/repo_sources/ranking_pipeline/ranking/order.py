"""Rank ordering helpers."""

from ranking.formatting import rank_label


def rank_rows(records):
    """Return rank labels ordered by score from high to low."""
    ordered = sorted(records, key=lambda item: -item["score"])
    return [rank_label(index, item.get("title")) for index, item in enumerate(ordered, 1)]
