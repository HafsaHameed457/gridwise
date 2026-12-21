import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel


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
