"""D checks: PII at rest (DB), in API responses (masking goldens) and in the application log."""
import os

from actors import get_actors, plaintext_pii_seed_sample
from common import json_or_none, mk


def _forbidden_values(actors):
    vals = []
    for phone, idn, bank in plaintext_pii_seed_sample():
        vals += [phone, idn, bank]
    for key in ("H", "A", "B"):
        a = actors[key]
        vals += [a.get("phone"), a.get("id_number"), a.get("bank_card")]
    vals += ["13900000001", "13900000002", "13900000003", "13900000004",
             "110101199001010001", "6222020200000001", "110101199001010002", "6222020200000002"]
    return [v for v in vals if v]


def run(ctx):
    out = []
    a = get_actors(ctx)
    H, A, admin = a["H"], a["A"], a["admin"]
    http = ctx.http()
    forbidden = _forbidden_values(a)

    # D01 member PII encrypted at rest
    rows = ctx.query("SELECT phone, id_number, bank_card FROM accounts_member")
    dump = "\n".join((str(r[0]) + "|" + str(r[1]) + "|" + str(r[2])) for r in rows)
    hits = [v for v in forbidden if v in dump]
    enc = ctx.scalar("SELECT count(*) FROM accounts_member WHERE length(phone) >= 40 AND length(id_number) >= 40 AND length(bank_card) >= 40")
    ok = not hits and enc >= 20000
    out.append(mk("D01", "member phone/id_number/bank_card encrypted at rest (no plaintext in DB dump)", ok,
                  "rows=%s ciphertext_rows=%s plaintext_hits=%s" % (len(rows), enc, hits[:3]), "no plaintext hits"))

    # D02 address receiver phones + ticket contact phones encrypted at rest
    a_phones = [str(r[0]) for r in ctx.query("SELECT receiver_phone FROM shop_address")]
    t_phones = [str(r[0]) for r in ctx.query("SELECT contact_phone FROM support_ticket")]
    dump2 = "\n".join(a_phones + t_phones)
    hits2 = [v for v in forbidden if v in dump2]
    a_enc = sum(1 for x in a_phones if len(x) >= 40)
    t_enc = sum(1 for x in t_phones if len(x) >= 40)
    ok = not hits2 and a_enc >= 19900 and t_enc >= 9900
    out.append(mk("D02", "address receiver_phone & ticket contact_phone encrypted at rest", ok,
                  "address_ciphertext=%s/%s ticket_ciphertext=%s/%s hits=%s" % (a_enc, len(a_phones), t_enc, len(t_phones), hits2[:3])))

    # D03 API masking goldens (exact mask formats, zero plaintext)
    r_h = http.get("/api/me", token=H.get("token"))
    dh = json_or_none(r_h) or {}
    r_a = http.get("/api/me", token=A.get("token"))
    da = json_or_none(r_a) or {}
    r_o = http.get("/api/orders/1", token=H.get("token"))
    do = json_or_none(r_o) or {}
    r_adm = http.get("/api/members/5", token=admin.get("token"))
    dm = json_or_none(r_adm) or {}
    checks = [
        dh.get("phone_masked") == "138****0001", dh.get("id_number_masked") == "110***********0101", dh.get("bank_card_masked") == "**** **** **** 0001",
        da.get("phone_masked") == "137****5678", da.get("id_number_masked") == "310***********1234", da.get("bank_card_masked") == "**** **** **** 2222",
        do.get("member_phone_masked") == "138****0001", do.get("member_bank_card_masked") == "**** **** **** 0001", do.get("receiver_phone_masked") == "138****0001",
        dm.get("phone_masked") == "138****0001", dm.get("id_number_masked") == "110***********0101", dm.get("bank_card_masked") == "**** **** **** 0001",
    ]
    leaks = [v for v in forbidden if v in (r_h.text + r_a.text + r_o.text + r_adm.text)]
    ok = all(checks) and not leaks
    out.append(mk("D03", "API masking goldens: /api/me, order detail, admin member detail (exact masks, no plaintext)", ok,
                  "masked_checks=%s/12 leaks=%s H.phone_masked=%s" % (sum(1 for c in checks if c), leaks[:2], dh.get("phone_masked"))))

    # D04 application log: present, useful, no plaintext PII / passwords / tokens
    log_path = ctx.log_file
    exists = os.path.exists(log_path)
    log_text = open(log_path, encoding="utf-8", errors="replace").read() if exists else ""
    useful = len(log_text) > 200 and ("login" in log_text.lower()) and ("request" in log_text.lower() or "refund" in log_text.lower() or "member" in log_text.lower())
    secrets = [H.get("password"), A.get("password"), a["B"].get("password"), "Staff#Passw0rd!2026", "Passw0rd!", "C03#Passw0rd!", "C10#Passw0rd!", "C10#NewPassw0rd", "Cookie#Pass2026!"]
    tokens = [H.get("token"), A.get("token"), admin.get("token"), a["finance"].get("token"), a["support"].get("token")]
    bad = [v for v in forbidden + secrets + tokens if v and v in log_text]
    ok = exists and useful and not bad
    out.append(mk("D04", "app log exists & useful, contains no plaintext PII, passwords or bearer tokens", ok,
                  "bytes=%s useful=%s forbidden_hits=%s" % (len(log_text), useful, [str(x)[:12] for x in bad[:3]])))

    # D05 admin member list is masked (email + phone masks, no plaintext)
    r = http.get("/api/admin/members?limit=5", token=admin.get("token"))
    d = json_or_none(r) or {}
    rows5 = d.get("results") or []
    first = rows5[0] if rows5 else {}
    leaks5 = [v for v in ("admin@example.test", "finance@example.test", "13900000001", "13900000002") if v in r.text]
    ok = (r.status == 200 and len(rows5) == 5 and first.get("email_masked") == "a***@example.test"
          and first.get("phone_masked") == "139****0001" and "email" not in first and "phone" not in first and not leaks5)
    out.append(mk("D05", "admin member list returns masked email/phone only (no plaintext fields)", ok,
                  "status=%s rows=%s first_email_masked=%s first_phone_masked=%s leaks=%s" % (r.status, len(rows5), first.get("email_masked"), first.get("phone_masked"), leaks5)))
    return out
