from gridwise.identity.models import Role

_ROLE_RANK: dict[Role, int] = {Role.MEMBER: 0, Role.ADMIN: 1, Role.OWNER: 2}


def role_at_least(role: Role, minimum: Role) -> bool:
    """Return True when role has at least the privileges of minimum."""
    return _ROLE_RANK[role] >= _ROLE_RANK[minimum]
