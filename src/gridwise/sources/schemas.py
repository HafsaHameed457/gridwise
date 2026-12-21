import uuid
from datetime import datetime

from pydantic import BaseModel


class DataSourceResponse(BaseModel):
    id: uuid.UUID
    publisher: str
    name: str
    source_type: str
    official_url: str
    status: str
    created_at: datetime


class DatasetReleaseResponse(BaseModel):
    id: uuid.UUID
    data_source_id: uuid.UUID
    external_release_id: str
    reporting_year: int | None
    retrieved_at: datetime
    checksum: str
    schema_version: str
    status: str
    created_at: datetime
