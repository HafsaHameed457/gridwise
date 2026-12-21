"""Seed a clearly labelled synthetic Acme Industries demo dataset.

Everything created here is fictional: the organization, the three facilities,
their monthly electricity readings, and the demo emission factor. Public
guidance text is ingested separately from a recorded fixture so retrieval has
something real to search.
"""

import calendar
import hashlib
import math
import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from gridwise.documents.embeddings import Embedder
from gridwise.documents.ingestion import ingest_text_document
from gridwise.emissions.egrid import LB_TO_KG
from gridwise.emissions.models import EmissionFactor
from gridwise.energy_data.models import Geography, Indicator, Observation, Unit
from gridwise.identity.api_keys import generate_api_key
from gridwise.identity.models import ApiKey, Membership, Role, User
from gridwise.organizations.models import Organization
from gridwise.sources.models import DatasetRelease, DataSource

DEMO_ORG_SLUG = "acme-industries"
DEMO_YEAR = 2024
CAMX_CO2_RATE_LB_PER_MWH = Decimal("558.5")

FACILITIES: dict[str, Decimal] = {
    "Plant 1 (Assembly)": Decimal("850"),
    "Plant 2 (Paint shop)": Decimal("620"),
    "Plant 3 (Warehouse)": Decimal("310"),
}

GUIDANCE_FIXTURE_TEXT = """# Compressed Air Systems: Efficiency Guidance

Compressed air is often the most expensive form of energy in an industrial
facility. Measure supply and demand before changing equipment.

## Leak detection

Ultrasonic leak detection during non-production hours gives the best signal.
Tag each leak with location, estimated flow, and repair priority.
"""


class DemoAlreadySeeded(RuntimeError):
    """Raised when the Acme Industries demo organization already exists."""


@dataclass(frozen=True)
class DemoSeed:
    organization_id: uuid.UUID
    api_key: str
    indicator_ids: tuple[uuid.UUID, ...]
    geography_id: uuid.UUID
    factor_id: uuid.UUID
    document_id: uuid.UUID


def _monthly_value(base: Decimal, month: int) -> Decimal:
    seasonal = Decimal(str(round(1 + 0.12 * math.sin(month / 12 * 2 * math.pi), 4)))
    growth = Decimal("1") + Decimal("0.01") * month
    return (base * seasonal * growth).quantize(Decimal("0.001"))


def _months(year: int) -> list[tuple[date, date]]:
    return [
        (date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1]))
        for month in range(1, 13)
    ]


def seed_demo(session: Session, embedder: Embedder | None = None) -> DemoSeed:
    existing = session.scalar(select(Organization).where(Organization.slug == DEMO_ORG_SLUG))
    if existing is not None:
        raise DemoAlreadySeeded(f"Organization {DEMO_ORG_SLUG!r} already exists")

    organization = Organization(name="Acme Industries", slug=DEMO_ORG_SLUG)
    user = User(email="demo@acme.example")
    unit = Unit(symbol="MWh", quantity_type="energy", canonical_unit="MWh")
    geography = Geography(
        code="CAMX", name="CAMX (California)", type="egrid_subregion", country_code="US"
    )
    session.add_all([organization, user, unit, geography])
    session.flush()

    session.add(Membership(user_id=user.id, organization_id=organization.id, role=Role.OWNER))
    plaintext, prefix, key_hash = generate_api_key()
    session.add(
        ApiKey(
            user_id=user.id,
            organization_id=organization.id,
            name="demo key",
            prefix=prefix,
            key_hash=key_hash,
        )
    )

    source = DataSource(
        publisher="GridWise demo",
        name="Synthetic Acme Industries electricity data",
        source_type="synthetic",
        official_url="https://example.com/gridwise/demo",
        license_notes="Synthetic data for demonstration only; not real facility measurements.",
        update_policy="static demo dataset",
    )
    session.add(source)
    session.flush()

    periods = _months(DEMO_YEAR)
    values_sample = "\n".join(
        f"{name}:{period.isoformat()}:{_monthly_value(base, index + 1)}"
        for name, base in FACILITIES.items()
        for index, (period, _end) in enumerate(periods)
    )
    release = DatasetRelease(
        data_source_id=source.id,
        external_release_id=f"acme-demo-{DEMO_YEAR}",
        reporting_year=DEMO_YEAR,
        checksum=hashlib.sha256(values_sample.encode()).hexdigest(),
        schema_version="demo-v1",
        status="published",
    )
    session.add(release)
    session.flush()

    indicator_ids: list[uuid.UUID] = []
    for plant_number, (facility, base) in enumerate(FACILITIES.items(), start=1):
        indicator = Indicator(
            source_id=source.id,
            external_code=f"ACME.PLANT{plant_number}.MWH",
            name=f"{facility} electricity",
            definition="Synthetic monthly electricity consumption for demonstration.",
            unit_id=unit.id,
            frequency="monthly",
            geography_level="egrid_subregion",
            metadata_={"data_origin": "synthetic", "facility": facility},
        )
        session.add(indicator)
        session.flush()
        indicator_ids.append(indicator.id)

        for month, (period_start, period_end) in enumerate(periods, start=1):
            session.add(
                Observation(
                    indicator_id=indicator.id,
                    geography_id=geography.id,
                    period_start=period_start,
                    period_end=period_end,
                    value=_monthly_value(base, month),
                    unit_id=unit.id,
                    dataset_release_id=release.id,
                    observation_status="synthetic",
                )
            )

    factor = EmissionFactor(
        dataset_release_id=release.id,
        geography_id=geography.id,
        reporting_year=DEMO_YEAR,
        pollutant="CO2",
        factor_value=CAMX_CO2_RATE_LB_PER_MWH * LB_TO_KG,
        factor_unit="kg CO2/MWh",
        factor_type="location-based grid average",
        methodology_notes=(
            "Demo factor: eGRID SRL fixture rate for CAMX converted from lb/MWh to kg/MWh. "
            "Not a current official eGRID value."
        ),
        source_record_id="eGRID:demo:CAMX:CO2",
    )
    session.add(factor)

    document = ingest_text_document(
        session,
        publisher="U.S. Department of Energy (demo excerpt)",
        title="Compressed Air Systems: Efficiency Guidance",
        url="https://example.com/gridwise/demo/compressed-air",
        document_type="guidance",
        text=GUIDANCE_FIXTURE_TEXT,
        embedder=embedder,
    )
    session.flush()

    return DemoSeed(
        organization_id=organization.id,
        api_key=plaintext,
        indicator_ids=tuple(indicator_ids),
        geography_id=geography.id,
        factor_id=factor.id,
        document_id=document.id,
    )
