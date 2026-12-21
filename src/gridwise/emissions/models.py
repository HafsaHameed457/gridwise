import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from gridwise.db import Base


class EmissionFactor(Base):
    """A grid emission factor from a versioned public dataset release."""

    __tablename__ = "emission_factors"
    __table_args__ = (
        UniqueConstraint(
            "dataset_release_id",
            "geography_id",
            "reporting_year",
            "pollutant",
            "factor_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    dataset_release_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("dataset_releases.id", ondelete="CASCADE"), index=True
    )
    geography_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("geographies.id", ondelete="CASCADE"), index=True
    )
    reporting_year: Mapped[int]
    pollutant: Mapped[str] = mapped_column(String(20))
    factor_value: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    factor_unit: Mapped[str] = mapped_column(String(50))
    factor_type: Mapped[str] = mapped_column(String(50))
    methodology_notes: Mapped[str | None] = mapped_column(Text)
    source_record_id: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Calculation(Base):
    """A stored, reproducible emissions calculation."""

    __tablename__ = "calculations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    calculation_type: Mapped[str] = mapped_column(String(50))
    input_payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    factor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("emission_factors.id", ondelete="SET NULL")
    )
    result_value: Mapped[Decimal] = mapped_column(Numeric(30, 10))
    result_unit: Mapped[str] = mapped_column(String(50))
    method_version: Mapped[str] = mapped_column(String(20))
    assumptions: Mapped[list[str]] = mapped_column(JSON)
    limitations: Mapped[list[str]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
