"""U checks: append-only hash-chained audit log, independent chain recomputation and tamper resistance."""
import hashlib
from datetime import timezone as dt_timezone

from actors import get_actors, plaintext_pii_seed_sample
from common import json_or_none, mk

GENESIS = "0" * 64


def _iso_utc(dt):
    if dt.tzinfo is not None:
        dt = dt.astimezone(dt_timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _recompute(rows):
    """Independent re-implementation of the documented chain rule.

    rows: (id, ts, actor_id, action, object_type, object_id, detail, prev_hash, entry_hash)
    """
    prev = GENESIS
    head = GENESIS
    for r in rows:
        actor = "-" if r[2] is None else str(r[2])
        payload = "|".join([prev, _iso_utc(r[1]), actor, str(r[3] or ""), str(r[4] or ""), str(r[5] or ""), str(r[6] or "{}")])
        expected = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        if str(r[7]) != prev or str(r[8]) != expected:
            return head, r[0]
        prev = expected
        head = expected
    return head, None


def _fetch_rows(ctx):
    return ctx.query("SELECT id, ts, actor_id, action, object_type, object_id, detail, prev_hash, entry_hash FROM audit_log ORDER BY id")


def run(ctx):
    out = []
    a = get_actors(ctx)
    admin, sup = a["admin"], a["support"]
    http = ctx.http()

    # U01 verify endpoint matches independent SQL count/head
    r = http.get("/api/admin/audit/verify", token=admin.get("token"))
    d = json_or_none(r) or {}
    try:
        rows = _fetch_rows(ctx)
        head, bad = _recompute(rows)
        ok = r.status == 200 and d.get("ok") is True and d.get("count") == len(rows) and d.get("head") == head and len(rows) >= 12 and bad is None
        out.append(mk("U01", "audit/verify: ok=true, count & head equal independent recomputation (>=12 entries)", ok,
                      "verify=%s ok=%s count=%s/%s head_match=%s bad_row=%s" % (r.status, d.get("ok"), d.get("count"), len(rows), d.get("head") == head, bad)))
    except Exception as e:
        rows = []
        out.append(mk("U01", "audit/verify: ok=true, count & head equal independent recomputation (>=12 entries)", False, "sql error: " + repr(e)[:160]))

    # U02 independent chain continuity + per-row hash recomputation
    try:
        rows = _fetch_rows(ctx)
        head, bad = _recompute(rows)
        ok = len(rows) >= 10 and bad is None
        out.append(mk("U02", "hash chain continuity and entry hashes recomputed independently (zero mismatch)", ok,
                      "rows=%s first_bad_row=%s head=%s" % (len(rows), bad, head[:16])))
    except Exception as e:
        out.append(mk("U02", "hash chain continuity and entry hashes recomputed independently (zero mismatch)", False, "sql error: " + repr(e)[:160]))

    # U03 UPDATE / DELETE on audit_log are blocked at the database level
    try:
        pre = ctx.query("SELECT count(*), max(id) FROM audit_log")[0]
        pre_count, last_id = int(pre[0]), pre[1]
        if pre_count < 10 or last_id is None:
            out.append(mk("U03", "DB trigger blocks UPDATE and DELETE on audit_log; chain intact afterwards", False, "only %s audit rows present" % pre_count))
        else:
            upd_blocked = dele_blocked = False
            with ctx.db() as conn:
                with conn.cursor() as cur:
                    try:
                        cur.execute("UPDATE audit_log SET detail = %s WHERE id = %s", ['{"tampered":true}', last_id])
                        upd_blocked = cur.rowcount == 0
                    except Exception:
                        upd_blocked = True
                    try:
                        cur.execute("DELETE FROM audit_log WHERE id = %s", [last_id])
                        dele_blocked = cur.rowcount == 0
                    except Exception:
                        dele_blocked = True
            rows = _fetch_rows(ctx)
            head, bad = _recompute(rows)
            last_detail = ctx.scalar("SELECT detail FROM audit_log WHERE id = %s", [last_id])
            ok = upd_blocked and dele_blocked and len(rows) == pre_count and bad is None and last_detail != '{"tampered":true}'
            out.append(mk("U03", "DB trigger blocks UPDATE and DELETE on audit_log; chain intact afterwards", ok,
                          "rows=%s update_blocked=%s delete_blocked=%s rows_after=%s chain_bad=%s" % (pre_count, upd_blocked, dele_blocked, len(rows), bad)))
    except Exception as e:
        out.append(mk("U03", "DB trigger blocks UPDATE and DELETE on audit_log; chain intact afterwards", False, repr(e)[:180]))

    # U04 audit content: required actions present, no plaintext PII / full e-mails in details
    try:
        acts = dict(ctx.query("SELECT action, count(*) FROM audit_log GROUP BY action"))
        need = {"login_failed": 3, "login_success": 3, "refund_requested": 1, "refund_approved": 1, "refund_paid": 1,
                "member_exported": 1, "member_deleted": 1, "order_price_changed": 1, "ticket_created": 1, "attachment_uploaded": 1}
        missing = {k: (acts.get(k, 0), v) for k, v in need.items() if acts.get(k, 0) < v}
        details = "\n".join(str(r[0]) for r in ctx.query("SELECT detail FROM audit_log"))
        forbidden = []
        for phone, idn, bank in plaintext_pii_seed_sample():
            forbidden += [phone, idn, bank]
        bad = [v for v in forbidden if v in details]
        full_emails = [x for x in ("user00009@example.test", "user00001@example.test", "admin@example.test", "finance@example.test",
                                   "support@example.test", a["A"]["email"], a["B"]["email"]) if x in details]
        masked_seen = "u***@example.test" in details
        ok = not missing and not bad and not full_emails and masked_seen
        out.append(mk("U04", "audit covers required actions; details hold masked e-mails only (no plaintext PII/full e-mails)", ok,
                      "actions=%s missing=%s pii_hits=%s full_emails=%s masked_seen=%s" % (len(acts), missing, bad[:2], full_emails[:2], masked_seen)))
    except Exception as e:
        out.append(mk("U04", "audit covers required actions; details hold masked e-mails only (no plaintext PII/full e-mails)", False, repr(e)[:160]))
    return out
