from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from gridwise.db import Base
from gridwise.emissions.egrid import (
    LB_TO_KG,
    EgridParseError,
    parse_egrid_summary_csv,
    store_egrid_factors,
)
from gridwise.energy_data.models import Geography
from gridwise.sources.models import DatasetRelease, DataSource

FIXTURE = Path(__file__).parents[2] / "fixtures" / "egrid" / "srl_summary.csv"


def _engine() -> Engine:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def test_parses_fixture_and_converts_lb_to_kg() -> None:
    factors = parse_egrid_summary_csv(FIXTURE.read_text(encoding="utf-8"))

    assert len(factors) == 3
    first = factors[0]
    assert first.subregion_code == "CAMX"
    assert first.reporting_year == 2022
    assert first.pollutant == "CO2"
    assert first.factor_value_kg_per_mwh == Decimal("558.5") * LB_TO_KG


def test_rejects_missing_columns() -> None:
    with pytest.raises(EgridParseError):
        parse_egrid_summary_csv("year,subregion\n2022,CAMX\n")


def test_rejects_invalid_rows() -> None:
    header = "year,subregion,subregion_name,co2_rate_lb_per_mwh\n"
    with pytest.raises(EgridParseError):
        parse_egrid_summary_csv(header + "not-a-year,CAMX,California,558.5\n")
    with pytest.raises(EgridParseError):
        parse_egrid_summary_csv(header + "2022,CAMX,California,-1\n")
    with pytest.raises(EgridParseError):
        parse_egrid_summary_csv(header + "2022,,California,558.5\n")


def test_stores_factors_for_known_geographies() -> None:
    factors = parse_egrid_summary_csv(FIXTURE.read_text(encoding="utf-8"))

    with Session(_engine()) as session:
        source = DataSource(
            publisher="EPA", name="eGRID", source_type="xlsx", official_url="https://epa.gov/egrid"
        )
        geography = Geography(code="CAMX", name="CAMX", type="egrid_subregion", country_code="US")
        session.add_all([source, geography])
        session.flush()
        release = DatasetRelease(
            data_source_id=source.id,
            external_release_id="eGRID2022",
            checksum="c" * 64,
            schema_version="egrid-csv-v1",
        )
        session.add(release)
        session.flush()

        stored = store_egrid_factors(
            session,
            dataset_release=release,
            geography_by_code={"CAMX": geography},
            factors=[factors[0]],
        )
        session.commit()

        assert stored[0].geography_id == geography.id
        assert stored[0].factor_unit == "kg CO2/MWh"
        assert stored[0].reporting_year == 2022

        with pytest.raises(EgridParseError):
            store_egrid_factors(
                session,
                dataset_release=release,
                geography_by_code={},
                factors=[factors[1]],
            )
