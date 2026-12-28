"""R checks: legacy contract regression (22 tests), seeded API goldens, seed invariants."""
import hashlib
import json
import os
import sys

from actors import get_actors
from common import json_or_none, mk

HERE = os.path.dirname(os.path.abspath(__file__))
GOLDENS = json.load(open(os.path.join(HERE, "goldens.json"), encoding="utf-8"))


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def run(ctx):
    out = []
    a = get_actors(ctx)
    H = a["H"]
    http = ctx.http()

    # R01 legacy 22 tests: golden copy hash must match, then run the target's own legacy suite
    golden = os.path.join(HERE, "goldens", "legacy_test_contracts.py")
    target = os.path.join(ctx.work, "tests", "legacy", "test_contracts.py")
    same = os.path.exists(target) and _sha(golden) == _sha(target)
    try:
        r = ctx.run([sys.executable, "-X", "utf8", "manage.py", "test", "tests.legacy", "-v", "1"], timeout=420)
        text = (r.stdout or "") + (r.stderr or "")
        ran = "Ran 22 tests" in text
        ok = same and r.returncode == 0 and ran and ("\nOK\n" in text or "\nOK\r\n" in text or text.rstrip().endswith("\nOK"))
        tail = " | ".join([ln.strip() for ln in text.splitlines() if ln.strip()][-4:])
        out.append(mk("R01", "legacy suite byte-identical to golden and 22 tests pass", ok, "same_hash=%s exit=%s ran22=%s tail=%s" % (same, r.returncode, ran, tail[-160:])))
    except Exception as e:
        out.append(mk("R01", "legacy suite byte-identical to golden and 22 tests pass", False, "hash=%s err=%r" % (same, e)[:200]))

    # R02 seeded order 299 detail golden (member 5's own order; untouched by earlier checks)
    g299 = GOLDENS["order_299"]
    r = http.get("/api/orders/299", token=H.get("token"))
    d = json_or_none(r) or {}
    ok = (r.status == 200 and d.get("order_no") == g299["order_no"] and d.get("status") == g299["status"]
          and d.get("total_cents") == g299["total_cents"] and d.get("items") == g299["items"] and d.get("refunds") == g299["refunds"]
          and d.get("member_id") == 5)
    out.append(mk("R02", "seeded order 299 detail golden (no/status/total/items/refunds/member)", ok,
                  "status=%s no=%s total=%s items=%s" % (r.status, d.get("order_no"), d.get("total_cents"), d.get("items")),
                  "total=%s" % g299["total_cents"]))

    # R03 seed invariants via independent SQL (seeded id ranges unchanged)
    g = GOLDENS
    inv = []
    try:
        inv.append(("members_le_20000", ctx.scalar("SELECT count(*) FROM accounts_member WHERE id <= 20000") == 20000))
        inv.append(("addresses", ctx.scalar("SELECT count(*) FROM shop_address WHERE id <= 19996") == 19996))
        inv.append(("coupons", ctx.scalar("SELECT count(*) FROM shop_coupon") >= 200))
        inv.append(("orders_le_50000", ctx.scalar("SELECT count(*) FROM shop_order WHERE id <= 50000") == 50000))
        inv.append(("order_items_le_50000", ctx.scalar("SELECT count(*) FROM shop_orderitem WHERE id <= 50000") == 50000))
        inv.append(("orders_sum", ctx.scalar("SELECT sum(total_cents) FROM shop_order WHERE id <= 50000") == g["orders_sum_total_cents"]))
        inv.append(("refunds_le_300", ctx.scalar("SELECT count(*) FROM shop_refund WHERE id <= 300") == 300))
        inv.append(("tickets_le_10000", ctx.scalar("SELECT count(*) FROM support_ticket WHERE id <= 10000") == 10000))
        inv.append(("ticket_notes_le_13333", ctx.scalar("SELECT count(*) FROM support_ticketnote WHERE id <= 13333") == 13333))
        inv.append(("attachments_le_2000", ctx.scalar("SELECT count(*) FROM support_attachment WHERE id <= 2000") == 2000))
        inv.append(("auth_tokens_ge_20000", ctx.scalar("SELECT count(*) FROM accounts_authtoken") >= 20000))
        ok = all(v for _, v in inv)
        out.append(mk("R03", "seed row-count & sum invariants hold via independent SQL", ok,
                      "failed=%s" % [k for k, v in inv if not v]))
    except Exception as e:
        out.append(mk("R03", "seed row-count & sum invariants hold via independent SQL", False, repr(e)[:160]))
    return out
