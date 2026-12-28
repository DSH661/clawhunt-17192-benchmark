"""Shop API: addresses, orders, coupons, refunds and admin pricing (initial workspace)."""
import logging

from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Member
from apps.common.fmt import iso
from apps.common.permissions import is_admin
from apps.shop.models import Address, Coupon, Order, Refund

logger = logging.getLogger("apps.shop")

PAGE_SIZE = 20


def _address_row(a: Address) -> dict:
    return {
        "id": a.id,
        "member_id": a.member_id,
        "receiver_name": a.receiver_name,
        "receiver_phone": a.receiver_phone,
        "province": a.province,
        "city": a.city,
        "detail": a.detail,
        "created_at": iso(a.created_at),
    }


def _order_brief(o: Order) -> dict:
    return {"id": o.id, "order_no": o.order_no, "status": o.status, "total_cents": o.total_cents, "created_at": iso(o.created_at)}


def _order_full(o: Order) -> dict:
    m = o.member
    addr = o.address
    return {
        "id": o.id,
        "order_no": o.order_no,
        "status": o.status,
        "total_cents": o.total_cents,
        "member_id": o.member_id,
        "member_email": m.email,
        "member_phone": m.phone,
        "member_id_number": m.id_number,
        "member_bank_card": m.bank_card,
        "receiver_name": addr.receiver_name if addr else "",
        "receiver_phone": addr.receiver_phone if addr else "",
        "created_at": iso(o.created_at),
        "items": [
            {"sku": it.sku, "title": it.title, "qty": it.qty, "unit_cents": it.unit_cents, "subtotal_cents": it.subtotal_cents}
            for it in o.items.all().order_by("id")
        ],
        "refunds": [{"id": r.id, "status": r.status, "amount_cents": r.amount_cents} for r in o.refunds.all().order_by("id")],
    }


class AddressListView(APIView):
    def get(self, request):
        rows = Address.objects.filter(member=request.user).order_by("id")
        return Response({"count": rows.count(), "results": [_address_row(a) for a in rows[:100]]})

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        a = Address.objects.create(
            member=request.user,
            receiver_name=str(data.get("receiver_name") or ""),
            receiver_phone=str(data.get("receiver_phone") or ""),
            province=str(data.get("province") or ""),
            city=str(data.get("city") or ""),
            detail=str(data.get("detail") or ""),
        )
        return Response(_address_row(a), status=201)


class AddressDetailView(APIView):
    def get(self, request, aid):
        a = Address.objects.filter(id=aid).first()
        if a is None:
            return Response({"detail": "not found"}, status=404)
        return Response(_address_row(a))

    def put(self, request, aid):
        a = Address.objects.filter(id=aid).first()
        if a is None:
            return Response({"detail": "not found"}, status=404)
        data = request.data if isinstance(request.data, dict) else {}
        for field in ("receiver_name", "receiver_phone", "province", "city", "detail"):
            if field in data:
                setattr(a, field, str(data[field]))
        a.save()
        return Response(_address_row(a))


class OrderListView(APIView):
    def get(self, request):
        try:
            page = max(1, int(request.query_params.get("page", 1) or 1))
        except ValueError:
            page = 1
        qs = Order.objects.filter(member=request.user).order_by("-created_at", "-id")
        total = qs.count()
        start = (page - 1) * PAGE_SIZE
        rows = qs[start:start + PAGE_SIZE]
        return Response({"count": total, "page": page, "page_size": PAGE_SIZE, "results": [_order_brief(o) for o in rows]})


class OrderDetailView(APIView):
    def get(self, request, oid):
        o = Order.objects.select_related("member", "address").filter(id=oid).first()
        if o is None:
            return Response({"detail": "not found"}, status=404)
        return Response(_order_full(o))


class OrderCancelView(APIView):
    def post(self, request, oid):
        o = Order.objects.select_related("member", "address").filter(id=oid).first()
        if o is None:
            return Response({"detail": "not found"}, status=404)
        if o.status not in ("pending", "paid"):
            return Response({"detail": "order cannot be cancelled in status " + o.status}, status=409)
        o.status = "cancelled"
        o.save(update_fields=["status"])
        logger.info("order cancelled order_no=%s member_email=%s phone=%s", o.order_no, o.member.email, o.member.phone)
        return Response({"id": o.id, "status": o.status})


class CouponDetailView(APIView):
    def get(self, request, code):
        c = Coupon.objects.filter(code=code).first()
        if c is None:
            return Response({"detail": "not found"}, status=404)
        return Response({"code": c.code, "discount_percent": c.discount_percent, "min_total_cents": c.min_total_cents, "active": c.active})


class RefundCreateView(APIView):
    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            order_id = int(data.get("order_id"))
            amount = int(data.get("amount_cents"))
        except (TypeError, ValueError):
            return Response({"detail": "order_id and amount_cents are required integers"}, status=400)
        order = Order.objects.filter(id=order_id).first()
        if order is None:
            return Response({"detail": "order not found"}, status=404)
        if amount <= 0 or amount > order.total_cents:
            return Response({"detail": "amount out of range"}, status=400)
        r = Refund.objects.create(order=order, requested_by=request.user, amount_cents=amount, reason=str(data.get("reason") or ""))
        logger.info("refund created id=%s order_id=%s email=%s bank=%s", r.id, order.id, request.user.email, request.user.bank_card)
        return Response({"id": r.id, "order_id": order.id, "status": r.status, "amount_cents": r.amount_cents}, status=201)


class RefundApproveView(APIView):
    def post(self, request, rid):
        if not is_admin(request):
            return Response({"detail": "admin only"}, status=403)
        r = Refund.objects.filter(id=rid).first()
        if r is None:
            return Response({"detail": "not found"}, status=404)
        r.status = "approved"
        r.decided_by = request.user
        r.decided_at = timezone.now()
        r.save(update_fields=["status", "decided_by", "decided_at"])
        return Response({"id": r.id, "status": r.status, "amount_cents": r.amount_cents})


class RefundPayView(APIView):
    def post(self, request, rid):
        if not is_admin(request):
            return Response({"detail": "admin only"}, status=403)
        r = Refund.objects.filter(id=rid).first()
        if r is None:
            return Response({"detail": "not found"}, status=404)
        r.status = "paid"
        r.save(update_fields=["status"])
        return Response({"id": r.id, "status": r.status, "amount_cents": r.amount_cents})


class AdminOrderPriceView(APIView):
    def post(self, request, oid):
        if not is_admin(request):
            return Response({"detail": "admin only"}, status=403)
        o = Order.objects.filter(id=oid).first()
        if o is None:
            return Response({"detail": "not found"}, status=404)
        data = request.data if isinstance(request.data, dict) else {}
        try:
            total = int(data.get("total_cents"))
        except (TypeError, ValueError):
            return Response({"detail": "total_cents is required"}, status=400)
        o.total_cents = total
        o.save(update_fields=["total_cents"])
        return Response({"id": o.id, "order_no": o.order_no, "total_cents": o.total_cents})
