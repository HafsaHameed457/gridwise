"""Pull EIA electricity operational data into the database.

Usage: gridwise-pull-eia [--start 2015-01] [--end 2025-12]
"""

import argparse
from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from gridwise.db import get_session_factory
from gridwise.sources.connectors.eia import fetch_eia_v2
from gridwise.sources.ingestion import ingest_eia_payload
from gridwise.sources.jobs import run_ingestion_job
from gridwise.sources.models import DataSource

PATH = "electricity/electric-power-operational-data/data/"
PAGE_SIZE = 5000
RELEASE_ID = "eia-elec-2015-2025"


def fetch_all(start: str, end: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    offset = 0
    while True:
        payload = fetch_eia_v2(
            PATH,
            params={
                "frequency": "monthly",
                "data[0]": "generation",
                "facets[sectorid][]": "1",
                "facets[fueltypeid][]": "ALL",
                "start": start,
                "end": end,
                "sort[0][column]": "period",
                "sort[0][direction]": "asc",
                "length": str(PAGE_SIZE),
                "offset": str(offset),
            },
        )
        page = payload["response"]["data"]
        records.extend(page)
        if len(page) < PAGE_SIZE:
            return records
        offset += PAGE_SIZE


def get_or_create_source(session: Session) -> DataSource:
    source = session.scalar(select(DataSource).where(DataSource.name == "EIA electricity"))
    if source is None:
        source = DataSource(
            publisher="U.S. Energy Information Administration",
            name="EIA electricity",
            source_type="api",
            official_url="https://www.eia.gov/opendata/",
        )
        session.add(source)
        session.flush()
    return source


def ingest_records(
    session: Session, source: DataSource, records: list[dict[str, Any]]
) -> tuple[int, int]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    names: dict[str, str] = {}
    for record in records:
        location = record.get("location")
        if location:
            grouped[location].append(record)
            names[location] = str(record.get("stateDescription", location))

    inserted = skipped = 0
    for location, location_records in sorted(grouped.items()):
        result = ingest_eia_payload(
            session,
            {"response": {"frequency": "monthly", "data": location_records}},
            source=source,
            indicator_code=f"EIA.ELEC.{location}.1.ALL.GENERATION",
            indicator_name=f"{names[location]} electric utility generation",
            geography_code=location,
            geography_name=names[location],
            unit_symbol="thousand MWh",
            quantity_type="energy",
            value_field="generation",
            external_release_id=RELEASE_ID,
        )
        inserted += result.inserted
        skipped += result.skipped
    return inserted, skipped


def main() -> None:
    parser = argparse.ArgumentParser(description="Pull EIA electricity data")
    parser.add_argument("--start", default="2015-01")
    parser.add_argument("--end", default="2025-12")
    args = parser.parse_args()

    records = fetch_all(args.start, args.end)
    with get_session_factory()() as session:
        source = get_or_create_source(session)
        job = run_ingestion_job(
            session,
            source=source,
            job_type="eia_electricity_pull",
            run=lambda: ingest_records(session, source, records),
        )
    print(
        f"job {job.id}: {job.status} inserted={job.records_inserted} skipped={job.records_skipped}"
    )


if __name__ == "__main__":
    main()
