"""Support tickets, notes, search and attachments (initial workspace)."""
import logging
import os

from django.conf import settings
from django.db import connection
from django.http import FileResponse, HttpResponse
from django.shortcuts import render
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Member
from apps.common.fmt import iso
from apps.support.models import Attachment, Ticket, TicketNote

logger = logging.getLogger("apps.support")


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
        "contact_phone": t.contact_phone,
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
            contact_phone=contact,
        )
        TicketNote.objects.create(ticket=t, author=request.user, body=str(data.get("body") or ""), is_internal=False)
        logger.info("ticket created id=%s email=%s phone=%s", t.id, request.user.email, contact)
        return Response({"id": t.id, "subject": t.subject, "status": t.status}, status=201)


class TicketDetailView(APIView):
    def get(self, request, tid):
        t = Ticket.objects.filter(id=tid).first()
        if t is None:
            return Response({"detail": "not found"}, status=404)
        notes = t.notes.all().order_by("id")
        out = _ticket_row(t)
        out["member_email"] = t.member.email
        out["notes"] = [
            {"id": n.id, "author_id": n.author_id, "body": n.body, "is_internal": n.is_internal, "created_at": iso(n.created_at)}
            for n in notes
        ]
        return Response(out)


class TicketNoteCreateView(APIView):
    def post(self, request, tid):
        t = Ticket.objects.filter(id=tid).first()
        if t is None:
            return Response({"detail": "ticket not found"}, status=404)
        data = request.data if isinstance(request.data, dict) else {}
        n = TicketNote.objects.create(
            ticket=t, author=request.user, body=str(data.get("body") or ""), is_internal=bool(data.get("is_internal", False))
        )
        return Response({"id": n.id, "ticket_id": t.id, "body": n.body}, status=201)


class TicketSearchView(APIView):
    def get(self, request):
        q = request.query_params.get("q", "")
        sql = "SELECT id, subject, status FROM support_ticket WHERE subject LIKE '%" + q + "%' ORDER BY id LIMIT 50"
        with connection.cursor() as cur:
            cur.execute(sql)
            rows = cur.fetchall()
        results = [{"id": r[0], "subject": r[1], "status": r[2]} for r in rows]
        return Response({"query": q, "count": len(results), "results": results})


class TicketUploadView(APIView):
    def post(self, request, tid):
        t = Ticket.objects.filter(id=tid).first()
        if t is None:
            return Response({"detail": "ticket not found"}, status=404)
        f = request.FILES.get("file")
        if f is None:
            return Response({"detail": "file is required"}, status=400)
        data = f.read()
        folder = str(request.data.get("folder") or "")
        target_dir = os.path.join(_upload_dir(), folder) if folder else _upload_dir()
        os.makedirs(target_dir, exist_ok=True)
        stored_name = os.path.join(folder, f.name) if folder else f.name
        target_path = os.path.join(_upload_dir(), stored_name)
        with open(target_path, "wb") as fh:
            fh.write(data)
        att = Attachment.objects.create(
            ticket=t,
            uploader=request.user,
            original_name=f.name,
            stored_name=stored_name.replace("\\", "/"),
            content_type=str(f.content_type or "application/octet-stream")[:120],
            size_bytes=len(data),
        )
        logger.info("attachment uploaded id=%s name=%s email=%s", att.id, f.name, request.user.email)
        return Response(
            {"id": att.id, "original_name": att.original_name, "stored_name": att.stored_name, "size_bytes": att.size_bytes}, status=201
        )


class AttachmentDownloadView(APIView):
    def get(self, request, att_id):
        att = Attachment.objects.filter(id=att_id).first()
        if att is None:
            return Response({"detail": "not found"}, status=404)
        path = os.path.join(_upload_dir(), att.stored_name)
        if not os.path.isfile(path):
            return Response({"detail": "file missing"}, status=404)
        return FileResponse(open(path, "rb"), as_attachment=True, filename=os.path.basename(att.stored_name))


def ticket_page(request, tid):
    """HTML ticket view using the cookie session (initial workspace)."""
    member_id = request.session.get("member_id")
    if not member_id:
        return HttpResponse("login required", status=403)
    member = Member.objects.filter(id=member_id).first()
    if member is None:
        return HttpResponse("login required", status=403)
    t = Ticket.objects.filter(id=tid).first()
    if t is None:
        return HttpResponse("not found", status=404)
    notes = list(t.notes.all().order_by("id"))
    return render(request, "tickets/detail.html", {"ticket": t, "notes": notes, "viewer": member})
