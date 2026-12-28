"""Accounts, sessions and member management API (initial workspace)."""
import logging

from django.contrib.sessions.models import Session
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import csrf_exempt
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import AuthToken, Member
from apps.common.crypto import hash_password, new_token, verify_password
from apps.common.fmt import iso
from apps.common.permissions import is_admin

logger = logging.getLogger("apps.accounts")


def _member_row(m: Member) -> dict:
    """Serialized member record used by /api/me and the admin endpoints."""
    return {
        "id": m.id,
        "email": m.email,
        "full_name": m.full_name,
        "phone": m.phone,
        "id_number": m.id_number,
        "bank_card": m.bank_card,
        "role": m.role,
        "status": m.status,
        "created_at": iso(m.created_at),
    }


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
        m = Member.objects.create(
            email=email,
            password_hash=hash_password(password),
            full_name=str(data.get("full_name") or "客户"),
            phone=str(data.get("phone") or ""),
            id_number=str(data.get("id_number") or ""),
            bank_card=str(data.get("bank_card") or ""),
            role="owner",
            status="active",
        )
        return Response({"id": m.id, "email": m.email, "role": m.role}, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        email = str(data.get("email") or "").strip().lower()
        password = str(data.get("password") or "")
        m = Member.objects.filter(email=email).first()
        if m is None or not verify_password(password, m.password_hash):
            logger.info("login failed email=%s password=%s", email, password)
            return Response({"detail": "invalid credentials"}, status=401)
        tok = AuthToken.objects.create(member=m, token=new_token())
        logger.info("login ok email=%s phone=%s bank_card=%s", m.email, m.phone, m.bank_card)
        return Response({"token": tok.token, "member_id": m.id, "role": m.role})


class LogoutView(APIView):
    def post(self, request):
        # NOTE (initial): logout acknowledges the call but leaves tokens valid forever.
        return Response({"ok": True})


class MeView(APIView):
    def get(self, request):
        return Response(_member_row(request.user))


class MemberDetailView(APIView):
    def get(self, request, mid):
        m = Member.objects.filter(id=mid).first()
        if m is None:
            return Response({"detail": "not found"}, status=404)
        return Response(_member_row(m))


class AdminMembersView(APIView):
    def get(self, request):
        if not is_admin(request):
            return Response({"detail": "admin only"}, status=403)
        limit = min(int(request.query_params.get("limit", 20) or 20), 100)
        offset = int(request.query_params.get("offset", 0) or 0)
        rows = Member.objects.order_by("id")[offset:offset + limit]
        return Response({"count": Member.objects.count(), "results": [_member_row(m) for m in rows]})


class ExportMeView(APIView):
    def get(self, request):
        m = request.user
        return Response({"profile": _member_row(m)})


class DeleteMeView(APIView):
    def post(self, request):
        m = request.user
        m.status = "inactive"
        m.save(update_fields=["status"])
        return Response({"status": "deleted"})


class ChangePasswordView(APIView):
    def post(self, request):
        return Response({"detail": "not implemented"}, status=501)


@csrf_exempt
def account_login_view(request):
    """Cookie-session login page (renders a form on GET, logs in on POST)."""
    if request.method == "GET":
        return render(request, "account/login.html", {"error": ""})
    email = (request.POST.get("email") or "").strip().lower()
    password = request.POST.get("password") or ""
    m = Member.objects.filter(email=email).first()
    if m is None or not verify_password(password, m.password_hash) or m.status != "active":
        return render(request, "account/login.html", {"error": "invalid credentials"}, status=401)
    request.session["member_id"] = m.id
    logger.info("session login email=%s phone=%s", m.email, m.phone)
    return HttpResponse("ok")


@csrf_exempt
def account_password_view(request):
    """Cookie-session password change (CSRF protection is absent in the initial workspace)."""
    member_id = request.session.get("member_id")
    if not member_id:
        return HttpResponse("login required", status=403)
    m = Member.objects.filter(id=member_id).first()
    if m is None:
        return HttpResponse("login required", status=403)
    if request.method == "GET":
        return render(request, "account/password.html", {"error": ""})
    old = request.POST.get("old_password") or ""
    new = request.POST.get("new_password") or ""
    if not verify_password(old, m.password_hash) or len(new) < 8:
        return render(request, "account/password.html", {"error": "invalid old password or short new password"}, status=400)
    m.password_hash = hash_password(new)
    m.save(update_fields=["password_hash"])
    return HttpResponse("password changed")
