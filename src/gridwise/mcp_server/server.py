import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from mcp.server.mcpserver import MCPServer
from sqlalchemy.orm import Session

from gridwise.config import get_settings
from gridwise.db import get_session_factory
from gridwise.documents.embeddings import get_embedder
from gridwise.documents.retrieval import search_chunks
from gridwise.emissions.calculation import Factor
from gridwise.emissions.calculation import calculate_electricity_emissions as calculate
from gridwise.emissions.models import EmissionFactor
from gridwise.energy_data.series import get_series
from gridwise.identity.models import ApiKey
from gridwise.identity.service import resolve_api_key
from gridwise.organizations.models import Organization
from gridwise.reports.models import Report

mcp: MCPServer = MCPServer(
    "GridWise",
    instructions=(
        "Read-only energy, emissions, and efficiency-guidance tools. "
        "The server must be started with GRIDWISE_API_KEY set to an organization API key."
    ),
)


def _parse_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _authenticate(session: Session) -> tuple[ApiKey, Organization]:
    plaintext = get_settings().api_key
    if not plaintext:
        raise ValueError("GRIDWISE_API_KEY is not set")
    api_key = resolve_api_key(session, plaintext)
    if api_key is None:
        raise ValueError("Invalid API key")
    organization = session.get(Organization, api_key.organization_id)
    if organization is None:
        raise ValueError("Organization not found")
    return api_key, organization


@mcp.tool()
def get_energy_series(
    indicator_id: str,
    geography_id: str,
    start: str | None = None,
    end: str | None = None,
) -> dict[str, Any]:
    """Retrieve an energy series for an indicator and geography, optionally bounded by ISO dates."""
    with get_session_factory()() as session:
        _authenticate(session)
        series = get_series(
            session,
            indicator_id=uuid.UUID(indicator_id),
            geography_id=uuid.UUID(geography_id),
            start=_parse_date(start),
            end=_parse_date(end),
        )
    return {
        "indicator_id": str(series.indicator_id),
        "geography_id": str(series.geography_id),
        "points": [
            {
                "period_start": point.period_start.isoformat(),
                "period_end": point.period_end.isoformat(),
                "value": str(point.value) if point.value is not None else None,
                "unit": point.unit_symbol,
                "status": point.observation_status,
            }
            for point in series.points
        ],
    }


@mcp.tool()
def calculate_electricity_emissions(consumption: str, unit: str, factor_id: str) -> dict[str, Any]:
    """Estimate electricity emissions from a consumption quantity and an emission-factor id."""
    with get_session_factory()() as session:
        _authenticate(session)
        factor_row = session.get(EmissionFactor, uuid.UUID(factor_id))
        if factor_row is None:
            raise ValueError("Emission factor not found")
        trace = calculate(
            consumption=Decimal(consumption),
            consumption_unit=unit,
            factor=Factor(
                value=factor_row.factor_value,
                unit=factor_row.factor_unit,
                pollutant=factor_row.pollutant,
                factor_type=factor_row.factor_type,
            ),
        )
    return {
        "input_value": str(trace.input_value),
        "input_unit": trace.input_unit,
        "normalized_value": str(trace.normalized_value),
        "normalized_unit": trace.normalized_unit,
        "factor_value": str(trace.factor_value),
        "factor_unit": trace.factor_unit,
        "pollutant": trace.pollutant,
        "result_value": str(trace.result_value),
        "result_unit": trace.result_unit,
        "steps": list(trace.steps),
        "assumptions": list(trace.assumptions),
        "limitations": list(trace.limitations),
        "engine_version": trace.engine_version,
    }


@mcp.tool()
def search_efficiency_guidance(query: str, limit: int = 5) -> dict[str, Any]:
    """Search ingested public efficiency guidance using hybrid retrieval."""
    with get_session_factory()() as session:
        _authenticate(session)
        hits = search_chunks(session, query, embedder=get_embedder(), limit=limit)
    return {
        "query": query,
        "hits": [
            {
                "chunk_id": str(hit.chunk_id),
                "document_id": str(hit.document_id),
                "document_title": hit.document_title,
                "document_url": hit.document_url,
                "section_path": hit.section_path,
                "text": hit.text,
                "dense_score": hit.dense_score,
                "lexical_score": hit.lexical_score,
                "fused_score": hit.fused_score,
            }
            for hit in hits
        ],
    }


@mcp.tool()
def get_report(report_id: str) -> dict[str, Any]:
    """Fetch a generated report by id, scoped to the authenticated organization."""
    with get_session_factory()() as session:
        _api_key, organization = _authenticate(session)
        report = session.get(Report, uuid.UUID(report_id))
        if report is None or report.organization_id != organization.id:
            raise ValueError("Report not found")
        return {
            "id": str(report.id),
            "report_type": report.report_type,
            "status": report.status,
            "artifact": report.artifact,
            "reproducibility_manifest": report.reproducibility_manifest,
            "created_at": report.created_at.isoformat(),
        }
