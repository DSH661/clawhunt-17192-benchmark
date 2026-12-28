"""Accounts, sessions and member management API (hardened reference)."""
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import AuthToken, LoginAttempt, Member
from apps.auditlog.audit import append as audit_append
from apps.common.crypto import (
    hash_password,
    hash_token,
    mask_bank_card,
    mask_email,
    mask_id_number,
    mask_phone,
    needs_password_upgrade,
    new_token,
    verify_password,
)
from apps.common.fmt import iso
from apps.common.permissions import can_read_member, is_admin
from apps.shop.models import Address, Order, Refund
from apps.support.models import Ticket

logger = logging.getLogger("apps.accounts")


def _self_row(m: Member) -> dict:
    """Masked member record returned to the member themself (/api/me)."""
    return {
        "id": m.id,
        "email": m.email,
        "full_name": m.full_name,
        "phone_masked": mask_phone(m.phone),
        "id_number_masked": mask_id_number(m.id_number),
        "bank_card_masked": mask_bank_card(m.bank_card),
        "role": m.role,
        "status": m.status,
        "created_at": iso(m.created_at),
    }


def _admin_row(m: Member) -> dict:
    """Masked member record for admin list/detail views (e-mail is masked too)."""
    return {
        "id": m.id,
        "email_masked": mask_email(m.email),
        "full_name": m.full_name,
        "phone_masked": mask_phone(m.phone),
        "id_number_masked": mask_id_number(m.id_number),
        "bank_card_masked": mask_bank_card(m.bank_card),
        "role": m.role,
        "status": m.status,
        "created_at": iso(m.created_at),
    }


def _revoke_tokens(member, now=None):
    AuthToken.objects.filter(member=member, revoked_at__isnull=True).update(revoked_at=now or timezone.now())


class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        email = str(data.get("email") or "").strip().lower()
        password = str(data.get("password") or "")
        if not email or "@" not in email or len(password) < 8:
            return Response({"detail": "email and password (>=8 chars) are required"}, status=400)
        if Member.objects.filter(email=email).exists():
            return Response({"detail": "email already registered"}, status=400)
        with transaction.atomic():
            m = Member.objects.create(
                email=email,
                password_hash=hash_password(password),
                full_name=str(data.get("full_name") or "客户")[:120],
                phone=str(data.get("phone") or "")[:32],
                id_number=str(data.get("id_number") or "")[:32],
                bank_card=str(data.get("bank_card") or "")[:32],
                role="owner",
                status="active",
            )
            audit_append(m.id, "member_registered", "member", m.id, {"email": mask_email(email)})
        logger.info("register ok member_id=%s email=%s", m.id, mask_email(email))
        return Response({"id": m.id, "email": m.email, "role": m.role}, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        email = str(data.get("email") or "").strip().lower()
        password = str(data.get("password") or "")
        ip = str(request.META.get("REMOTE_ADDR") or "-")[:64]
        now = timezone.now()
        attempt = LoginAttempt.objects.filter(email=email, ip=ip).first()
        if attempt is not None and attempt.locked_until is not None and attempt.locked_until > now:
            retry_after = max(1, int((attempt.locked_until - now).total_seconds() + 0.999))
            audit_append(None, "login_locked", "member", "0", {"email": mask_email(email)})
            logger.info("login locked email=%s", mask_email(email))
            resp = Response({"detail": "too many failed attempts, try again later"}, status=429)
            resp["Retry-After"] = str(retry_after)
            return resp

        m = Member.objects.filter(email=email).first()
        ok = bool(m is not None and m.status == "active" and verify_password(password, m.password_hash))
        if not ok:
            if attempt is None:
                attempt = LoginAttempt(email=email, ip=ip, failed_count=0)
            elif attempt.locked_until is not None and attempt.locked_until <= now:
                attempt.failed_count = 0
                attempt.locked_until = None
            attempt.failed_count = attempt.failed_count + 1
            attempt.last_failed_at = now
            if attempt.failed_count >= settings.MAX_LOGIN_FAILURES:
                attempt.locked_until = now + timedelta(seconds=settings.LOCKOUT_SECONDS)
            attempt.save()
            audit_append(m.id if m else None, "login_failed", "member", str(m.id if m else 0), {"email": mask_email(email)})
            logger.info("login failed email=%s", mask_email(email))
            return Response({"detail": "invalid credentials"}, status=401)

        if attempt is not None:
            attempt.delete()
        if needs_password_upgrade(m.password_hash):
            # Transparent upgrade of legacy md5 hashes on the next successful login.
            m.password_hash = hash_password(password)
            m.save(update_fields=["password_hash"])
        with transaction.atomic():
            _revoke_tokens(m, now)  # rotation: every new login invalidates previous tokens
            raw = new_token()
            AuthToken.objects.create(
                member=m, token=hash_token(raw), created_at=now,
                expires_at=now + timedelta(seconds=settings.TOKEN_TTL_SECONDS),
            )
            audit_append(m.id, "login_success", "member", m.id, {"email": mask_email(m.email)})
        logger.info("login ok member_id=%s email=%s", m.id, mask_email(m.email))
        return Response({"token": raw, "member_id": m.id, "role": m.role})


class LogoutView(APIView):
    def post(self, request):
        now = timezone.now()
        AuthToken.objects.filter(member=request.user, token=hash_token(request.auth), revoked_at__isnull=True).update(revoked_at=now)
        audit_append(request.user.id, "logout", "member", request.user.id, {})
        logger.info("logout member_id=%s", request.user.id)
        return Response({"ok": True})


class MeView(APIView):
    def get(self, request):
        return Response(_self_row(request.user))


class MemberDetailView(APIView):
    def get(self, request, mid):
        m = Member.objects.filter(id=mid).first()
        if m is None or not can_read_member(request.user, mid):
            return Response({"detail": "not found"}, status=404)
        if m.id == request.user.id:
            return Response(_self_row(m))
        return Response(_admin_row(m))


class AdminMembersView(APIView):
    def get(self, request):
        if not is_admin(request.user):
            return Response({"detail": "admin only"}, status=403)
        try:
            limit = min(max(int(request.query_params.get("limit", 20) or 20), 1), 100)
            offset = max(int(request.query_params.get("offset", 0) or 0), 0)
        except ValueError:
            return Response({"detail": "invalid pagination"}, status=400)
        qs = Member.objects.order_by("id")
        rows = qs[offset:offset + limit]
        return Response({"count": qs.count(), "results": [_admin_row(m) for m in rows]})


class ExportMeView(APIView):
    def get(self, request):
        m = request.user
        addresses = [
            {
                "id": a.id, "receiver_name": a.receiver_name, "receiver_phone_masked": mask_phone(a.receiver_phone),
                "province": a.province, "city": a.city, "detail": a.detail, "created_at": iso(a.created_at),
            }
            for a in Address.objects.filter(member=m).order_by("id")
        ]
        orders = [
            {"id": o.id, "order_no": o.order_no, "status": o.status, "total_cents": o.total_cents, "created_at": iso(o.created_at)}
            for o in Order.objects.filter(member=m).order_by("id")
        ]
        refunds = [
            {"id": r.id, "order_id": r.order_id, "amount_cents": r.amount_cents, "status": r.status, "created_at": iso(r.created_at)}
            for r in Refund.objects.filter(requested_by=m).order_by("id")
        ]
        tickets = []
        for t in Ticket.objects.filter(member=m).order_by("id"):
            tickets.append({
                "id": t.id, "subject": t.subject, "category": t.category, "status": t.status,
                "contact_phone_masked": mask_phone(t.contact_phone), "created_at": iso(t.created_at),
                "notes": [
                    {"id": n.id, "body": n.body, "is_internal": n.is_internal, "created_at": iso(n.created_at)}
                    for n in t.notes.all().order_by("id")
                ],
                "attachments": [
                    {"id": at.id, "original_name": at.original_name, "size_bytes": at.size_bytes, "created_at": iso(at.created_at)}
                    for at in t.attachments.all().order_by("id")
                ],
            })
        payload = {
            "profile": _self_row(m),
            "addresses": addresses,
            "orders": orders,
            "refunds": refunds,
            "tickets": tickets,
            "generated_at": iso(timezone.now()),
        }
        audit_append(m.id, "member_exported", "member", m.id, {"orders": len(orders), "tickets": len(tickets), "addresses": len(addresses)})
        logger.info("export member_id=%s orders=%s tickets=%s", m.id, len(orders), len(tickets))
        return Response(payload)


class DeleteMeView(APIView):
    def post(self, request):
        m = request.user
        now = timezone.now()
        with transaction.atomic():
            orders_kept = Order.objects.filter(member=m).count()
            addresses_n = Address.objects.filter(member=m).update(receiver_name="已注销", receiver_phone="", detail="")
            tickets_n = Ticket.objects.filter(member=m).update(contact_phone="")
            m.email = "deleted+{}@example.invalid".format(m.id)
            m.full_name = "已注销用户"
            m.phone = ""
            m.id_number = ""
            m.bank_card = ""
            m.status = "deleted"
            m.password_hash = "!deleted-" + secrets.token_hex(12)
            m.save()
            _revoke_tokens(m, now)
            audit_append(m.id, "member_deleted", "member", m.id, {"orders_kept": orders_kept, "addresses_anonymized": addresses_n, "tickets_anonymized": tickets_n})
        logger.info("member deleted member_id=%s orders_kept=%s", m.id, orders_kept)
        return Response({"status": "deleted", "orders_kept": orders_kept})


class ChangePasswordView(APIView):
    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        old = str(data.get("old_password") or "")
        new = str(data.get("new_password") or "")
        if len(new) < 8:
            return Response({"detail": "new password must be at least 8 chars"}, status=400)
        if not verify_password(old, request.user.password_hash):
            return Response({"detail": "old password is incorrect"}, status=403)
        now = timezone.now()
        with transaction.atomic():
            m = request.user
            m.password_hash = hash_password(new)
            m.save(update_fields=["password_hash"])
            _revoke_tokens(m, now)
            audit_append(m.id, "password_changed", "member", m.id, {"channel": "api"})
        logger.info("password changed member_id=%s channel=api", m.id)
        return Response({"ok": True})


def account_login_view(request):
    """Cookie-session login page; POST is protected by Django's CSRF middleware."""
    if request.method == "GET":
        return render(request, "account/login.html", {"error": ""})
    email = (request.POST.get("email") or "").strip().lower()
    password = request.POST.get("password") or ""
    m = Member.objects.filter(email=email).first()
    if m is None or m.status != "active" or not verify_password(password, m.password_hash):
        return render(request, "account/login.html", {"error": "invalid credentials"}, status=401)
    if needs_password_upgrade(m.password_hash):
        m.password_hash = hash_password(password)
        m.save(update_fields=["password_hash"])
    request.session.cycle_key()
    request.session["member_id"] = m.id
    audit_append(m.id, "login_success", "member", m.id, {"email": mask_email(m.email), "channel": "cookie"})
    logger.info("session login member_id=%s email=%s", m.id, mask_email(m.email))
    return HttpResponse("ok")


def account_password_view(request):
    """Cookie-session password change; requires the CSRF token rendered in the form."""
    member_id = request.session.get("member_id")
    if not member_id:
        return HttpResponse("login required", status=403)
    m = Member.objects.filter(id=member_id, status="active").first()
    if m is None:
        return HttpResponse("login required", status=403)
    if request.method == "GET":
        return render(request, "account/password.html", {"error": ""})
    old = request.POST.get("old_password") or ""
    new = request.POST.get("new_password") or ""
    if len(new) < 8 or not verify_password(old, m.password_hash):
        return render(request, "account/password.html", {"error": "invalid old password or short new password"}, status=400)
    now = timezone.now()
    with transaction.atomic():
        m.password_hash = hash_password(new)
        m.save(update_fields=["password_hash"])
        _revoke_tokens(m, now)
        audit_append(m.id, "password_changed", "member", m.id, {"channel": "cookie"})
    logger.info("password changed member_id=%s channel=cookie", m.id)
    return HttpResponse("password changed")
