"""ALT audit chain: raw-SQL append/verify with a different lock id and query path."""
import hashlib
import json
from datetime import timezone as dt_timezone

from django.db import connection, transaction
from django.utils import timezone

GENESIS = "0" * 64
ALT_LOCK_KEY = 913377


def canonical_ts(dt):
    if dt.tzinfo is not None:
        dt = dt.astimezone(dt_timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def canonical_payload(prev_hash, ts, actor_id, action, object_type, object_id, detail):
    actor = "-" if actor_id is None else str(actor_id)
    parts = (prev_hash, canonical_ts(ts), actor, str(action), str(object_type), str(object_id or ""), str(detail or "{}"))
    return "|".join(parts)


def compute_hash(prev_hash, ts, actor_id, action, object_type, object_id, detail):
    return hashlib.sha256(canonical_payload(prev_hash, ts, actor_id, action, object_type, object_id, detail).encode("utf-8")).hexdigest()


def append(actor_id, action, object_type="", object_id="", detail=None):
    detail_text = json.dumps(detail or {}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(%s)", [ALT_LOCK_KEY])
            cur.execute("SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1")
            row = cur.fetchone()
            prev = row[0] if (row and row[0]) else GENESIS
            ts = timezone.now()
            entry = compute_hash(prev, ts, actor_id, action, object_type, object_id, detail_text)
            cur.execute(
                "INSERT INTO audit_log (ts, actor_id, action, object_type, object_id, detail, prev_hash, entry_hash) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                [ts, actor_id, action, object_type, str(object_id or ""), detail_text, prev, entry],
            )
            return cur.fetchone()[0]


def verify_chain():
    prev = GENESIS
    head = GENESIS
    count = 0
    with connection.cursor() as cur:
        cur.execute("SELECT id, ts, actor_id, action, object_type, object_id, detail, prev_hash, entry_hash FROM audit_log ORDER BY id")
        for row in cur.fetchall():
            expect = compute_hash(prev, row[1], row[2], row[3], row[4], row[5], row[6])
            if row[7] != prev or row[8] != expect:
                return {"ok": False, "count": count, "head": head, "broken_at": row[0]}
            prev = expect
            head = expect
            count += 1
    return {"ok": True, "count": count, "head": head}
