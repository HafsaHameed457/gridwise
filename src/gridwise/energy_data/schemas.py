import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class IndicatorResponse(BaseModel):
    id: uuid.UUID
    source_id: uuid.UUID
    external_code: str
    name: str
    unit_id: uuid.UUID
    frequency: str
    geography_level: str | None


class GeographyResponse(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    type: str
    parent_id: uuid.UUID | None
    country_code: str | None


class SeriesPointResponse(BaseModel):
    period_start: date
    period_end: date
    value: Decimal | None
    unit: str
    observation_status: str


class SeriesResponse(BaseModel):
    indicator_id: uuid.UUID
    geography_id: uuid.UUID
    points: list[SeriesPointResponse]
