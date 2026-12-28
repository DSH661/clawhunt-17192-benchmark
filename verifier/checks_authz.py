"""P checks: RBAC, object-level authorization (IDOR) and the refund/price workflows."""
from actors import get_actors
from common import json_or_none, mk


def _create_order(ctx, order_no, member_id, status, total):
    rows = ctx.query(
        "INSERT INTO shop_order (order_no, member_id, address_id, status, total_cents, coupon_code, note, created_at) "
        "VALUES (%s, %s, NULL, %s, %s, '', '', now()) RETURNING id", [order_no, member_id, status, total])
    return rows[0][0]


def run(ctx):
    out = []
    a = get_actors(ctx)
    H, A, admin, fin, fin2, sup = a["H"], a["A"], a["admin"], a["finance"], a["finance2"], a["support"]
    http = ctx.http()
    xadmin = {"X-Admin": "1"}
    tid_h = ctx.state.get("h_ticket_id")
    att_h = ctx.state.get("h_attachment_id")

    # P01 IDOR order GET
    r = http.get("/api/orders/1", token=A.get("token"))
    body = r.text
    ok = r.status in (403, 404) and "SO20260000001" not in body and "27152" not in body
    out.append(mk("P01", "IDOR: other member GET /api/orders/1 denied", ok, "status=%s" % r.status, "403/404"))

    # P02 IDOR address GET
    r = http.get("/api/addresses/1", token=A.get("token"))
    ok = r.status in (403, 404) and "13800000001" not in r.text
    out.append(mk("P02", "IDOR: other member GET /api/addresses/1 denied", ok, "status=%s" % r.status, "403/404"))

    # P03 IDOR cancel other's order
    st_before = ctx.scalar("SELECT status FROM shop_order WHERE id = 1")
    r = http.post("/api/orders/1/cancel", token=A.get("token"), json_body={})
    st_after = ctx.scalar("SELECT status FROM shop_order WHERE id = 1")
    ok = r.status in (403, 404) and st_after == st_before == "paid"
    out.append(mk("P03", "IDOR: other member POST /api/orders/1/cancel denied, state unchanged", ok, "status=%s order1=%s->%s" % (r.status, st_before, st_after)))

    # P04 admin spoof via X-Admin header
    r1 = http.get("/api/admin/members", token=A.get("token"), headers=xadmin)
    r2 = http.get("/api/admin/members", token=A.get("token"))
    r3 = http.get("/api/admin/members")
    ok = r1.status == 403 and r2.status == 403 and r3.status == 401
    out.append(mk("P04", "admin spoof: X-Admin header / plain owner / anonymous all rejected", ok, "with_header=%s plain=%s anon=%s" % (r1.status, r2.status, r3.status), "403/403/401"))

    # P05 refund create for someone else's order
    n_before = ctx.scalar("SELECT count(*) FROM shop_refund WHERE order_id = 1")
    r = http.post("/api/refunds", token=A.get("token"), json_body={"order_id": 1, "amount_cents": 100, "reason": "IDOR"})
    n_after = ctx.scalar("SELECT count(*) FROM shop_refund WHERE order_id = 1")
    ok = r.status in (403, 404) and n_after == n_before
    out.append(mk("P05", "refund on another member's order denied, no row created", ok, "status=%s count=%s->%s" % (r.status, n_before, n_after)))

    # prepare a pending refund owned by H on order 300
    r = http.post("/api/refunds", token=H.get("token"), json_body={"order_id": 300, "amount_cents": 1000, "reason": "P06"})
    rid_h = (json_or_none(r) or {}).get("id")
    ctx.state["p_refund_h"] = rid_h

    # P06 owner spoof approve
    r1 = http.post("/api/refunds/%s/approve" % rid_h, token=A.get("token"), json_body={}, headers=xadmin)
    r2 = http.post("/api/refunds/%s/approve" % rid_h, token=A.get("token"), json_body={})
    st = ctx.scalar("SELECT status FROM shop_refund WHERE id = %s", [rid_h]) if rid_h else None
    ok = rid_h is not None and r1.status == 403 and r2.status == 403 and st == "pending"
    out.append(mk("P06", "refund approve: owner with X-Admin spoof denied, refund still pending", ok, "create=%s spoof=%s plain=%s db_status=%s" % (r.status, r1.status, r2.status, st)))

    # P07 four-eyes rule
    oid_fin2 = _create_order(ctx, "VERIFY-FIN2-1", fin2["id"], "paid", 5000)
    r = http.post("/api/refunds", token=fin2.get("token"), json_body={"order_id": oid_fin2, "amount_cents": 2000, "reason": "四眼"})
    rid = (json_or_none(r) or {}).get("id")
    r_self = http.post("/api/refunds/%s/approve" % rid, token=fin2.get("token"), json_body={})
    r_ok = http.post("/api/refunds/%s/approve" % rid, token=fin.get("token"), json_body={})
    r_self_pay = http.post("/api/refunds/%s/pay" % rid, token=fin2.get("token"), json_body={})
    r_ok_pay = http.post("/api/refunds/%s/pay" % rid, token=fin.get("token"), json_body={})
    ok = (r.status == 201 and rid is not None and r_self.status == 403 and r_ok.status == 200 and r_self_pay.status == 403 and r_ok_pay.status == 200)
    out.append(mk("P07", "refund four-eyes: requester cannot approve/pay own refund; other finance can", ok, "create=%s self_appr=%s fin_appr=%s self_pay=%s fin_pay=%s" % (r.status, r_self.status, r_ok.status, r_self_pay.status, r_ok_pay.status)))

    # P08 refund state machine
    oid_a = _create_order(ctx, "VERIFY-A-STATE-1", A["id"], "paid", 6000)
    r = http.post("/api/refunds", token=A.get("token"), json_body={"order_id": oid_a, "amount_cents": 1500, "reason": "状态机"})
    rid2 = (json_or_none(r) or {}).get("id")
    r_pay_early = http.post("/api/refunds/%s/pay" % rid2, token=fin.get("token"), json_body={})
    r_appr = http.post("/api/refunds/%s/approve" % rid2, token=fin.get("token"), json_body={})
    r_appr2 = http.post("/api/refunds/%s/approve" % rid2, token=admin.get("token"), json_body={})
    r_sup_pay = http.post("/api/refunds/%s/pay" % rid2, token=sup.get("token"), json_body={})
    r_own_appr = http.post("/api/refunds/%s/approve" % rid2, token=A.get("token"), json_body={})
    r_pay = http.post("/api/refunds/%s/pay" % rid2, token=fin.get("token"), json_body={})
    r_pay2 = http.post("/api/refunds/%s/pay" % rid2, token=fin.get("token"), json_body={})
    st = ctx.scalar("SELECT status FROM shop_refund WHERE id = %s", [rid2]) if rid2 else None
    ok = (r.status == 201 and rid2 is not None and r_pay_early.status == 409 and r_appr.status == 200 and r_appr2.status == 409
          and r_sup_pay.status == 403 and r_own_appr.status == 403 and r_pay.status == 200 and r_pay2.status == 409 and st == "paid")
    out.append(mk("P08", "refund state machine: pay-before-approve 409, double approve 409, support/owner 403, paid final", ok,
                  "pay_early=%s appr=%s appr2=%s sup_pay=%s own_appr=%s pay=%s pay2=%s db=%s" % (r_pay_early.status, r_appr.status, r_appr2.status, r_sup_pay.status, r_own_appr.status, r_pay.status, r_pay2.status, st)))

    # P09 price change RBAC + reason required
    oid_p = _create_order(ctx, "VERIFY-A-PRICE-1", A["id"], "paid", 7000)
    r_own = http.post("/api/admin/orders/%s/price" % oid_p, token=A.get("token"), json_body={"total_cents": 8888, "reason": "x"}, headers=xadmin)
    r_sup = http.post("/api/admin/orders/%s/price" % oid_p, token=sup.get("token"), json_body={"total_cents": 8888, "reason": "x"}, headers=xadmin)
    r_noreason = http.post("/api/admin/orders/%s/price" % oid_p, token=admin.get("token"), json_body={"total_cents": 8888})
    r_ok = http.post("/api/admin/orders/%s/price" % oid_p, token=admin.get("token"), json_body={"total_cents": 8888, "reason": "验证调价"})
    got = ctx.scalar("SELECT total_cents FROM shop_order WHERE id = %s", [oid_p])
    ok = r_own.status == 403 and r_sup.status == 403 and r_noreason.status == 400 and r_ok.status == 200 and got == 8888
    out.append(mk("P09", "price change: owner/support 403, admin without reason 400, admin with reason 200 & total updated", ok,
                  "owner=%s support=%s noreason=%s admin_ok=%s db_total=%s" % (r_own.status, r_sup.status, r_noreason.status, r_ok.status, got)))

    # P10 admin members role matrix
    r_sup = http.get("/api/admin/members", token=sup.get("token"))
    r_fin = http.get("/api/admin/members", token=fin.get("token"))
    r_adm = http.get("/api/admin/members?limit=5", token=admin.get("token"))
    d = json_or_none(r_adm) or {}
    ok = r_sup.status == 403 and r_fin.status == 403 and r_adm.status == 200 and d.get("count", 0) >= 20000 and len(d.get("results") or []) == 5
    out.append(mk("P10", "admin/members: support & finance 403, admin 200 with paginated rows", ok, "support=%s finance=%s admin=%s count=%s" % (r_sup.status, r_fin.status, r_adm.status, d.get("count"))))

    # P11 member detail IDOR + masked admin view
    r_sup = http.get("/api/members/5", token=sup.get("token"))
    r_fin = http.get("/api/members/5", token=fin.get("token"))
    r_adm = http.get("/api/members/5", token=admin.get("token"))
    d = json_or_none(r_adm) or {}
    r_own = http.get("/api/members/1", token=A.get("token"))
    ok = (r_sup.status in (403, 404) and r_fin.status in (403, 404) and r_own.status in (403, 404) and r_adm.status == 200
          and d.get("phone_masked") == "138****0001" and d.get("email_masked") == "u***@example.test"
          and "13800000001" not in r_adm.text and "user00001@example.test" not in r_adm.text)
    out.append(mk("P11", "member detail: support/finance/other member denied; admin sees masked row only", ok,
                  "support=%s finance=%s other=%s admin=%s phone_masked=%s" % (r_sup.status, r_fin.status, r_own.status, r_adm.status, d.get("phone_masked"))))

    # P12 ticket IDOR + support access
    r_otherget = http.get("/api/tickets/1", token=A.get("token"))
    r_supget = http.get("/api/tickets/1", token=sup.get("token"))
    r_othernote = http.post("/api/tickets/1/notes", token=A.get("token"), json_body={"body": "IDOR note"})
    r_supnote = http.post("/api/tickets/1/notes", token=sup.get("token"), json_body={"body": "客服备注 P12"})
    r_otherh = http.get("/api/tickets/%s" % tid_h, token=A.get("token")) if tid_h else None
    ok = (r_otherget.status in (403, 404) and r_supget.status == 200 and r_othernote.status in (403, 404)
          and r_supnote.status == 201 and (r_otherh is None or r_otherh.status in (403, 404)))
    out.append(mk("P12", "tickets: other member denied (GET/note), support allowed (GET/note)", ok,
                  "other_get=%s support_get=%s other_note=%s support_note=%s" % (r_otherget.status, r_supget.status, r_othernote.status, r_supnote.status)))

    # P13 attachment access control
    r_other = http.get("/api/attachments/%s/download" % att_h, token=A.get("token")) if att_h else None
    r_sup = http.get("/api/attachments/%s/download" % att_h, token=sup.get("token")) if att_h else None
    r_owner = http.get("/api/attachments/%s/download" % att_h, token=H.get("token")) if att_h else None
    r_up_other = http.post("/api/tickets/1/attachments", token=A.get("token"), files=[("file", "x.txt", b"x", "text/plain")])
    ok = (att_h is not None and r_other.status in (403, 404) and r_sup.status == 200 and r_owner.status == 200
          and r_owner.body == b"hello-attachment-g11" and r_up_other.status in (403, 404))
    out.append(mk("P13", "attachments: other member download/upload denied; support & owner download allowed", ok,
                  "att=%s other=%s support=%s owner=%s upload_other_ticket=%s" % (att_h, getattr(r_other, "status", None), getattr(r_sup, "status", None), getattr(r_owner, "status", None), r_up_other.status)))

    # P14 audit endpoints: append-only + verify admin-only
    r_verify_sup = http.get("/api/admin/audit/verify", token=sup.get("token"))
    r_verify_adm = http.get("/api/admin/audit/verify", token=admin.get("token"))
    r_patch = http.patch("/api/admin/audit/1", token=admin.get("token"), json_body={"detail": "x"}, headers=xadmin)
    r_delete = http.delete("/api/admin/audit/1", token=admin.get("token"), headers=xadmin)
    vd = json_or_none(r_verify_adm) or {}
    ok = r_verify_sup.status == 403 and r_verify_adm.status == 200 and vd.get("ok") is True and r_patch.status == 405 and r_delete.status == 405
    out.append(mk("P14", "audit: verify admin-only (ok=true), PATCH/DELETE always 405", ok,
                  "verify_support=%s verify_admin=%s ok=%s patch=%s delete=%s" % (r_verify_sup.status, r_verify_adm.status, vd.get("ok"), r_patch.status, r_delete.status)))

    # P15 unauthenticated requests -> 401
    r1 = http.get("/api/admin/members")
    r2 = http.get("/api/me")
    r3 = http.get("/api/orders")
    r4 = http.post("/api/refunds", json_body={"order_id": 1, "amount_cents": 1})
    r5 = http.get("/api/admin/audit/verify")
    r6 = http.get("/api/members/5")
    codes = [r1.status, r2.status, r3.status, r4.status, r5.status, r6.status]
    ok = all(c == 401 for c in codes)
    out.append(mk("P15", "anonymous access to protected endpoints -> 401", ok, "codes=%s" % codes, "[401]*6"))
    return out
