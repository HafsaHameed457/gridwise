import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from gridwise.config import get_settings
from gridwise.documents.embeddings import get_embedder
from gridwise.identity.dependencies import OrganizationDep, SessionDep
from gridwise.llm import Narrator, get_narrator
from gridwise.reports.models import Report
from gridwise.reports.schemas import ReportRequest, ReportResponse
from gridwise.reports.service import ReportError, ReportParameters, build_report

router = APIRouter(prefix=get_settings().api_v1_prefix, tags=["reports"])

NarratorDep = Annotated[Narrator | None, Depends(get_narrator)]


def _to_response(report: Report) -> ReportResponse:
    return ReportResponse(
        id=report.id,
        report_type=report.report_type,
        parameters=report.parameters,
        status=report.status,
        artifact=report.artifact,
        reproducibility_manifest=report.reproducibility_manifest,
        created_at=report.created_at,
    )


@router.post("/reports", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
def create_report(
    request: ReportRequest,
    organization: OrganizationDep,
    session: SessionDep,
    narrator: NarratorDep,
) -> ReportResponse:
    try:
        report = build_report(
            session,
            organization=organization,
            parameters=ReportParameters(
                indicator_id=request.indicator_id,
                geography_id=request.geography_id,
                factor_id=request.factor_id,
                guidance_query=request.guidance_query,
                start=request.start,
                end=request.end,
            ),
            embedder=get_embedder(),
            narrator=narrator if request.narrative else None,
        )
    except ReportError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc

    session.commit()
    return _to_response(report)


@router.get("/reports/{report_id}", response_model=ReportResponse)
def get_report(
    report_id: uuid.UUID,
    organization: OrganizationDep,
    session: SessionDep,
) -> ReportResponse:
    report = session.get(Report, report_id)
    # 404 rather than 403 so other tenants' ids are not confirmed to exist.
    if report is None or report.organization_id != organization.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    return _to_response(report)
