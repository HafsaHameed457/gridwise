"""Parser for eGRID summary-table rows and storage of their emission factors.

eGRID publishes XLSX workbooks; this module works on a CSV rendering of the
subregion summary table so the logic can be tested against a recorded fixture.
Rates in eGRID are pounds of pollutant per MWh; they are converted to kg here.
"""

import csv
import io
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import Session

from gridwise.emissions.models import EmissionFactor
from gridwise.energy_data.models import Geography
from gridwise.sources.models import DatasetRelease

LB_TO_KG = Decimal("0.45359237")

_REQUIRED_COLUMNS = {"year", "subregion", "subregion_name", "co2_rate_lb_per_mwh"}


class EgridParseError(ValueError):
    """Raised when eGRID rows are malformed or cannot be resolved."""


@dataclass(frozen=True)
class EgridFactor:
    reporting_year: int
    subregion_code: str
    subregion_name: str
    pollutant: str
    factor_value_kg_per_mwh: Decimal


def _require(row: dict[str, str | None], key: str, line: int) -> str:
    value = row.get(key)
    if value is None or not value.strip():
        raise EgridParseError(f"Line {line}: missing {key!r}")
    return value.strip()


def parse_egrid_summary_csv(text: str) -> tuple[EgridFactor, ...]:
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise EgridParseError("Empty eGRID CSV")
    missing = _REQUIRED_COLUMNS - set(reader.fieldnames)
    if missing:
        raise EgridParseError(f"Missing columns: {', '.join(sorted(missing))}")

    factors: list[EgridFactor] = []
    for line, row in enumerate(reader, start=2):
        raw_year = _require(row, "year", line)
        try:
            year = int(raw_year)
        except ValueError as exc:
            raise EgridParseError(f"Line {line}: invalid year {raw_year!r}") from exc

        raw_rate = _require(row, "co2_rate_lb_per_mwh", line)
        try:
            rate = Decimal(raw_rate)
        except InvalidOperation as exc:
            raise EgridParseError(f"Line {line}: invalid rate {raw_rate!r}") from exc
        if rate < 0:
            raise EgridParseError(f"Line {line}: negative rate {rate}")

        factors.append(
            EgridFactor(
                reporting_year=year,
                subregion_code=_require(row, "subregion", line),
                subregion_name=_require(row, "subregion_name", line),
                pollutant="CO2",
                factor_value_kg_per_mwh=rate * LB_TO_KG,
            )
        )
    return tuple(factors)


def store_egrid_factors(
    session: Session,
    *,
    dataset_release: DatasetRelease,
    geography_by_code: Mapping[str, Geography],
    factors: Sequence[EgridFactor],
) -> list[EmissionFactor]:
    """Create EmissionFactor rows, resolving each subregion code to a Geography."""
    stored: list[EmissionFactor] = []
    for factor in factors:
        geography = geography_by_code.get(factor.subregion_code)
        if geography is None:
            raise EgridParseError(f"Unknown eGRID subregion {factor.subregion_code!r}")
        emission_factor = EmissionFactor(
            dataset_release_id=dataset_release.id,
            geography_id=geography.id,
            reporting_year=factor.reporting_year,
            pollutant=factor.pollutant,
            factor_value=factor.factor_value_kg_per_mwh,
            factor_unit=f"kg {factor.pollutant}/MWh",
            factor_type="location-based grid average",
            source_record_id=f"eGRID:{factor.reporting_year}:{factor.subregion_code}:{factor.pollutant}",
            methodology_notes=(
                f"eGRID subregion {factor.subregion_code} ({factor.subregion_name}); "
                "rate converted from lb/MWh to kg/MWh."
            ),
        )
        session.add(emission_factor)
        stored.append(emission_factor)
    return stored
