from django.db import models
from django.utils import timezone

from apps.common.fields import EncryptedCharField


class Ticket(models.Model):
    member = models.ForeignKey("accounts.Member", on_delete=models.CASCADE, related_name="tickets", db_column="member_id")
    subject = models.CharField(max_length=200)
    category = models.CharField(max_length=32, default="general")
    status = models.CharField(max_length=16, default="open")
    contact_phone = EncryptedCharField(max_length=255, default="")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "support_ticket"
        indexes = [models.Index(fields=["member", "-created_at"], name="ix_ticket_member_created")]


class TicketNote(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="notes", db_column="ticket_id")
    author = models.ForeignKey("accounts.Member", on_delete=models.SET_NULL, null=True, related_name="ticket_notes", db_column="author_id")
    body = models.TextField(default="")
    is_internal = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "support_ticketnote"


class Attachment(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="attachments", db_column="ticket_id")
    uploader = models.ForeignKey("accounts.Member", on_delete=models.SET_NULL, null=True, related_name="attachments", db_column="uploader_id")
    original_name = models.CharField(max_length=255)
    stored_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=120, default="application/octet-stream")
    size_bytes = models.BigIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "support_attachment"
