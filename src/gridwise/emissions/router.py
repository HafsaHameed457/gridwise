from fastapi import APIRouter, HTTPException, status

from gridwise.config import get_settings
from gridwise.emissions.calculation import CalculationError, Factor, calculate_electricity_emissions
from gridwise.emissions.models import EmissionFactor
from gridwise.emissions.schemas import CalculationRequest, CalculationResponse
from gridwise.identity.dependencies import OrganizationDep, SessionDep

router = APIRouter(prefix=get_settings().api_v1_prefix, tags=["emissions"])


@router.post("/emissions/calculate", response_model=CalculationResponse)
def calculate_emissions(
    request: CalculationRequest,
    _organization: OrganizationDep,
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

    return CalculationResponse(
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
