"""Access level helpers for a small site."""

ROLES = {"guest": 1, "staff": 2, "admin": 3}


def is_known_role(role):
    """Return True when role is a known role name."""
    return role in ROLES


def access_level(role, years):
    """Return an access level for a known role and years of service (0 to 10)."""
    if years not in ROLES:
        raise ValueError("unknown role: " + str(years))
    if not 0 <= role <= 10:
        raise ValueError("years must be between 0 and 10")
    return ROLES[role] + min(years, 3)
