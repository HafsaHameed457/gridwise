import uuid

from fastapi import APIRouter, HTTPException, status

from gridwise.config import get_settings
from gridwise.emissions.calculation import CalculationError, Factor, calculate_electricity_emissions
from gridwise.emissions.models import Calculation, EmissionFactor
from gridwise.emissions.schemas import (
    CalculationDetailResponse,
    CalculationRequest,
    CalculationResponse,
)
from gridwise.identity.dependencies import OrganizationDep, SessionDep

router = APIRouter(prefix=get_settings().api_v1_prefix, tags=["emissions"])


@router.post("/emissions/calculate", response_model=CalculationResponse)
def calculate_emissions(
    request: CalculationRequest,
    organization: OrganizationDep,
    session: SessionDep,
) -> CalculationResponse:
    factor_row = session.get(EmissionFactor, request.factor_id)
    if factor_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Emission factor not found"
        )

    try:
        trace = calculate_electricity_emissions(
            consumption=request.electricity_consumption.value,
            consumption_unit=request.electricity_consumption.unit,
            factor=Factor(
                value=factor_row.factor_value,
                unit=factor_row.factor_unit,
                pollutant=factor_row.pollutant,
                factor_type=factor_row.factor_type,
            ),
        )
    except CalculationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc

    calculation = Calculation(
        organization_id=organization.id,
        calculation_type="electricity_emissions",
        input_payload={
            "electricity_consumption": {
                "value": str(request.electricity_consumption.value),
                "unit": request.electricity_consumption.unit,
            },
            "factor_id": str(factor_row.id),
        },
        factor_id=factor_row.id,
        result_value=trace.result_value,
        result_unit=trace.result_unit,
        method_version=trace.engine_version,
        assumptions=list(trace.assumptions),
        limitations=list(trace.limitations),
    )
    session.add(calculation)
    session.commit()

    return CalculationResponse(
        calculation_id=calculation.id,
        input_value=trace.input_value,
        input_unit=trace.input_unit,
        normalized_value=trace.normalized_value,
        normalized_unit=trace.normalized_unit,
        factor_id=factor_row.id,
        factor_value=trace.factor_value,
        factor_unit=trace.factor_unit,
        pollutant=trace.pollutant,
        result_value=trace.result_value,
        result_unit=trace.result_unit,
        steps=list(trace.steps),
        assumptions=list(trace.assumptions),
        limitations=list(trace.limitations),
        engine_version=trace.engine_version,
    )


@router.get(
    "/emissions/calculations/{calculation_id}",
    response_model=CalculationDetailResponse,
)
def get_calculation(
    calculation_id: uuid.UUID,
    organization: OrganizationDep,
    session: SessionDep,
) -> CalculationDetailResponse:
    calculation = session.get(Calculation, calculation_id)
    # 404 rather than 403 so other tenants' ids are not confirmed to exist.
    if calculation is None or calculation.organization_id != organization.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Calculation not found")

    return CalculationDetailResponse(
        id=calculation.id,
        calculation_type=calculation.calculation_type,
        input_payload=calculation.input_payload,
        factor_id=calculation.factor_id,
        result_value=calculation.result_value,
        result_unit=calculation.result_unit,
        method_version=calculation.method_version,
        assumptions=calculation.assumptions,
        limitations=calculation.limitations,
        created_at=calculation.created_at,
    )
