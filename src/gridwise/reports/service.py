import json
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from gridwise.documents.embeddings import Embedder
from gridwise.documents.retrieval import SearchHit, search_chunks
from gridwise.emissions.calculation import (
    CalculationError,
    CalculationTrace,
    Factor,
    calculate_electricity_emissions,
)
from gridwise.emissions.models import EmissionFactor
from gridwise.energy_data.series import Series, get_series
from gridwise.llm import LlmError, Narrator
from gridwise.organizations.models import Organization
from gridwise.reports.models import Report

REPORT_TYPE = "energy_sustainability"

DATA_NOTICE = (
    "This report combines ingested energy observations with a public grid "
    "emission factor. The emissions figure is an estimate, not an audited "
    "inventory."
)
SYNTHETIC_NOTICE = "This report uses synthetic demonstration data, not real measurements."


class ReportError(ValueError):
    """Raised when a report cannot be generated from the given inputs."""


def _format_decimal(value: Decimal) -> str:
    """Plain decimal text without trailing zeros (200.000000 -> 200)."""
    return format(value.normalize(), "f")


@dataclass(frozen=True)
class ReportParameters:
    indicator_id: uuid.UUID
    geography_id: uuid.UUID
    factor_id: uuid.UUID
    guidance_query: str
    start: date | None = None
    end: date | None = None


def _parameters_payload(parameters: ReportParameters) -> dict[str, Any]:
    return {
        "indicator_id": str(parameters.indicator_id),
        "geography_id": str(parameters.geography_id),
        "factor_id": str(parameters.factor_id),
        "guidance_query": parameters.guidance_query,
        "start": parameters.start.isoformat() if parameters.start else None,
        "end": parameters.end.isoformat() if parameters.end else None,
    }


def _narrative_prompt(
    *,
    organization: Organization,
    series: Series,
    total: Decimal,
    unit: str,
    trace: CalculationTrace,
    guidance: list[SearchHit],
) -> str:
    titles = ", ".join(hit.document_title for hit in guidance[:3]) or "none"
    return (
        "Write a 3-4 sentence executive summary for an energy report. "
        "Use ONLY these facts and numbers; do not invent data, factors, or savings.\n"
        f"Organization: {organization.name}\n"
        f"Period: {series.points[0].period_start} to {series.points[-1].period_end}\n"
        f"Total electricity: {total} {unit} across {len(series.points)} observations\n"
        f"Estimated emissions: {trace.result_value} {trace.result_unit}"
        f" ({trace.pollutant}, location-based)\n"
        f"Guidance retrieved: {titles}\n"
        "Mention that the estimate is not an audited inventory."
    )


def _render_markdown(
    *,
    organization: Organization,
    parameters: ReportParameters,
    series: Series,
    total: Decimal,
    unit: str,
    trace: CalculationTrace,
    factor: EmissionFactor,
    guidance: list[SearchHit],
    manifest: dict[str, Any],
    narrative: str | None = None,
) -> str:
    first = series.points[0]
    last = series.points[-1]
    lines = [
        "# Energy & Emissions Report",
        "",
        f"**Organization:** {organization.name}",
        f"**Generated:** {manifest['generated_at']}",
        "",
        f"> **Data notice:** {DATA_NOTICE}"
        + (
            f" {SYNTHETIC_NOTICE}"
            if any(point.observation_status == "synthetic" for point in series.points)
            else ""
        ),
        "",
        "## 1. Executive summary",
        "",
        f"- Total electricity: **{_format_decimal(total)} {unit}** across"
        f" {len(series.points)} observations",
        f"- Estimated emissions: **{_format_decimal(trace.result_value)} {trace.result_unit}**"
        f" ({trace.pollutant}, location-based)",
        "",
    ]
    if narrative:
        lines += [
            "**AI-generated summary** (figures come from the calculation below):",
            "",
            narrative,
            "",
        ]
    lines += [
        "## 2. Scope and reporting period",
        "",
        f"- Indicator: `{parameters.indicator_id}`",
        f"- Geography: `{parameters.geography_id}`",
        f"- Period: {first.period_start} to {last.period_end}",
        "",
        "## 3. Energy observations",
        "",
        "| Period start | Period end | Value | Unit | Status |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| {point.period_start} | {point.period_end} |"
        f" {point.value if point.value is not None else '-'} |"
        f" {point.unit_symbol} | {point.observation_status} |"
        for point in series.points
    ]
    lines += [
        "",
        "## 4. Emissions estimate",
        "",
        f"- Factor: {factor.factor_value} {factor.factor_unit} (`{factor.id}`)",
        f"- Result: **{trace.result_value} {trace.result_unit}**",
        "",
        "Calculation steps:",
        "",
        *[f"{index}. {step}" for index, step in enumerate(trace.steps, start=1)],
        "",
        "Assumptions:",
        "",
        *[f"- {item}" for item in trace.assumptions],
        "",
        "Limitations:",
        "",
        *[f"- {item}" for item in trace.limitations],
        "",
        "## 5. Efficiency guidance",
        "",
    ]
    if guidance:
        for hit in guidance:
            lines += [
                f"### {hit.document_title}",
                "",
                f"- Source: [{hit.document_url}]({hit.document_url})",
                f"- Section: {hit.section_path or '(document root)'}",
                "",
                hit.text,
                "",
            ]
    else:
        lines += ["_No matching guidance was retrieved for this query._", ""]

    lines += [
        "## 6. Sources",
        "",
        f"- Emissions factor: dataset release `{factor.dataset_release_id}`."
        f" {factor.methodology_notes or ''}".rstrip(),
        *[f"- {hit.document_title}: {hit.document_url}" for hit in guidance],
        "",
        "## 7. Reproducibility manifest",
        "",
        "```json",
        json.dumps(manifest, indent=2, sort_keys=True),
        "```",
    ]
    return "\n".join(lines)


def build_report(
    session: Session,
    *,
    organization: Organization,
    parameters: ReportParameters,
    embedder: Embedder,
    narrator: Narrator | None = None,
) -> Report:
    """Generate and stage a report; the caller commits the transaction."""
    series = get_series(
        session,
        indicator_id=parameters.indicator_id,
        geography_id=parameters.geography_id,
        start=parameters.start,
        end=parameters.end,
    )
    if not series.points:
        raise ReportError("No observations found for the requested series")

    units = {point.unit_symbol for point in series.points}
    if len(units) != 1:
        raise ReportError(f"Series mixes units: {', '.join(sorted(units))}")
    unit = units.pop()

    values = [point.value for point in series.points if point.value is not None]
    if not values:
        raise ReportError("Series has no numeric values")
    total = sum(values, Decimal("0"))

    factor = session.get(EmissionFactor, parameters.factor_id)
    if factor is None:
        raise ReportError("Emission factor not found")

    try:
        trace = calculate_electricity_emissions(
            consumption=total,
            consumption_unit=unit,
            factor=Factor(
                value=factor.factor_value,
                unit=factor.factor_unit,
                pollutant=factor.pollutant,
                factor_type=factor.factor_type,
            ),
        )
    except CalculationError as exc:
        raise ReportError(str(exc)) from exc
    guidance = search_chunks(session, parameters.guidance_query, embedder=embedder, limit=5)

    narrative: str | None = None
    if narrator is not None:
        try:
            narrative = narrator(
                _narrative_prompt(
                    organization=organization,
                    series=series,
                    total=total,
                    unit=unit,
                    trace=trace,
                    guidance=guidance,
                )
            ).strip()
        except LlmError:
            narrative = None

    manifest: dict[str, Any] = {
        "report_type": REPORT_TYPE,
        "parameters": _parameters_payload(parameters),
        "organization_id": str(organization.id),
        "factor_id": str(factor.id),
        "factor_unit": factor.factor_unit,
        "dataset_release_ids": sorted({str(point.dataset_release_id) for point in series.points}),
        "calculation_engine_version": trace.engine_version,
        "embedding_model": embedder.name,
        "llm_narrative": narrative is not None,
        "generated_at": datetime.now(UTC).isoformat(),
    }

    report = Report(
        organization_id=organization.id,
        report_type=REPORT_TYPE,
        parameters=_parameters_payload(parameters),
        artifact=_render_markdown(
            organization=organization,
            parameters=parameters,
            series=series,
            total=total,
            unit=unit,
            trace=trace,
            factor=factor,
            guidance=guidance,
            manifest=manifest,
            narrative=narrative,
        ),
        reproducibility_manifest=manifest,
    )
    session.add(report)
    return report
