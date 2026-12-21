import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel


class QuantityInput(BaseModel):
    value: Decimal
    unit: str


class CalculationRequest(BaseModel):
    electricity_consumption: QuantityInput
    factor_id: uuid.UUID


class CalculationResponse(BaseModel):
    calculation_id: uuid.UUID
    input_value: Decimal
    input_unit: str
    normalized_value: Decimal
    normalized_unit: str
    factor_id: uuid.UUID
    factor_value: Decimal
    factor_unit: str
    pollutant: str
    result_value: Decimal
    result_unit: str
    steps: list[str]
    assumptions: list[str]
    limitations: list[str]
    engine_version: str


class CalculationDetailResponse(BaseModel):
    id: uuid.UUID
    calculation_type: str
    input_payload: dict[str, Any]
    factor_id: uuid.UUID | None
    result_value: Decimal
    result_unit: str
    method_version: str
    assumptions: list[str]
    limitations: list[str]
    created_at: datetime
