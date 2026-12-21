from pathlib import Path

from gridwise.evaluation.metrics import recall_at_k, reciprocal_rank
from gridwise.evaluation.runner import evaluate

GOLD = Path(__file__).parents[3] / "data" / "evaluation" / "gold.json"


def test_recall_at_k() -> None:
    assert recall_at_k(["a", "b", "c"], {"b"}, 3) == 1.0
    assert recall_at_k(["a", "b"], {"b", "c"}, 2) == 0.5
    assert recall_at_k(["a"], set(), 1) == 1.0
    assert recall_at_k(["a", "b"], {"c"}, 2) == 0.0


def test_reciprocal_rank() -> None:
    assert reciprocal_rank(["a", "b"], {"a"}) == 1.0
    assert reciprocal_rank(["a", "b"], {"b"}) == 0.5
    assert reciprocal_rank(["a"], {"z"}) == 0.0


def test_gold_cases_all_pass() -> None:
    results = evaluate(GOLD)

    failed = [result for result in results if not result.passed]
    assert results, "gold file has no cases"
    assert not failed, failed
