"""Run gold evaluation cases: deterministic calculation/conversion checks and retrieval metrics.

Usage: gridwise-evaluate [--gold data/evaluation/gold.json]
Exits non-zero if any case fails, so it can gate a release.
"""

import argparse
import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from gridwise.emissions.calculation import (
    CalculationError,
    Factor,
    calculate_electricity_emissions,
    normalize_energy_to_mwh,
)
from gridwise.evaluation.metrics import recall_at_k, reciprocal_rank

DEFAULT_GOLD = Path("data/evaluation/gold.json")


@dataclass(frozen=True)
class CaseResult:
    name: str
    passed: bool
    detail: str


def _calculate(case: dict[str, Any]) -> CaseResult:
    try:
        trace = calculate_electricity_emissions(
            consumption=Decimal(case["consumption"]),
            consumption_unit=case["consumption_unit"],
            factor=Factor(
                value=Decimal(case["factor_value"]),
                unit=case["factor_unit"],
                pollutant=case["pollutant"],
            ),
        )
    except CalculationError as exc:
        return CaseResult(case["name"], False, f"error: {exc}")
    passed = (
        trace.result_value == Decimal(case["expected_result"])
        and trace.result_unit == case["expected_unit"]
    )
    return CaseResult(case["name"], passed, f"got {trace.result_value} {trace.result_unit}")


def _convert(case: dict[str, Any]) -> CaseResult:
    try:
        normalized = normalize_energy_to_mwh(Decimal(case["value"]), case["unit"])
    except CalculationError as exc:
        return CaseResult(case["name"], False, f"error: {exc}")
    passed = normalized == Decimal(case["expected"])
    return CaseResult(case["name"], passed, f"got {normalized} MWh")


def _retrieve(case: dict[str, Any]) -> CaseResult:
    expected = set(case["expected"])
    recall = recall_at_k(case["retrieved"], expected, case["k"])
    rank = reciprocal_rank(case["retrieved"], expected)
    passed = recall >= case.get("min_recall", 1.0) and rank >= case.get("min_rr", 0.5)
    return CaseResult(case["name"], passed, f"recall@{case['k']}={recall:.2f} rr={rank:.2f}")


def evaluate(gold: Path) -> list[CaseResult]:
    payload: dict[str, Any] = json.loads(gold.read_text(encoding="utf-8"))
    results: list[CaseResult] = []
    results += [_calculate(case) for case in payload.get("calculation_cases", [])]
    results += [_convert(case) for case in payload.get("conversion_cases", [])]
    results += [_retrieve(case) for case in payload.get("retrieval_cases", [])]
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Run GridWise gold evaluation cases")
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    args = parser.parse_args()

    results = evaluate(args.gold)
    for result in results:
        print(f"{'PASS' if result.passed else 'FAIL'}  {result.name}: {result.detail}")
    passed = sum(1 for result in results if result.passed)
    print(f"{passed}/{len(results)} cases passed")
    raise SystemExit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
