import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from gridwise.db import Base


class DataSource(Base):
    """A public publisher/dataset we ingest from (EIA, EPA eGRID, DOE, FRED, World Bank)."""

    __tablename__ = "data_sources"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    publisher: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(200))
    source_type: Mapped[str] = mapped_column(String(50))
    official_url: Mapped[str] = mapped_column(String(500))
    terms_url: Mapped[str | None] = mapped_column(String(500))
    license_notes: Mapped[str | None] = mapped_column(Text)
    update_policy: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    releases: Mapped[list["DatasetRelease"]] = relationship(
        back_populates="data_source", cascade="all, delete-orphan"
    )


class DatasetRelease(Base):
    """One versioned retrieval of a source dataset."""

    __tablename__ = "dataset_releases"
    __table_args__ = (UniqueConstraint("data_source_id", "external_release_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    data_source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("data_sources.id", ondelete="CASCADE"), index=True
    )
    external_release_id: Mapped[str] = mapped_column(String(200))
    reporting_year: Mapped[int | None]
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checksum: Mapped[str] = mapped_column(String(64))
    schema_version: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    data_source: Mapped[DataSource] = relationship(back_populates="releases")
