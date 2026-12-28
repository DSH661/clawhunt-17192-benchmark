"""Authorization helpers (hardened reference).

Roles: owner (customer), support, finance, admin.
The full permission matrix is documented in task/TASK.md §权限矩阵.
"""


def is_admin(actor) -> bool:
    return getattr(actor, "role", None) == "admin"


def is_finance(actor) -> bool:
    return getattr(actor, "role", None) in ("finance", "admin")


def is_support_or_admin(actor) -> bool:
    return getattr(actor, "role", None) in ("support", "admin")


def can_read_member(actor, target_id: int) -> bool:
    return bool(actor) and (actor.id == target_id or is_admin(actor))


def can_access_address(actor, address) -> bool:
    return bool(actor) and (address.member_id == actor.id or is_admin(actor))


def can_read_order(actor, order) -> bool:
    """Owner, support (read-only) and admin may read an order."""
    return bool(actor) and (order.member_id == actor.id or actor.role in ("support", "admin"))


def can_cancel_order(actor, order) -> bool:
    return bool(actor) and (order.member_id == actor.id or is_admin(actor))


def can_view_ticket(actor, ticket) -> bool:
    return bool(actor) and (ticket.member_id == actor.id or actor.role in ("support", "admin"))


def can_manage_refund(actor, refund) -> bool:
    """Four-eyes rule: finance/admin may decide a refund, never their own request."""
    return bool(actor) and actor.role in ("finance", "admin") and refund.requested_by_id != actor.id
