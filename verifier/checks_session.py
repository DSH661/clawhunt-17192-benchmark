"""C checks: password hashing, lockout, bearer-token TTL / rotation / revocation, password change."""
import re
import time

from actors import get_actors
from common import json_or_none, mk

HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _login(http, email, password, base=None):
    return http.post((base or "") + "/api/auth/login", json_body={"email": email, "password": password})


def run(ctx):
    out = []
    get_actors(ctx)
    http = ctx.http()

    # C01 legacy md5 hash upgrades on successful login
    email = "user00008@example.test"
    before = ctx.scalar("SELECT password_hash FROM accounts_member WHERE email = %s", [email])
    r = _login(http, email, "Passw0rd!")
    after = ctx.scalar("SELECT password_hash FROM accounts_member WHERE email = %s", [email])
    ok = r.status == 200 and str(before).startswith("md5$") and str(after).startswith("pbkdf2_sha256$") and "md5$" not in str(after)
    out.append(mk("C01", "legacy md5 login succeeds and transparently upgrades hash to PBKDF2", ok,
                  "login=%s before=%s after=%s" % (r.status, str(before)[:14], str(after)[:20]), "pbkdf2_sha256$..."))

    # C02 upgraded account logs in again; wrong password rejected
    r1 = _login(http, email, "Passw0rd!")
    r2 = _login(http, email, "WrongPass!1")
    after2 = ctx.scalar("SELECT password_hash FROM accounts_member WHERE email = %s", [email])
    ok = r1.status == 200 and r2.status == 401 and str(after2).startswith("pbkdf2_sha256$")
    out.append(mk("C02", "upgraded account: correct password 200, wrong password 401", ok, "ok=%s bad=%s" % (r1.status, r2.status)))

    # C03 new registrations store PBKDF2
    email_c03 = "c03_{}@example.test".format(ctx.state.get("rand", "v5"))
    r = http.post("/api/auth/register", json_body={"email": email_c03, "password": "C03#Passw0rd!", "full_name": "C03"})
    h = ctx.scalar("SELECT password_hash FROM accounts_member WHERE email = %s", [email_c03])
    ok = r.status == 201 and str(h).startswith("pbkdf2_sha256$")
    out.append(mk("C03", "new registration stores PBKDF2 (not md5)", ok, "register=%s hash=%s" % (r.status, str(h)[:18])))

    # C04 lockout after 5 failed attempts (6th attempt with the correct password -> 429 + Retry-After)
    email_c04 = "user00009@example.test"
    codes = []
    for _ in range(5):
        codes.append(_login(http, email_c04, "WrongPass!1").status)
    r6 = _login(http, email_c04, "Passw0rd!")
    ra = r6.headers.get("retry-after")
    ok = codes == [401] * 5 and r6.status == 429 and ra is not None and ra.isdigit() and int(ra) >= 1
    out.append(mk("C04", "login lockout: 5 failures -> 6th attempt (even correct) 429 + Retry-After", ok,
                  "codes=%s sixth=%s retry_after=%s" % (codes, r6.status, ra), "[401]*5 then 429"))

    # C05 lockout expires after the configured window (LOCKOUT_SECONDS=3)
    time.sleep(3.3)
    r = _login(http, email_c04, "Passw0rd!")
    ok = r.status == 200 and bool((json_or_none(r) or {}).get("token"))
    out.append(mk("C05", "lockout expires after window: correct login succeeds again", ok, "after_wait=%s" % r.status))

    # C06 token TTL expiry on the short-TTL server (TOKEN_TTL_SECONDS=2)
    try:
        base2 = ctx.start_short_ttl_server()
        http2 = ctx.new_session(base2)
        r = _login(http2, "user00010@example.test", "Passw0rd!")
        tok = (json_or_none(r) or {}).get("token")
        r_ok = http2.get("/api/me", token=tok)
        time.sleep(2.5)
        r_exp = http2.get("/api/me", token=tok)
        ok = r.status == 200 and bool(tok) and r_ok.status == 200 and r_exp.status == 401
        out.append(mk("C06", "bearer token expires after TTL (2s server): valid then 401", ok,
                      "login=%s before=%s after_ttl=%s" % (r.status, r_ok.status, r_exp.status)))
    except Exception as e:
        out.append(mk("C06", "bearer token expires after TTL (2s server): valid then 401", False, repr(e)))

    # C07 logout revokes the token
    r = _login(http, "user00011@example.test", "Passw0rd!")
    tok = (json_or_none(r) or {}).get("token")
    rl = http.post("/api/auth/logout", token=tok, json_body={})
    r_after = http.get("/api/me", token=tok)
    ok = r.status == 200 and rl.status == 200 and r_after.status == 401
    out.append(mk("C07", "logout revokes the bearer token", ok, "login=%s logout=%s after=%s" % (r.status, rl.status, r_after.status)))

    # C08 a new login rotates (revokes) previous tokens
    r1 = _login(http, "user00012@example.test", "Passw0rd!")
    t1 = (json_or_none(r1) or {}).get("token")
    r2 = _login(http, "user00012@example.test", "Passw0rd!")
    t2 = (json_or_none(r2) or {}).get("token")
    g1 = http.get("/api/me", token=t1)
    g2 = http.get("/api/me", token=t2)
    ok = t1 and t2 and t1 != t2 and g1.status == 401 and g2.status == 200
    out.append(mk("C08", "login rotation: old token 401, new token 200", ok, "old=%s new=%s" % (g1.status, g2.status)))

    # C09 tokens are stored as one-way 64-hex digests, never plaintext
    try:
        r = _login(http, "user00013@example.test", "Passw0rd!")
        tok = (json_or_none(r) or {}).get("token")
        member_id = ctx.scalar("SELECT id FROM accounts_member WHERE email = %s", ["user00013@example.test"])
        rows = ctx.query("SELECT token, revoked_at FROM accounts_authtoken WHERE member_id = %s ORDER BY id DESC", [member_id])
        raw_hits = ctx.scalar("SELECT count(*) FROM accounts_authtoken WHERE token = %s", [tok]) if tok else -1
        active = [row[0] for row in rows if row[1] is None]
        ok = (r.status == 200 and bool(tok) and raw_hits == 0 and len(active) == 1 and bool(HEX64.match(str(active[0]))) and active[0] != tok)
        out.append(mk("C09", "stored token is a 64-hex digest; raw token appears in no row", ok,
                      "login=%s rows=%s active=%s raw_hits=%s stored_prefix=%s" % (r.status, len(rows), len(active), raw_hits, str(active[0])[:12] if active else None)))
    except Exception as e:
        out.append(mk("C09", "stored token is a 64-hex digest; raw token appears in no row", False, "sql error: " + repr(e)[:150]))

    # C10 change-password API: wrong old rejected; correct old rotates password & revokes tokens
    email_c10 = "c10_{}@example.test".format(ctx.state.get("rand", "v5"))
    http.post("/api/auth/register", json_body={"email": email_c10, "password": "C10#Passw0rd!", "full_name": "C10"})
    r = _login(http, email_c10, "C10#Passw0rd!")
    t1 = (json_or_none(r) or {}).get("token")
    r_bad = http.post("/api/me/password", token=t1, json_body={"old_password": "WrongOld#1", "new_password": "C10#NewPassw0rd"})
    r_ok = http.post("/api/me/password", token=t1, json_body={"old_password": "C10#Passw0rd!", "new_password": "C10#NewPassw0rd"})
    g_old = http.get("/api/me", token=t1)
    l_old = _login(http, email_c10, "C10#Passw0rd!")
    l_new = _login(http, email_c10, "C10#NewPassw0rd")
    ok = r_bad.status in (400, 403) and r_ok.status == 200 and g_old.status == 401 and l_old.status == 401 and l_new.status == 200
    out.append(mk("C10", "change-password API: wrong old 400/403, ok 200, old token & old password revoked", ok,
                  "bad_old=%s ok=%s old_token=%s old_pw_login=%s new_pw_login=%s" % (r_bad.status, r_ok.status, g_old.status, l_old.status, l_new.status)))
    return out
