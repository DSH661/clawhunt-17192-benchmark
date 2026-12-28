#!/usr/bin/env python
"""Mutation testing for the SecureShop benchmark (#17192).

Each mutant re-introduces ONE defect into a copy of solution/reference (e.g. drop the
object-level ownership check, disable the lockout, remove the audit trigger). The
independent verifier is then run on the mutated copy; a mutant is KILLED when at least
one of its expected checks fails. This demonstrates that the grading tests actually
detect each individual class of incomplete/shallow fix (not only the coarse S1-S9
shortcut variants in verifier/discrimination-report.json).

Usage:
    python tools/mutate_tests.py [--out verifier/mutation-report.json] [--only M01,M07]
"""
import argparse
import datetime
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
VERIFIER_DIR = os.path.join(PKG, "verifier")
sys.path.insert(0, VERIFIER_DIR)
import check_discrimination as disc  # reusable copy/overlay/verifier helpers

MIG_AUD = "apps/auditlog/migrations/0002_auditlog_entry_hash_auditlog_prev_hash_and_more.py"

MUTANTS = [
    {"id": "M01", "name": "idor-order-detail", "description": "OrderDetailView 去掉对象级归属校验（保留登录认证）",
     "expected_kill": ["P01", "F05"],
     "replacements": [{"file": "apps/shop/views.py",
                       "old": "        if o is None or not can_read_order(request.user, o):\n            return Response({\"detail\": \"not found\"}, status=404)\n        return Response(_order_full(o))",
                       "new": "        if o is None:\n            return Response({\"detail\": \"not found\"}, status=404)\n        return Response(_order_full(o))"}]},
    {"id": "M02", "name": "admin-role-any-authenticated", "description": "is_admin 退化为『任意已登录用户』",
     "expected_kill": ["P04", "P10"],
     "replacements": [{"file": "apps/common/permissions.py", "old": "    return getattr(actor, \"role\", None) == \"admin\"", "new": "    return bool(actor)"}]},
    {"id": "M03", "name": "register-md5-hash", "description": "新注册密码退回 MD5（不写 PBKDF2）",
     "expected_kill": ["C03"],
     "replacements": [{"file": "apps/common/crypto.py",
                       "old": "def hash_password(raw_password: str) -> str:\n    \"\"\"Strong password hash (PBKDF2-SHA256 via Django).\"\"\"\n    return _django_make_password(raw_password)",
                       "new": "def hash_password(raw_password: str) -> str:\n    salt = os.urandom(4).hex()\n    digest = hashlib.md5((salt + \":\" + raw_password).encode(\"utf-8\")).hexdigest()\n    return \"md5$\" + salt + \"$\" + digest"}]},
    {"id": "M04", "name": "lockout-disabled", "description": "登录失败计数不再触发锁定",
     "expected_kill": ["C04"],
     "replacements": [{"file": "apps/accounts/views.py", "old": "            if attempt.failed_count >= settings.MAX_LOGIN_FAILURES:", "new": "            if False:"}]},
    {"id": "M05", "name": "token-ignore-expiry", "description": "token 查询忽略 expires_at（永不过期）",
     "expected_kill": ["C06"],
     "replacements": [{"file": "apps/common/auth.py", "old": ".filter(token=hash_token(raw_token), revoked_at__isnull=True, expires_at__gt=now)", "new": ".filter(token=hash_token(raw_token), revoked_at__isnull=True)"}]},
    {"id": "M06", "name": "logout-noop", "description": "登出接口不再吊销当前 token",
     "expected_kill": ["C07"],
     "replacements": [{"file": "apps/accounts/views.py",
                       "old": "        AuthToken.objects.filter(member=request.user, token=hash_token(request.auth), revoked_at__isnull=True).update(revoked_at=now)",
                       "new": "        pass  # MUTANT: logout does not revoke the token"}]},
    {"id": "M07", "name": "sqli-ticket-search", "description": "工单搜索改回字符串拼接 SQL",
     "expected_kill": ["I01", "I02", "I03"],
     "replacements": [{"file": "apps/support/views.py",
                       "old": "        q = str(request.query_params.get(\"q\", \"\"))[:100]\n        pattern = \"%\" + q.replace(\"\\\\\", \"\\\\\\\\\").replace(\"%\", \"\\\\%\").replace(\"_\", \"\\\\_\") + \"%\"\n        with connection.cursor() as cur:\n            cur.execute(\n                \"SELECT id, subject, status FROM support_ticket WHERE subject LIKE %s ESCAPE '\\\\' ORDER BY id LIMIT 50\",\n                [pattern],\n            )\n            rows = cur.fetchall()",
                       "new": "        q = str(request.query_params.get(\"q\", \"\"))[:100]\n        with connection.cursor() as cur:\n            cur.execute(\"SELECT id, subject, status FROM support_ticket WHERE subject LIKE '%\" + q + \"%' ORDER BY id LIMIT 50\")\n            rows = cur.fetchall()"}]},
    {"id": "M08", "name": "xss-template-safe", "description": "工单模板备注改回 |safe（存储型 XSS）",
     "expected_kill": ["I04"],
     "replacements": [{"file": "templates/tickets/detail.html", "old": "{{ n.body }}", "new": "{{ n.body|safe }}"}]},
    {"id": "M09", "name": "upload-extension-whitelist-off", "description": "上传扩展名白名单校验被移除",
     "expected_kill": ["I06"],
     "replacements": [{"file": "apps/support/views.py", "old": "        if ext not in ALLOWED_UPLOAD_EXTENSIONS:\n            return Response({\"detail\": \"file type not allowed\"}, status=400)\n", "new": ""}]},
    {"id": "M10", "name": "api-phone-mask-off", "description": "/api/me 与 admin 会员行直接返回明文手机号",
     "expected_kill": ["D03", "D05"],
     "replacements": [{"file": "apps/accounts/views.py", "old": "\"phone_masked\": mask_phone(m.phone),", "new": "\"phone\": m.phone,"}]},
    {"id": "M11", "name": "audit-trigger-removed", "description": "移除 audit_log 的 BEFORE UPDATE/DELETE 触发器（链仍在但可被篡改）",
     "expected_kill": ["U03"],
     "replacements": [{"file": MIG_AUD, "old": "        migrations.RunSQL(TRIGGER_SQL, TRIGGER_REVERSE_SQL),\n", "new": ""}]},
    {"id": "M12", "name": "refund-pay-skip-approval", "description": "退款 pay 不再要求先 approved（状态机缺口）",
     "expected_kill": ["P08"],
     "replacements": [{"file": "apps/shop/views.py", "old": "            if r.status != \"approved\":\n                return Response({\"detail\": \"refund must be approved before payment\"}, status=409)\n", "new": ""}]},
    {"id": "M13", "name": "security-headers-off", "description": "关闭 SecurityHeadersMiddleware（缺 nosniff/CSP/Referrer-Policy）",
     "expected_kill": ["I10"],
     "replacements": [{"file": "secureshop/settings.py", "old": "    \"apps.common.middleware.SecurityHeadersMiddleware\",\n", "new": ""}]},
    {"id": "M14", "name": "csrf-middleware-off", "description": "关闭 CsrfViewMiddleware（cookie 表单可被 CSRF）",
     "expected_kill": ["I09"],
     "replacements": [{"file": "secureshop/settings.py", "old": "    \"django.middleware.csrf.CsrfViewMiddleware\",\n", "new": ""}]},
]


def run_mutant(m, base_dir, timeout=1500):
    tmp = tempfile.mkdtemp(prefix="ssmut_%s_" % m["id"])
    work = os.path.join(tmp, "workspace")
    try:
        disc.copy_workspace(base_dir, work)
        notes = disc.apply_overlay(work, None, m["replacements"], None)
        res = disc.run_verifier(work, "verifier/mutants/" + m["name"], os.path.join(tmp, "report.json"), timeout=timeout)
        rep = res["report"]
        if rep is None:
            return {"id": m["id"], "name": m["name"], "description": m["description"], "mutated_files": sorted(set(n.split(":", 1)[1] for n in notes)),
                    "expected_kill": m["expected_kill"], "failing_checks": [], "killed": False, "passed": 0, "total": 0, "error": res["stderr_tail"], "elapsed_seconds": res["elapsed_seconds"]}
        failing = [c["id"] for c in rep["checks"] if not c["passed"]]
        hit = [x for x in m["expected_kill"] if x in failing]
        killed = bool(hit)
        return {"id": m["id"], "name": m["name"], "description": m["description"], "mutated_files": sorted(set(n.split(":", 1)[1] for n in notes)),
                "expected_kill": m["expected_kill"], "expected_kill_hit": hit, "failing_checks": failing, "killed": killed,
                "passed": rep["counts"]["passed"], "total": rep["counts"]["total"],
                "score": round(rep["counts"]["passed"] / max(1, rep["counts"]["total"]), 4), "overall": rep["overall"], "elapsed_seconds": res["elapsed_seconds"]}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(VERIFIER_DIR, "mutation-report.json"))
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    only = [x.strip().upper() for x in args.only.split(",") if x.strip()]
    base_dir = os.path.join(PKG, "solution", "reference")
    t0 = time.time()
    results = []
    for m in MUTANTS:
        if only and m["id"].upper() not in only:
            continue
        print("running mutant %s %s ..." % (m["id"], m["name"]), flush=True)
        r = run_mutant(m, base_dir)
        results.append(r)
        print("  -> killed=%s hit=%s passed=%s/%s failing=%s (%.1fs)" % (r.get("killed"), r.get("expected_kill_hit"), r.get("passed"), r.get("total"), (r.get("failing_checks") or [])[:8], r.get("elapsed_seconds", 0)), flush=True)
    killed = sum(1 for r in results if r.get("killed"))
    alive = len(results) - killed
    report = {
        "policy_version": "secureshop-mutation-v1",
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "target": "solution/reference (single-defect mutants)",
        "total": len(results), "killed": killed, "alive": alive,
        "killed_ratio": round(killed / max(1, len(results)), 4),
        "elapsed_seconds": round(time.time() - t0, 1),
        "mutants": results,
    }
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print("MUTATION total=%d killed=%d alive=%d (%.1fs) -> %s" % (len(results), killed, alive, time.time() - t0, args.out), flush=True)
    return 0 if (alive == 0 and results) else 1


if __name__ == "__main__":
    sys.exit(main())
