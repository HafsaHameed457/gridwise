from fastapi import APIRouter

from gridwise.config import get_settings
from gridwise.identity.dependencies import OrganizationDep

router = APIRouter(prefix=get_settings().api_v1_prefix, tags=["identity"])


@router.get("/whoami")
def whoami(organization: OrganizationDep) -> dict[str, str]:
    return {
        "organization_id": str(organization.id),
        "organization_name": organization.name,
    }
