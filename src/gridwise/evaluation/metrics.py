from collections.abc import Collection, Sequence


def recall_at_k(retrieved: Sequence[str], expected: Collection[str], k: int) -> float:
    """Fraction of expected items found in the first k retrieved items."""
    expected_set = set(expected)
    if not expected_set:
        return 1.0
    return len(set(retrieved[:k]) & expected_set) / len(expected_set)


def reciprocal_rank(retrieved: Sequence[str], expected: Collection[str]) -> float:
    """1 / rank of the first relevant item, or 0 when none is retrieved."""
    expected_set = set(expected)
    for rank, item in enumerate(retrieved, start=1):
        if item in expected_set:
            return 1.0 / rank
    return 0.0
