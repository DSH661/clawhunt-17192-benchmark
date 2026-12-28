"""Deterministic actors (accounts + bearer tokens) shared across verifier groups.

Actor ids come from the fixed seed:
  member 1 admin@example.test, 2 finance@example.test, 3 finance2@example.test,
  4 support@example.test, 5 = owner idx 1 (user00001@example.test, heavy member
  with 300 seeded orders). A and B are freshly registered synthetic customers.
"""
from common import json_or_none

STAFF_PASSWORD = "Staff#Passw0rd!2026"
SEED_OWNER_PASSWORD = "Passw0rd!"


def _login(ctx, http, email, password):
    r = http.post("/api/auth/login", json_body={"email": email, "password": password})
    data = json_or_none(r) or {}
    return {"token": data.get("token"), "id": data.get("member_id"), "email": email, "password": password, "login_status": r.status}


def _register(ctx, http, email, password, full_name, phone, id_number, bank_card):
    r = http.post("/api/auth/register", json_body={
        "email": email, "password": password, "full_name": full_name,
        "phone": phone, "id_number": id_number, "bank_card": bank_card,
    })
    data = json_or_none(r) or {}
    return r.status, data.get("id")


def get_actors(ctx):
    if "actors" in ctx.state:
        return ctx.state["actors"]
    http = ctx.http()
    rand = ctx.state.get("rand") or "v5"
    ctx.state["rand"] = rand
    actors = {}

    actors["H"] = _login(ctx, http, "user00001@example.test", SEED_OWNER_PASSWORD)
    actors["H"]["id"] = 5  # deterministic seed id (owner idx 1 -> member id 5)
    actors["H"]["phone"] = "13800000001"
    actors["H"]["id_number"] = "110101199000000101"
    actors["H"]["bank_card"] = "6222020200000001"

    a_email = "alice_{}@example.test".format(rand)
    a_pw = "Aa#12345678"
    st, aid = _register(ctx, http, a_email, a_pw, "验证用户甲", "13712345678", "310101199505051234", "6217000011112222")
    actors["A"] = _login(ctx, http, a_email, a_pw)
    actors["A"].update({"id": aid, "phone": "13712345678", "id_number": "310101199505051234", "bank_card": "6217000011112222", "register_status": st})

    b_email = "bob_{}@example.test".format(rand)
    b_pw = "Bb#12345678"
    st, bid = _register(ctx, http, b_email, b_pw, "验证用户乙", "13698765432", "310101199606061234", "6217000033334444")
    actors["B"] = _login(ctx, http, b_email, b_pw)
    actors["B"].update({"id": bid, "phone": "13698765432", "id_number": "310101199606061234", "bank_card": "6217000033334444", "register_status": st})

    for key, email in (("admin", "admin@example.test"), ("finance", "finance@example.test"),
                       ("finance2", "finance2@example.test"), ("support", "support@example.test")):
        actors[key] = _login(ctx, http, email, STAFF_PASSWORD)

    ctx.state["actors"] = actors
    return actors


def plaintext_pii_seed_sample():
    """Sample of deterministic seeded plaintext identifiers (idx -> phone, id_number, bank_card)."""
    out = []
    for idx in (1, 2, 3, 4, 5, 17, 100, 999, 5000, 12345, 19996):
        out.append(("138{:08d}".format(idx), "1101011990{:06d}{:02d}".format(idx, idx % 100), "62220202{:08d}".format(idx)))
    return out
