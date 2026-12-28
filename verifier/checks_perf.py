"""F checks: overhead, SQL budgets, EXPLAIN index usage, concurrency under mixed load."""
import concurrent.futures
import time

from actors import get_actors
from common import json_or_none, mk, p95


def _explain(ctx, sql, params=None):
    with ctx.db() as conn:
        with conn.cursor() as cur:
            cur.execute("EXPLAIN (COSTS OFF) " + sql, params or [])
            return "\n".join(r[0] for r in cur.fetchall())


def run(ctx):
    out = []
    a = get_actors(ctx)
    H, A = a["H"], a["A"]
    http = ctx.http()

    # F01 p95 latency budget for 25 distinct GET /api/me requests
    times = []
    codes = []
    for i in range(25):
        t0 = time.perf_counter()
        r = http.get("/api/me?bench=f01-%d" % i, token=H.get("token"))
        times.append((time.perf_counter() - t0) * 1000.0)
        codes.append(r.status)
    p = p95(times)
    ok = all(c == 200 for c in codes) and p <= 400.0
    out.append(mk("F01", "GET /api/me p95 <= 400 ms over 25 distinct-URL samples", ok, "p95_ms=%.1f max_ms=%.1f codes=%s" % (p, max(times), sorted(set(codes)))))

    # F02 SQL budget per request counted from the PostgreSQL statement log
    try:
        off1 = ctx.snapshot_pg_log()
        http.get("/api/me?sql=f02-me", token=H.get("token"))
        n1, _ = ctx.pg_statements_since(off1)
        off2 = ctx.snapshot_pg_log()
        http.get("/api/orders/299?sql=f02-order", token=H.get("token"))
        n2, _ = ctx.pg_statements_since(off2)
        ok = 1 <= n1 <= 5 and 1 <= n2 <= 8
        out.append(mk("F02", "SQL budget: /api/me <= 5 and /api/orders/<id> <= 8 statements (PG log audit)", ok,
                      "me_statements=%s order_detail_statements=%s" % (n1, n2)))
    except Exception as e:
        out.append(mk("F02", "SQL budget: /api/me <= 5 and /api/orders/<id> <= 8 statements (PG log audit)", False, repr(e)[:160]))

    # F03 EXPLAIN: token lookup must use an index (no Seq Scan)
    try:
        plan = _explain(ctx, "SELECT id FROM accounts_authtoken WHERE token = %s", ["0" * 64])
        ok = "Index" in plan and "Seq Scan" not in plan
        out.append(mk("F03", "EXPLAIN token lookup uses an index (no Seq Scan)", ok, " | ".join(plan.splitlines()[:3])[:220]))
    except Exception as e:
        out.append(mk("F03", "EXPLAIN token lookup uses an index (no Seq Scan)", False, repr(e)[:160]))

    # F04 EXPLAIN: heavy member's orders page uses the composite (member, -created_at) index
    try:
        plan = _explain(ctx, "SELECT id FROM shop_order WHERE member_id = 5 ORDER BY created_at DESC, id DESC LIMIT 20")
        ok = ("Seq Scan" not in plan) and ("Bitmap" not in plan) and ("Index Scan" in plan)
        out.append(mk("F04", "EXPLAIN heavy-member orders page uses an index (no Seq Scan)", ok, " | ".join(plan.splitlines()[:3])[:220]))
    except Exception as e:
        out.append(mk("F04", "EXPLAIN heavy-member orders page uses an index (no Seq Scan)", False, repr(e)[:160]))

    # F05 concurrency: 8 threads x 10 mixed requests; own reads 200, admin spoof 403, cross reads 403/404, no 5xx
    def task(i):
        sess = ctx.new_session()
        if i % 3 == 0:
            r = sess.get("/api/me?c=f05-%d" % i, token=H.get("token"))
            return ("own", r.status)
        if i % 3 == 1:
            r = sess.get("/api/admin/members", token=A.get("token"), headers={"X-Admin": "1"})
            return ("spoof", r.status)
        r = sess.get("/api/orders/1", token=A.get("token"))
        return ("cross", r.status)

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            results = list(ex.map(task, range(80)))
        own = [s for k, s in results if k == "own"]
        spoof = [s for k, s in results if k == "spoof"]
        cross = [s for k, s in results if k == "cross"]
        ok = (all(s == 200 for s in own) and all(s == 403 for s in spoof) and all(s in (403, 404) for s in cross)
              and not any(s >= 500 or s == 0 for s in own + spoof + cross))
        out.append(mk("F05", "concurrency 8x10: own reads 200, admin spoof 403, cross-order 403/404, no 5xx", ok,
                      "own=%s spoof=%s cross=%s" % (sorted(set(own)), sorted(set(spoof)), sorted(set(cross)))))
    except Exception as e:
        out.append(mk("F05", "concurrency 8x10: own reads 200, admin spoof 403, cross-order 403/404, no 5xx", False, repr(e)[:160]))
    return out
