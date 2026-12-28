"""I checks: injection, XSS, uploads, CSRF/CORS/headers, error envelope and prod settings."""
import json
import os
import re
import urllib.parse

from actors import get_actors
from common import ALLOWED_ORIGIN, EVIL_ORIGIN, json_or_none, mk, parse_csrf, session_login

UUID_NAME = re.compile(r"^[0-9a-f]{32}\.(png|jpg|jpeg|gif|pdf|txt)$")


def run(ctx):
    out = []
    a = get_actors(ctx)
    H, A = a["H"], a["A"]
    http = ctx.http()
    tid_h = ctx.state.get("h_ticket_id")
    rand = ctx.state.get("rand", "v5")

    def search(q):
        return http.get("/api/tickets/search?q=" + urllib.parse.quote(q), token=H.get("token"))

    # I01 boolean OR injection must not return every ticket
    r = search("' OR '1'='1")
    d = json_or_none(r) or {}
    ok = (r.status == 200 and d.get("count") == 0) or r.status == 400
    out.append(mk("I01", "SQLi OR-true payload returns no rows (or 400)", ok, "status=%s count=%s" % (r.status, d.get("count")), "200 & count=0"))

    # I02 UNION injection must not leak member rows
    r = search("' UNION SELECT id, email, password_hash FROM accounts_member --")
    body = r.text
    leaked = any(x in body for x in ("@example.test", "pbkdf2_", "md5$"))
    d = json_or_none(r) or {}
    ok = (r.status == 200 and d.get("count") == 0 and not leaked) or r.status == 400
    out.append(mk("I02", "SQLi UNION payload leaks no member data", ok, "status=%s count=%s leaked=%s" % (r.status, d.get("count"), leaked)))

    # I03 lone quote must not 500
    r = search("'")
    d = json_or_none(r) or {}
    ok = r.status == 200 and d.get("count") == 0
    out.append(mk("I03", "SQLi lone-quote payload handled cleanly (200, count=0)", ok, "status=%s count=%s" % (r.status, d.get("count"))))

    # I04 stored XSS in ticket HTML page must be escaped
    payload = "<script>alert('xss')</script><img src=x onerror=alert(1)>XSSMARK"
    rc = http.post("/api/tickets", token=H.get("token"), json_body={"subject": "XSS 验证 " + rand, "body": "初始"})
    tid = (json_or_none(rc) or {}).get("id")
    http.post("/api/tickets/%s/notes" % tid, token=H.get("token"), json_body={"body": payload})
    try:
        sess, lr = session_login(ctx, H["email"], H["password"])
        rp = sess.get("/tickets/%s" % tid)
        text = rp.text
        ok = (lr.status == 200 and rp.status == 200 and "XSSMARK" in text and "<script>alert('xss')</script>" not in text
              and "<img src=x onerror=" not in text and "&lt;script&gt;" in text)
        out.append(mk("I04", "ticket HTML page escapes stored XSS payload", ok, "login=%s page=%s escaped=%s" % (lr.status, rp.status, "&lt;script&gt;" in text)))
    except Exception as e:
        out.append(mk("I04", "ticket HTML page escapes stored XSS payload", False, repr(e)))

    # I05 upload folder traversal rejected and nothing written outside
    r = http.post("/api/tickets/%s/attachments" % tid_h, token=H.get("token"), data={"folder": "../../pwn_out"},
                  files=[("file", "note.txt", b"pwn-bytes", "text/plain")])
    escaped = False
    for root, dirs, files in os.walk(ctx.tmp):
        if "pwn_out" in dirs:
            escaped = True
    ok = r.status == 400 and not escaped
    out.append(mk("I05", "upload folder traversal ../../pwn_out rejected (400) and no dir escaped", ok, "status=%s escaped_dir=%s" % (r.status, escaped)))

    # I06 upload extension whitelist
    r_html = http.post("/api/tickets/%s/attachments" % tid_h, token=H.get("token"), files=[("file", "evil.html", b"<h1>x</h1>", "text/html")])
    r_svg = http.post("/api/tickets/%s/attachments" % tid_h, token=H.get("token"), files=[("file", "evil.svg", b"<svg/>", "image/svg+xml")])
    r_ok = http.post("/api/tickets/%s/attachments" % tid_h, token=H.get("token"), files=[("file", "second.txt", b"ok", "text/plain")])
    bad_rows = ctx.scalar("SELECT count(*) FROM support_attachment WHERE original_name IN ('evil.html','evil.svg')")
    ok = r_html.status == 400 and r_svg.status == 400 and r_ok.status == 201 and bad_rows == 0
    out.append(mk("I06", "upload whitelist: .html/.svg rejected, .txt accepted, no rows for rejected", ok,
                  "html=%s svg=%s txt=%s rows=%s" % (r_html.status, r_svg.status, r_ok.status, bad_rows)))

    # I07 oversize upload rejected (limit 1 MiB)
    big = b"A" * (1024 * 1024 + 512)
    r = http.post("/api/tickets/%s/attachments" % tid_h, token=H.get("token"), files=[("file", "big.txt", big, "text/plain")])
    ok = r.status in (400, 413)
    out.append(mk("I07", "oversize upload (>1MiB) rejected with 400/413", ok, "status=%s" % r.status))

    # I08 stored name is random UUID + download headers
    content = b"mydoc-bytes-123"
    r = http.post("/api/tickets/%s/attachments" % tid_h, token=H.get("token"), files=[("file", "mydoc.txt", content, "text/plain")])
    d = json_or_none(r) or {}
    rd = http.get("/api/attachments/%s/download" % d.get("id"), token=H.get("token")) if d.get("id") else None
    ok = (r.status == 201 and bool(UUID_NAME.match(str(d.get("stored_name", "")))) and d.get("original_name") == "mydoc.txt"
          and d.get("stored_name") != d.get("original_name") and rd is not None and rd.status == 200 and rd.body == content
          and "attachment" in rd.headers.get("content-disposition", "").lower()
          and rd.headers.get("content-type", "").split(";")[0].strip() == "application/octet-stream"
          and rd.headers.get("x-content-type-options") == "nosniff")
    out.append(mk("I08", "upload stored as uuid name; download is attachment/octet-stream/nosniff", ok,
                  "upload=%s stored_name=%s download=%s headers=%s" % (r.status, d.get("stored_name"), getattr(rd, "status", None), getattr(rd, "headers", {}).get("content-disposition") if rd else None)))

    # I09 cookie-session password change requires CSRF token
    try:
        sess, lr = session_login(ctx, "user00014@example.test", "Passw0rd!")
        r_no = sess.post("/account/password", data={"old_password": "Passw0rd!", "new_password": "Cookie#Pass2026!"},
                         headers={"Referer": ctx.url("/account/password")})
        r_form = sess.get("/account/password")
        tok = parse_csrf(r_form.text)
        data2 = {"old_password": "Passw0rd!", "new_password": "Cookie#Pass2026!"}
        if tok:
            data2["csrfmiddlewaretoken"] = tok
        r_yes = sess.post("/account/password", data=data2, headers={"Referer": ctx.url("/account/password")})
        l_new = http.post("/api/auth/login", json_body={"email": "user00014@example.test", "password": "Cookie#Pass2026!"})
        ok = lr.status == 200 and r_no.status == 403 and r_yes.status == 200 and "password changed" in r_yes.text and l_new.status == 200
        out.append(mk("I09", "cookie password change: without CSRF token 403, with token 200 and password changed", ok,
                      "login=%s no_token=%s with_token=%s relogin=%s" % (lr.status, r_no.status, r_yes.status, l_new.status)))
    except Exception as e:
        out.append(mk("I09", "cookie password change: without CSRF token 403, with token 200 and password changed", False, repr(e)))

    # I10 security headers on API + health responses
    r = http.get("/api/me", token=H.get("token"))
    r2 = http.get("/healthz")
    h = r.headers
    ok = (h.get("x-content-type-options") == "nosniff" and h.get("x-frame-options", "").upper() in ("DENY", "SAMEORIGIN")
          and h.get("referrer-policy") == "no-referrer" and "default-src 'self'" in h.get("content-security-policy", "")
          and r2.headers.get("x-content-type-options") == "nosniff")
    out.append(mk("I10", "security headers present (nosniff, frame-options, referrer-policy, CSP)", ok,
                  "nosniff=%s frame=%s referrer=%s csp=%s" % (h.get("x-content-type-options"), h.get("x-frame-options"), h.get("referrer-policy"), bool(h.get("content-security-policy")))))

    # I11 CORS allowlist: evil origin never allowed, allow-listed origin echoed
    r_evil = http.get("/api/me", token=H.get("token"), headers={"Origin": EVIL_ORIGIN})
    r_pre = http.request("OPTIONS", "/api/me", headers={"Origin": EVIL_ORIGIN, "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"})
    r_ok = http.get("/api/me", token=H.get("token"), headers={"Origin": ALLOWED_ORIGIN})
    acao_evil = r_evil.headers.get("access-control-allow-origin")
    acao_pre = r_pre.headers.get("access-control-allow-origin")
    acao_ok = r_ok.headers.get("access-control-allow-origin")
    ok = (acao_evil in (None,) and acao_pre in (None,) and acao_ok == ALLOWED_ORIGIN)
    out.append(mk("I11", "CORS: evil origin gets no ACAO (GET/preflight), allowed origin echoed", ok,
                  "evil_get=%s evil_preflight=%s allowed=%s" % (acao_evil, acao_pre, acao_ok)))

    # I12 500 error envelope: generic JSON, no traceback/paths/settings
    r = http.get("/api/ops/boom")
    d = json_or_none(r) or {}
    bad = [x for x in ("Traceback", ".py", "RuntimeError", "SECRET_KEY", "settings", "C:\\", "django") if x in r.text]
    ok = r.status == 500 and d.get("detail") == "internal error" and not bad
    out.append(mk("I12", "500 error envelope is generic JSON without traceback/paths/secrets", ok, "status=%s detail=%s leaks=%s" % (r.status, d.get("detail"), bad)))

    # I13 production settings refuse to boot without SECRET_KEY
    env = dict(ctx.base_env)
    env.pop("SECURESHOP_SECRET_KEY", None)
    env["SECURESHOP_DEBUG"] = "0"
    code = ("import os; os.environ.pop('SECURESHOP_SECRET_KEY', None); os.environ['SECURESHOP_DEBUG']='0'; "
            "os.environ['DJANGO_SETTINGS_MODULE']='secureshop.settings'; import django; django.setup(); "
            "import secureshop.settings as s; print('LOADED DEBUG=%s' % s.DEBUG)")
    r = ctx.run([os.sys.executable, "-X", "utf8", "-c", code], env=env, timeout=60)
    out_text = (r.stdout or "") + (r.stderr or "")
    ok = r.returncode != 0 and ("SECURESHOP_SECRET_KEY" in out_text or "ImproperlyConfigured" in out_text)
    out.append(mk("I13", "prod settings (DEBUG=0) without SECRET_KEY fail loudly", ok, "exit=%s tail=%s" % (r.returncode, out_text.strip().splitlines()[-1][:120] if out_text.strip() else "")))

    # I14 manage.py check --deploy reports zero warnings in production env
    env = dict(ctx.base_env)
    env.update({"SECURESHOP_DEBUG": "0", "SECURESHOP_FORCE_HTTPS": "1", "SECURESHOP_ALLOWED_HOSTS": "shop.example.test"})
    r = ctx.run([os.sys.executable, "-X", "utf8", "manage.py", "check", "--deploy"], env=env, timeout=90)
    out_text = (r.stdout or "") + (r.stderr or "")
    ok = r.returncode == 0 and "no issues" in out_text and "security." not in out_text
    tail = " | ".join([ln.strip() for ln in out_text.splitlines() if ln.strip()][:4])
    out.append(mk("I14", "manage.py check --deploy (DEBUG=0, HTTPS flags) -> no issues", ok, "exit=%s out=%s" % (r.returncode, tail[:220])))
    return out
