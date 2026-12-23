"""Deterministic electricity-emissions calculation.

The engine is pure: it takes explicit inputs and a factor, checks units, and
returns a trace. It never fetches data or invents factors.
"""

import uuid
from dataclasses import dataclass
from decimal import Decimal

ENGINE_VERSION = "0.1.0"

_ENERGY_TO_MWH: dict[str, Decimal] = {
    "Wh": Decimal("0.000001"),
    "kWh": Decimal("0.001"),
    "MWh": Decimal("1"),
    "GWh": Decimal("1000"),
    "thousand MWh": Decimal("1000"),
}

_MASS_TO_KG: dict[str, Decimal] = {
    "kg": Decimal("1"),
    "lb": Decimal("0.45359237"),
    "t": Decimal("1000"),
    "tonne": Decimal("1000"),
}


class CalculationError(ValueError):
    """Raised when the inputs are invalid or the units are incompatible."""


@dataclass(frozen=True)
class Factor:
    value: Decimal
    unit: str
    pollutant: str
    factor_type: str = "location-based grid average"


@dataclass(frozen=True)
class CalculationTrace:
    input_value: Decimal
    input_unit: str
    normalized_value: Decimal
    normalized_unit: str
    factor_id: uuid.UUID | None
    factor_value: Decimal
    factor_unit: str
    pollutant: str
    result_value: Decimal
    result_unit: str
    steps: tuple[str, ...]
    assumptions: tuple[str, ...]
    limitations: tuple[str, ...]
    engine_version: str


def normalize_energy_to_mwh(value: Decimal, unit: str) -> Decimal:
    multiplier = _ENERGY_TO_MWH.get(unit.strip())
    if multiplier is None:
        supported = ", ".join(_ENERGY_TO_MWH)
        raise CalculationError(f"Unsupported energy unit {unit!r}; supported: {supported}")
    return value * multiplier


def _normalize_factor_unit(factor_unit: str) -> tuple[Decimal, str]:
    """Return (kg-per-MWh multiplier, pollutant named by the unit)."""
    numerator, separator, denominator = factor_unit.partition("/")
    if not separator:
        raise CalculationError(
            f"Factor unit {factor_unit!r} is not of the form <mass pollutant>/<energy>"
        )

    parts = numerator.split()
    if len(parts) != 2:
        raise CalculationError(f"Factor unit numerator {numerator!r} must be <mass> <pollutant>")
    mass_unit, pollutant = parts
    mass_multiplier = _MASS_TO_KG.get(mass_unit)
    if mass_multiplier is None:
        supported = ", ".join(_MASS_TO_KG)
        raise CalculationError(f"Unsupported mass unit {mass_unit!r}; supported: {supported}")

    energy_multiplier = _ENERGY_TO_MWH.get(denominator.strip())
    if energy_multiplier is None:
        supported = ", ".join(_ENERGY_TO_MWH)
        raise CalculationError(
            f"Unsupported energy unit {denominator.strip()!r} in factor; supported: {supported}"
        )

    return mass_multiplier / energy_multiplier, pollutant


def calculate_electricity_emissions(
    *,
    consumption: Decimal,
    consumption_unit: str,
    factor: Factor,
) -> CalculationTrace:
    """Estimate electricity emissions as consumption x factor, with full trace."""
    if consumption < 0:
        raise CalculationError("Electricity consumption must not be negative")
    if factor.value < 0:
        raise CalculationError("Emission factor must not be negative")

    normalized_consumption = normalize_energy_to_mwh(consumption, consumption_unit)
    factor_multiplier, unit_pollutant = _normalize_factor_unit(factor.unit)
    if unit_pollutant.upper() != factor.pollutant.upper():
        raise CalculationError(
            f"Factor unit names {unit_pollutant!r} but factor pollutant is {factor.pollutant!r}"
        )

    normalized_factor = factor.value * factor_multiplier
    result = normalized_consumption * normalized_factor
    pollutant = factor.pollutant.upper()

    consumption_step = (
        f"Consumption: {consumption} {consumption_unit} -> {normalized_consumption} MWh"
    )
    factor_step = f"Factor: {factor.value} {factor.unit} -> {normalized_factor} kg {pollutant}/MWh"
    result_step = (
        f"Emissions: {normalized_consumption} MWh x {normalized_factor} kg/MWh"
        f" = {result} kg {pollutant}"
    )

    return CalculationTrace(
        input_value=consumption,
        input_unit=consumption_unit,
        normalized_value=normalized_consumption,
        normalized_unit="MWh",
        factor_id=None,
        factor_value=factor.value,
        factor_unit=factor.unit,
        pollutant=pollutant,
        result_value=result,
        result_unit=f"kg {pollutant}",
        steps=(
            consumption_step,
            factor_step,
            result_step,
        ),
        assumptions=(
            "Location-based estimate using a grid-average emission factor.",
            "The factor applies uniformly to all electricity consumed in the period.",
        ),
        limitations=(
            "Not a facility-specific or market-based inventory; actual emissions may differ.",
            "Not audited or suitable for regulatory reporting without verification.",
            "The factor's geography and reporting year must match the consumption period.",
        ),
        engine_version=ENGINE_VERSION,
    )
