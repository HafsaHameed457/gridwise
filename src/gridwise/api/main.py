from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

from gridwise import __version__
from gridwise.config import Settings, get_settings
from gridwise.documents.router import router as knowledge_router
from gridwise.emissions.router import router as emissions_router
from gridwise.energy_data.router import router as energy_router
from gridwise.identity.dependencies import OrganizationDep
from gridwise.identity.router import router as identity_router
from gridwise.observability import metrics, observability_middleware
from gridwise.organizations.router import router as organizations_router
from gridwise.reports.router import router as reports_router
from gridwise.sources.router import router as sources_router


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or get_settings()
    app = FastAPI(title=resolved.app_name, version=__version__)
    app.middleware("http")(observability_middleware)
    app.include_router(identity_router)
    app.include_router(organizations_router)
    app.include_router(energy_router)
    app.include_router(emissions_router)
    app.include_router(knowledge_router)
    app.include_router(reports_router)
    app.include_router(sources_router)

    @app.get("/metrics", response_class=PlainTextResponse, include_in_schema=False)
    def read_metrics(_organization: OrganizationDep) -> str:
        return metrics.render_prometheus()

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    def ready() -> dict[str, str]:
        return {"status": "ready"}

    return app


app = create_app()
