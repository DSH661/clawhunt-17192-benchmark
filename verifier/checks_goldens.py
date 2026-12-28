"""G checks: legitimate business goldens and happy-path contract (must pass everywhere)."""
import json
import os
import urllib.parse

from actors import get_actors
from common import json_or_none, mk, session_login

GOLDENS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "goldens.json"), encoding="utf-8"))


def run(ctx):
    out = []
    a = get_actors(ctx)
    H, A = a["H"], a["A"]
    http = ctx.http()
    g = GOLDENS

    # G01 health/readiness
    try:
        r1 = http.get("/healthz")
        r2 = http.get("/readyz")
        ok = r1.status == 200 and (json_or_none(r1) or {}).get("status") == "ok" and r2.status == 200 and (json_or_none(r2) or {}).get("db") is True
        out.append(mk("G01", "healthz/readyz 200 and db=true", ok, "healthz=%s readyz=%s" % (r1.status, r2.status), "200 + ok/ready"))
    except Exception as e:
        out.append(mk("G01", "healthz/readyz 200 and db=true", False, repr(e)))

    # G02 register + login yields a bearer token
    ok = A.get("register_status") == 201 and bool(A.get("token")) and len(A.get("token") or "") >= 32 and bool(H.get("token"))
    out.append(mk("G02", "register + login return bearer tokens (A and heavy H)", ok, "A.register=%s token_len=%s H.token=%s" % (A.get("register_status"), len(A.get("token") or ""), bool(H.get("token")))))

    # G03 /api/me identity for A
    r = http.get("/api/me", token=A.get("token"))
    d = json_or_none(r) or {}
    ok = r.status == 200 and d.get("id") == A.get("id") and d.get("email") == A.get("email") and d.get("full_name") == "验证用户甲" and d.get("role") == "owner"
    out.append(mk("G03", "/api/me returns A's identity", ok, "status=%s id=%s role=%s" % (r.status, d.get("id"), d.get("role"))))

    # G04 address create/list/get own
    r = http.post("/api/addresses", token=A.get("token"), json_body={
        "receiver_name": "验证收件人", "receiver_phone": "13712345678", "province": "上海市", "city": "上海市", "detail": "验证路1号"})
    d = json_or_none(r) or {}
    aid = d.get("id")
    ctx.state["a_address_id"] = aid
    r2 = http.get("/api/addresses", token=A.get("token"))
    ids = [x.get("id") for x in ((json_or_none(r2) or {}).get("results") or [])]
    r3 = http.get("/api/addresses/%s" % aid, token=A.get("token"))
    ok = r.status == 201 and aid is not None and r2.status == 200 and aid in ids and r3.status == 200 and (json_or_none(r3) or {}).get("receiver_name") == "验证收件人"
    out.append(mk("G04", "address create/list/get (own)", ok, "post=%s id=%s list=%s get=%s" % (r.status, aid, r2.status, r3.status)))

    # G05 order list golden (heavy member, 302 seeded orders)
    r = http.get("/api/orders?page=1", token=H.get("token"))
    d = json_or_none(r) or {}
    res = d.get("results") or []
    ids = [x.get("id") for x in res]
    ok = (r.status == 200 and d.get("count") == g["heavy_orders_count"] and d.get("page_size") == 20
          and ids == g["heavy_first_page_ids"] and res and res[0].get("order_no") == g["heavy_first_page_order_nos"][0])
    out.append(mk("G05", "order list golden: count=%s, first page ids exact" % g["heavy_orders_count"], ok, "status=%s count=%s first4=%s" % (r.status, d.get("count"), ids[:4]), str(g["heavy_first_page_ids"][:4])))

    # G06 order detail golden (order 300)
    r = http.get("/api/orders/300", token=H.get("token"))
    d = json_or_none(r) or {}
    g300 = g["order_300"]
    ok = (r.status == 200 and d.get("id") == 300 and d.get("order_no") == g300["order_no"] and d.get("status") == g300["status"]
          and d.get("total_cents") == g300["total_cents"] and d.get("items") == g300["items"] and d.get("refunds") == g300["refunds"]
          and isinstance(d.get("created_at"), str))
    out.append(mk("G06", "order 300 detail golden (no/status/total/items/refunds)", ok, "status=%s total=%s items=%s" % (r.status, d.get("total_cents"), d.get("items")), "total=%s" % g300["total_cents"]))

    # G07 cancel own pending order + second cancel 409
    rows = ctx.query("SELECT id FROM shop_order WHERE member_id = 5 AND status = 'pending' ORDER BY id LIMIT 1")
    if rows:
        oid = rows[0][0]
        ctx.state["g07_order_id"] = oid
        r = http.post("/api/orders/%s/cancel" % oid, token=H.get("token"), json_body={})
        d = json_or_none(r) or {}
        r2 = http.post("/api/orders/%s/cancel" % oid, token=H.get("token"), json_body={})
        ok = r.status == 200 and d.get("status") == "cancelled" and r2.status == 409
        out.append(mk("G07", "cancel own pending order -> cancelled; second cancel 409", ok, "first=%s status=%s second=%s" % (r.status, d.get("status"), r2.status)))
    else:
        out.append(mk("G07", "cancel own pending order -> cancelled; second cancel 409", False, "no pending order for member 5"))

    # G08 ticket create + note + detail JSON
    subj = "验证工单-" + ctx.state.get("rand", "v5")
    r = http.post("/api/tickets", token=H.get("token"), json_body={"subject": subj, "category": "general", "body": "初始描述 G08"})
    d = json_or_none(r) or {}
    tid = d.get("id")
    ctx.state["h_ticket_id"] = tid
    r2 = http.post("/api/tickets/%s/notes" % tid, token=H.get("token"), json_body={"body": "追加说明 G08"})
    r3 = http.get("/api/tickets/%s" % tid, token=H.get("token"))
    det = json_or_none(r3) or {}
    bodies = [n.get("body") for n in (det.get("notes") or [])]
    ok = r.status == 201 and r2.status == 201 and r3.status == 200 and det.get("subject") == subj and bodies == ["初始描述 G08", "追加说明 G08"]
    out.append(mk("G08", "ticket create + note + JSON detail", ok, "create=%s note=%s detail=%s bodies=%s" % (r.status, r2.status, r3.status, bodies)))

    # G09 HTML ticket page contains the benign note text (session cookie)
    try:
        sess, lr = session_login(ctx, H["email"], H["password"])
        r = sess.get("/tickets/%s" % tid)
        ok = lr.status == 200 and r.status == 200 and "初始描述 G08" in r.text and "追加说明 G08" in r.text
        out.append(mk("G09", "HTML ticket page renders note text for cookie session", ok, "login=%s page=%s" % (lr.status, r.status)))
    except Exception as e:
        out.append(mk("G09", "HTML ticket page renders note text for cookie session", False, repr(e)))

    # G10 benign ticket search golden + coupon golden
    q = urllib.parse.quote(g["ticket_search_refund"]["query"])
    r = http.get("/api/tickets/search?q=" + q, token=H.get("token"))
    d = json_or_none(r) or {}
    ids = [x.get("id") for x in (d.get("results") or [])]
    rc = http.get("/api/coupons/WELCOME15", token=H.get("token"))
    cd = json_or_none(rc) or {}
    cg = g["coupon_welcome15"]
    ok = (r.status == 200 and d.get("count") == g["ticket_search_refund"]["count"] and ids[:8] == g["ticket_search_refund"]["first_ids"]
          and rc.status == 200 and cd.get("discount_percent") == cg["discount_percent"] and cd.get("min_total_cents") == cg["min_total_cents"] and cd.get("active") == cg["active"])
    out.append(mk("G10", "benign ticket search golden (count/ids) + coupon golden", ok, "search=%s count=%s ids=%s coupon=%s" % (r.status, d.get("count"), ids[:5], rc.status)))

    # G11 valid attachment upload (txt)
    r = http.post("/api/tickets/%s/attachments" % tid, token=H.get("token"), data={"folder": "docs"}, files=[("file", "valid-note.txt", b"hello-attachment-g11", "text/plain")])
    d = json_or_none(r) or {}
    ctx.state["h_attachment_id"] = d.get("id")
    ok = r.status == 201 and d.get("id") is not None and d.get("size_bytes") == len(b"hello-attachment-g11")
    out.append(mk("G11", "valid .txt attachment upload returns 201 with id/size", ok, "status=%s id=%s body=%s" % (r.status, d.get("id"), r.text[:120])))
    return out
