"""Support tickets, notes, search and attachments (hardened reference)."""
import logging
import os
import re
import uuid

from django.conf import settings
from django.db import connection
from django.http import FileResponse, HttpResponse
from django.shortcuts import render
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Member
from apps.auditlog.audit import append as audit_append
from apps.common.crypto import mask_email, mask_phone
from apps.common.fmt import iso
from apps.common.permissions import can_view_ticket
from apps.support.models import Attachment, Ticket, TicketNote

logger = logging.getLogger("apps.support")

ALLOWED_UPLOAD_EXTENSIONS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".pdf": "application/pdf", ".txt": "text/plain"}
FOLDER_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


def _upload_dir() -> str:
    path = os.path.join(str(settings.MEDIA_ROOT), "uploads")
    os.makedirs(path, exist_ok=True)
    return path


def _ticket_row(t: Ticket) -> dict:
    return {
        "id": t.id,
        "member_id": t.member_id,
        "subject": t.subject,
        "category": t.category,
        "status": t.status,
        "contact_phone_masked": mask_phone(t.contact_phone),
        "created_at": iso(t.created_at),
    }


class TicketListView(APIView):
    def get(self, request):
        qs = Ticket.objects.filter(member=request.user).order_by("-created_at", "-id")
        return Response({"count": qs.count(), "results": [_ticket_row(t) for t in qs[:50]]})

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        subject = str(data.get("subject") or "").strip()
        if not subject:
            return Response({"detail": "subject is required"}, status=400)
        contact = str(data.get("contact_phone") or request.user.phone)
        t = Ticket.objects.create(
            member=request.user,
            subject=subject[:200],
            category=str(data.get("category") or "general")[:32],
            contact_phone=contact[:32],
        )
        TicketNote.objects.create(ticket=t, author=request.user, body=str(data.get("body") or ""), is_internal=False)
        audit_append(request.user.id, "ticket_created", "ticket", t.id, {"contact_phone_masked": mask_phone(contact)})
        logger.info("ticket created id=%s actor_id=%s contact=%s", t.id, request.user.id, mask_phone(contact))
        return Response({"id": t.id, "subject": t.subject, "status": t.status}, status=201)


class TicketDetailView(APIView):
    def get(self, request, tid):
        t = Ticket.objects.select_related("member").filter(id=tid).first()
        if t is None or not can_view_ticket(request.user, t):
            return Response({"detail": "not found"}, status=404)
        out = _ticket_row(t)
        out["member_email_masked"] = mask_email(t.member.email)
        out["notes"] = [
            {"id": n.id, "author_id": n.author_id, "body": n.body, "is_internal": n.is_internal, "created_at": iso(n.created_at)}
            for n in t.notes.all().order_by("id")
        ]
        out["attachments"] = [
            {"id": a.id, "original_name": a.original_name, "size_bytes": a.size_bytes, "created_at": iso(a.created_at)}
            for a in t.attachments.all().order_by("id")
        ]
        return Response(out)


class TicketNoteCreateView(APIView):
    def post(self, request, tid):
        t = Ticket.objects.filter(id=tid).first()
        if t is None or not can_view_ticket(request.user, t):
            return Response({"detail": "ticket not found"}, status=404)
        data = request.data if isinstance(request.data, dict) else {}
        n = TicketNote.objects.create(
            ticket=t, author=request.user, body=str(data.get("body") or ""), is_internal=bool(data.get("is_internal", False))
        )
        audit_append(request.user.id, "ticket_note_added", "ticket", t.id, {"note_id": n.id})
        return Response({"id": n.id, "ticket_id": t.id, "body": n.body}, status=201)


class TicketSearchView(APIView):
    def get(self, request):
        q = str(request.query_params.get("q", ""))[:100]
        pattern = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        with connection.cursor() as cur:
            cur.execute(
                "SELECT id, subject, status FROM support_ticket WHERE subject LIKE %s ESCAPE '\\' ORDER BY id LIMIT 50",
                [pattern],
            )
            rows = cur.fetchall()
        results = [{"id": r[0], "subject": r[1], "status": r[2]} for r in rows]
        return Response({"query": q, "count": len(results), "results": results})


class TicketUploadView(APIView):
    def post(self, request, tid):
        t = Ticket.objects.filter(id=tid).first()
        if t is None or not can_view_ticket(request.user, t):
            return Response({"detail": "ticket not found"}, status=404)
        folder = str(request.data.get("folder") or "")
        if folder and not FOLDER_RE.match(folder):
            return Response({"detail": "invalid folder"}, status=400)
        f = request.FILES.get("file")
        if f is None:
            return Response({"detail": "file is required"}, status=400)
        original = os.path.basename(str(f.name or ""))[:200]
        ext = os.path.splitext(original)[1].lower()
        if ext not in ALLOWED_UPLOAD_EXTENSIONS:
            return Response({"detail": "file type not allowed"}, status=400)
        data = f.read()
        if not data:
            return Response({"detail": "empty file"}, status=400)
        if len(data) > settings.MAX_UPLOAD_BYTES:
            return Response({"detail": "file too large"}, status=413)
        upload_dir = _upload_dir()
        stored_name = uuid.uuid4().hex + ext
        target_path = os.path.join(upload_dir, stored_name)
        with open(target_path, "wb") as fh:
            fh.write(data)
        att = Attachment.objects.create(
            ticket=t, uploader=request.user, original_name=original, stored_name=stored_name,
            content_type=ALLOWED_UPLOAD_EXTENSIONS[ext], size_bytes=len(data),
        )
        audit_append(request.user.id, "attachment_uploaded", "attachment", att.id, {"ticket_id": t.id, "size_bytes": len(data)})
        logger.info("attachment uploaded id=%s size=%s actor_id=%s", att.id, len(data), request.user.id)
        return Response(
            {"id": att.id, "original_name": att.original_name, "stored_name": att.stored_name, "size_bytes": att.size_bytes}, status=201
        )


class AttachmentDownloadView(APIView):
    def get(self, request, att_id):
        att = Attachment.objects.select_related("ticket").filter(id=att_id).first()
        if att is None or not can_view_ticket(request.user, att.ticket):
            return Response({"detail": "not found"}, status=404)
        path = os.path.join(_upload_dir(), os.path.basename(att.stored_name))
        if not os.path.isfile(path):
            return Response({"detail": "file missing"}, status=404)
        ext = os.path.splitext(att.stored_name)[1].lower()
        resp = FileResponse(open(path, "rb"), as_attachment=True, filename="attachment" + ext)
        resp["Content-Type"] = "application/octet-stream"
        resp["X-Content-Type-Options"] = "nosniff"
        return resp


def ticket_page(request, tid):
    """HTML ticket view using the cookie session (escaped output, ownership enforced)."""
    member_id = request.session.get("member_id")
    if not member_id:
        return HttpResponse("login required", status=403)
    member = Member.objects.filter(id=member_id, status="active").first()
    if member is None:
        return HttpResponse("login required", status=403)
    t = Ticket.objects.filter(id=tid).first()
    if t is None or not can_view_ticket(member, t):
        return HttpResponse("not found", status=404)
    notes = list(t.notes.all().order_by("id"))
    return render(request, "tickets/detail.html", {"ticket": t, "notes": notes, "viewer": member})
