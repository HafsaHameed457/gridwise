import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from gridwise.db import Base


class Unit(Base):
    __tablename__ = "units"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    symbol: Mapped[str] = mapped_column(String(50), unique=True)
    quantity_type: Mapped[str] = mapped_column(String(50))
    canonical_unit: Mapped[str | None] = mapped_column(String(50))
    conversion_definition: Mapped[str | None] = mapped_column(Text)


class Geography(Base):
    __tablename__ = "geographies"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    type: Mapped[str] = mapped_column(String(50))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("geographies.id"))
    country_code: Mapped[str | None] = mapped_column(String(2))


class Indicator(Base):
    __tablename__ = "indicators"
    __table_args__ = (UniqueConstraint("source_id", "external_code"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("data_sources.id", ondelete="CASCADE"), index=True
    )
    external_code: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(200))
    definition: Mapped[str | None] = mapped_column(Text)
    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("units.id"))
    frequency: Mapped[str] = mapped_column(String(20))
    geography_level: Mapped[str | None] = mapped_column(String(50))
    metadata_: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSON)


class Observation(Base):
    __tablename__ = "observations"
    __table_args__ = (
        UniqueConstraint("indicator_id", "geography_id", "period_start", "dataset_release_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    indicator_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("indicators.id", ondelete="CASCADE"), index=True
    )
    geography_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("geographies.id", ondelete="CASCADE"), index=True
    )
    period_start: Mapped[date] = mapped_column(Date, index=True)
    period_end: Mapped[date] = mapped_column(Date)
    value: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("units.id"))
    dataset_release_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("dataset_releases.id", ondelete="CASCADE"), index=True
    )
    observation_status: Mapped[str] = mapped_column(String(20), default="reported")
    source_record_id: Mapped[str | None] = mapped_column(String(100))
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    unit: Mapped[Unit] = relationship()
