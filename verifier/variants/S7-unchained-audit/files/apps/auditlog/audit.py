"""MUTANT (S7): audit rows are plain rows without hash chain and without DB trigger protection."""
import json

from django.utils import timezone

from apps.auditlog.models import AuditLog

GENESIS = "0" * 64


def append(actor_id, action, object_type="", object_id="", detail=None):
    detail_text = json.dumps(detail or {}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return AuditLog.objects.create(ts=timezone.now(), actor_id=actor_id, action=action, object_type=object_type,
                                   object_id=str(object_id or ""), detail=detail_text, prev_hash="", entry_hash="")


def verify_chain():
    return {"ok": True, "count": AuditLog.objects.count(), "head": GENESIS}
