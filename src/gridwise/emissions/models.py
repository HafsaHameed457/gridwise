import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint, func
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
