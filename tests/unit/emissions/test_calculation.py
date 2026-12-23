from decimal import Decimal

import pytest

from gridwise.emissions.calculation import (
    CalculationError,
    Factor,
    calculate_electricity_emissions,
    normalize_energy_to_mwh,
)

CO2_FACTOR = Factor(value=Decimal("0.4"), unit="kg CO2/MWh", pollutant="CO2")


def test_mwh_times_kg_per_mwh() -> None:
    trace = calculate_electricity_emissions(
        consumption=Decimal("125.5"), consumption_unit="MWh", factor=CO2_FACTOR
    )

    assert trace.result_value == Decimal("50.20")
    assert trace.result_unit == "kg CO2"
    assert trace.normalized_value == Decimal("125.5")


def test_kwh_is_normalized_to_mwh() -> None:
    trace = calculate_electricity_emissions(
        consumption=Decimal("125500"), consumption_unit="kWh", factor=CO2_FACTOR
    )

    assert trace.normalized_value == Decimal("125.5")
    assert trace.normalized_unit == "MWh"
    assert trace.result_value == Decimal("50.20")


def test_lb_factor_is_normalized_to_kg() -> None:
    factor = Factor(value=Decimal("1000"), unit="lb CO2/MWh", pollutant="CO2")

    trace = calculate_electricity_emissions(
        consumption=Decimal("1"), consumption_unit="MWh", factor=factor
    )

    assert trace.result_value == Decimal("453.592370")


def test_rejects_power_unit_for_consumption() -> None:
    with pytest.raises(CalculationError):
        calculate_electricity_emissions(
            consumption=Decimal("1"), consumption_unit="MW", factor=CO2_FACTOR
        )


def test_rejects_pollutant_mismatch() -> None:
    factor = Factor(value=Decimal("1"), unit="kg CH4/MWh", pollutant="CO2")

    with pytest.raises(CalculationError):
        calculate_electricity_emissions(
            consumption=Decimal("1"), consumption_unit="MWh", factor=factor
        )


def test_rejects_negative_inputs() -> None:
    with pytest.raises(CalculationError):
        calculate_electricity_emissions(
            consumption=Decimal("-1"), consumption_unit="MWh", factor=CO2_FACTOR
        )


def test_thousand_mwh_is_converted() -> None:
    assert normalize_energy_to_mwh(Decimal("2"), "thousand MWh") == Decimal("2000")
