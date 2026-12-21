import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class ReportRequest(BaseModel):
    indicator_id: uuid.UUID
    geography_id: uuid.UUID
    factor_id: uuid.UUID
    guidance_query: str = Field(min_length=1)
    start: date | None = None
    end: date | None = None
    narrative: bool = False


class ReportResponse(BaseModel):
    id: uuid.UUID
    report_type: str
    parameters: dict[str, Any]
    status: str
    artifact: str
    reproducibility_manifest: dict[str, Any]
    created_at: datetime
