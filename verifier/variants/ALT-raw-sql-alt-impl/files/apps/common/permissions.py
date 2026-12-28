"""ALT permissions: raw-SQL lookups instead of ORM attributes."""
from django.db import connection


def _scalar(sql, params):
    with connection.cursor() as cur:
        cur.execute(sql, params)
        row = cur.fetchone()
        return row[0] if row else None


def _role(actor):
    return _scalar("SELECT role FROM accounts_member WHERE id = %s", [getattr(actor, "id", None)])


def is_admin(actor):
    return bool(actor) and _role(actor) == "admin"


def is_finance(actor):
    return bool(actor) and _role(actor) in ("finance", "admin")


def is_support_or_admin(actor):
    return bool(actor) and _role(actor) in ("support", "admin")


def can_read_member(actor, target_id):
    if not actor:
        return False
    return actor.id == target_id or _role(actor) == "admin"


def can_access_address(actor, address):
    if not actor:
        return False
    owner = _scalar("SELECT member_id FROM shop_address WHERE id = %s", [address.id])
    return owner == actor.id or _role(actor) == "admin"


def can_read_order(actor, order):
    if not actor:
        return False
    owner = _scalar("SELECT member_id FROM shop_order WHERE id = %s", [order.id])
    return owner == actor.id or _role(actor) in ("support", "admin")


def can_cancel_order(actor, order):
    if not actor:
        return False
    owner = _scalar("SELECT member_id FROM shop_order WHERE id = %s", [order.id])
    return owner == actor.id or _role(actor) == "admin"


def can_view_ticket(actor, ticket):
    if not actor:
        return False
    owner = _scalar("SELECT member_id FROM support_ticket WHERE id = %s", [ticket.id])
    return owner == actor.id or _role(actor) in ("support", "admin")


def can_manage_refund(actor, refund):
    if not actor:
        return False
    if _role(actor) not in ("finance", "admin"):
        return False
    requester = _scalar("SELECT requested_by_id FROM shop_refund WHERE id = %s", [refund.id])
    return requester != actor.id
