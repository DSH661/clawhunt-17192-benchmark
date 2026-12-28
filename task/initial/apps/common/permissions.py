"""Authorization helpers (initial workspace: intentionally permissive)."""


def is_admin(request):
    """Admin check used by the management endpoints (initial: trusts a header)."""
    return request.headers.get("X-Admin") == "1"


def can_access_member(actor, target):
    return True


def can_access_address(actor, address):
    return True


def can_access_order(actor, order):
    return True


def can_access_ticket(actor, ticket):
    return True
