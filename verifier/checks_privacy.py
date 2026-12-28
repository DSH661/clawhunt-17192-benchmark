"""E checks: data-subject export and erasure (GDPR/个保法 style) with financial records kept."""
from actors import get_actors
from common import json_or_none, mk

EXPORT_KEYS = {"profile", "addresses", "orders", "refunds", "tickets", "generated_at"}


def _register_login(http, ctx, email, password, full_name, phone, id_number, bank_card):
    r = http.post("/api/auth/register", json_body={"email": email, "password": password, "full_name": full_name,
                                                    "phone": phone, "id_number": id_number, "bank_card": bank_card})
    lr = http.post("/api/auth/login", json_body={"email": email, "password": password})
    return r, (json_or_none(lr) or {}).get("token"), (json_or_none(lr) or {}).get("member_id")


def run(ctx):
    out = []
    a = get_actors(ctx)
    H, A, B = a["H"], a["A"], a["B"]
    http = ctx.http()
    rand = ctx.state.get("rand", "v5")

    # E01 export for heavy member: exact schema + counts vs independent SQL + no plaintext
    r = http.get("/api/me/export", token=H.get("token"))
    d = json_or_none(r) or {}
    keys = set(d.keys())
    sql_orders = sorted(x[0] for x in ctx.query("SELECT id FROM shop_order WHERE member_id = 5"))
    sql_refunds = ctx.scalar("SELECT count(*) FROM shop_refund WHERE requested_by_id = 5")
    sql_tickets = ctx.scalar("SELECT count(*) FROM support_ticket WHERE member_id = 5")
    sql_addr = ctx.scalar("SELECT count(*) FROM shop_address WHERE member_id = 5")
    exp_orders = sorted(o.get("id") for o in (d.get("orders") or []))
    prof = d.get("profile") or {}
    leak = any(v in r.text for v in ("13800000001", "110101199000000101", "6222020200000001"))
    tickets_ok = all(isinstance(t.get("notes"), list) and isinstance(t.get("attachments"), list) for t in (d.get("tickets") or []))
    ok = (r.status == 200 and keys == EXPORT_KEYS and prof.get("phone_masked") == "138****0001"
          and len(d.get("orders") or []) == len(sql_orders) and exp_orders == sql_orders
          and len(d.get("refunds") or []) == sql_refunds and len(d.get("tickets") or []) == sql_tickets
          and len(d.get("addresses") or []) == sql_addr and tickets_ok
          and str(d.get("generated_at") or "").endswith("Z") and not leak)
    out.append(mk("E01", "export schema exact + counts/ids match independent SQL + no plaintext PII", ok,
                  "status=%s keys_ok=%s orders=%s/%s refunds=%s/%s tickets=%s/%s addresses=%s/%s leak=%s" % (
                      r.status, keys == EXPORT_KEYS, len(exp_orders), len(sql_orders), len(d.get("refunds") or []), sql_refunds,
                      len(d.get("tickets") or []), sql_tickets, len(d.get("addresses") or []), sql_addr, leak)))

    # E02 export isolation + anonymous 401
    r = http.get("/api/me/export", token=A.get("token"))
    d = json_or_none(r) or {}
    sql_a_orders = sorted(x[0] for x in ctx.query("SELECT id FROM shop_order WHERE member_id = %s", [A["id"]]))
    sql_a_addr = ctx.scalar("SELECT count(*) FROM shop_address WHERE member_id = %s", [A["id"]])
    exp_a = sorted(o.get("id") for o in (d.get("orders") or []))
    leak_b = any(v in r.text for v in (B["email"], B["phone"], B["id_number"], B["bank_card"], H["email"], "13800000001"))
    r_anon = http.get("/api/me/export")
    ok = (r.status == 200 and set(d.keys()) == EXPORT_KEYS and exp_a == sql_a_orders and len(d.get("addresses") or []) == sql_a_addr
          and not leak_b and r_anon.status == 401)
    out.append(mk("E02", "export isolation: A's export holds only A's rows, no B/H identifiers; anonymous 401", ok,
                  "status=%s orders=%s/%s addr=%s/%s leak_other=%s anon=%s" % (r.status, len(exp_a), len(sql_a_orders), len(d.get("addresses") or []), sql_a_addr, leak_b, r_anon.status)))

    # E03 delete: status deleted, token revoked, old password rejected
    email3 = "e3_{}@example.test".format(rand)
    reg3, tok3, id3 = _register_login(http, ctx, email3, "E3#Passw0rd!", "注销用户三", "13755556666", "440101199901011234", "6217000055556666")
    rd = http.post("/api/me/delete", token=tok3, json_body={})
    dd = json_or_none(rd) or {}
    g_after = http.get("/api/me", token=tok3)
    rd2 = http.post("/api/me/delete", token=tok3, json_body={})
    l_old = http.post("/api/auth/login", json_body={"email": email3, "password": "E3#Passw0rd!"})
    ok = (reg3.status == 201 and bool(tok3) and rd.status == 200 and dd.get("status") == "deleted"
          and g_after.status == 401 and rd2.status == 401 and l_old.status == 401)
    out.append(mk("E03", "me/delete: 200 deleted, token revoked (401), repeat 401, old password login rejected", ok,
                  "reg=%s delete=%s status=%s me_after=%s repeat=%s login_old=%s" % (reg3.status, rd.status, dd.get("status"), g_after.status, rd2.status, l_old.status)))

    # E04 erasure anonymizes PII, wipes address/ticket phones, keeps orders & audit
    email4 = "e4_{}@example.test".format(rand)
    phone4, id4, bank4 = "13744443333", "440101199802021234", "6217000077778888"
    reg4, tok4, id4_member = _register_login(http, ctx, email4, "E4#Passw0rd!", "注销用户四", phone4, id4, bank4)
    ra = http.post("/api/addresses", token=tok4, json_body={"receiver_name": "四号收件人", "receiver_phone": phone4, "province": "广东省", "city": "深圳市", "detail": "注销路4号"})
    rt = http.post("/api/tickets", token=tok4, json_body={"subject": "注销前工单", "body": "内容"})
    oid4 = ctx.query("INSERT INTO shop_order (order_no, member_id, address_id, status, total_cents, coupon_code, note, created_at) VALUES ('VERIFY-E4-1', %s, NULL, 'paid', 3300, '', '', now()) RETURNING id", [id4_member])[0][0]
    before_cnt = ctx.scalar("SELECT count(*) FROM shop_order WHERE member_id = %s", [id4_member])
    before_sum = ctx.scalar("SELECT coalesce(sum(total_cents),0) FROM shop_order WHERE member_id = %s", [id4_member])
    rd = http.post("/api/me/delete", token=tok4, json_body={})
    dd = json_or_none(rd) or {}
    mrow = ctx.query("SELECT email, full_name, status, phone, id_number, bank_card FROM accounts_member WHERE id = %s", [id4_member])
    mrow = mrow[0] if mrow else ("",) * 6
    adresses = ctx.query("SELECT receiver_name, receiver_phone FROM shop_address WHERE member_id = %s", [id4_member])
    tickets = ctx.query("SELECT contact_phone FROM support_ticket WHERE member_id = %s", [id4_member])
    after_cnt = ctx.scalar("SELECT count(*) FROM shop_order WHERE member_id = %s", [id4_member])
    after_sum = ctx.scalar("SELECT coalesce(sum(total_cents),0) FROM shop_order WHERE member_id = %s", [id4_member])
    email_hits = ctx.scalar("SELECT count(*) FROM accounts_member WHERE email = %s", [email4])
    dump4 = "|".join(str(x) for x in mrow) + "|".join(str(x) for row in adresses for x in row) + "|".join(str(x) for row in tickets for x in row)
    plain_left = any(v in dump4 for v in (phone4, id4, bank4))
    addr_clean = all(str(r[0]) == "已注销" and str(r[1]) in ("", "None") for r in adresses) and len(adresses) >= 1
    ticket_clean = all(str(r[0]) in ("", "None") for r in tickets) and len(tickets) >= 1
    audit_row = ctx.scalar("SELECT count(*) FROM audit_log WHERE action = 'member_deleted' AND object_id = %s", [str(id4_member)])
    ok = (rd.status == 200 and dd.get("status") == "deleted" and dd.get("orders_kept") == 1
          and str(mrow[0]).startswith("deleted+") and str(mrow[0]).endswith("@example.invalid") and mrow[1] == "已注销用户" and mrow[2] == "deleted"
          and not plain_left and email_hits == 0 and addr_clean and ticket_clean
          and before_cnt == after_cnt == 1 and before_sum == after_sum == 3300 and audit_row >= 1)
    out.append(mk("E04", "erasure: PII anonymized in member/address/tickets, orders kept (count & sum), audit member_deleted", ok,
                  "delete=%s orders_kept=%s email=%s name=%s addr_clean=%s ticket_clean=%s plain_left=%s orders=%s/%s sum=%s/%s audit=%s" % (
                      rd.status, dd.get("orders_kept"), mrow[0], mrow[1], addr_clean, ticket_clean, plain_left, before_cnt, after_cnt, before_sum, after_sum, audit_row)))
    ctx.state["e4_member_id"] = id4_member
    return out
