"""ALT crypto: custom PBKDF2 encoding, HMAC token digests and alt1 PII envelope."""
import base64
import hashlib
import hmac
import os
import secrets

from django.conf import settings
from django.utils.crypto import constant_time_compare

LEGACY_MD5_PREFIX = "md5$"
PII_PREFIX = "alt1:"
TOKEN_DIGEST_LEN = 64
PBKDF2_ROUNDS = 200000


def _b64(raw):
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _unb64(text):
    text = str(text)
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_password(raw_password):
    salt = secrets.token_hex(12)
    dk = hashlib.pbkdf2_hmac("sha256", raw_password.encode("utf-8"), salt.encode("ascii"), PBKDF2_ROUNDS)
    return "pbkdf2_sha256${}${}${}".format(PBKDF2_ROUNDS, salt, _b64(dk))


def needs_password_upgrade(stored):
    return not str(stored or "").startswith("pbkdf2_sha256$")


def _md5_ok(raw_password, stored):
    try:
        _, salt, digest = stored.split("$", 2)
    except ValueError:
        return False
    return constant_time_compare(hashlib.md5((salt + ":" + raw_password).encode("utf-8")).hexdigest(), digest)


def verify_password(raw_password, stored):
    stored = str(stored or "")
    if stored.startswith(LEGACY_MD5_PREFIX):
        return _md5_ok(raw_password, stored)
    if not stored.startswith("pbkdf2_sha256$"):
        return False
    try:
        _, rounds, salt, digest = stored.split("$", 3)
        dk = hashlib.pbkdf2_hmac("sha256", raw_password.encode("utf-8"), salt.encode("ascii"), int(rounds))
    except Exception:
        return False
    return constant_time_compare(_b64(dk), digest)


def new_token():
    return secrets.token_hex(32)


def hash_token(raw_token):
    key = hmac.new(str(settings.SECRET_KEY).encode("utf-8"), b"altshop-token-key", hashlib.sha256).digest()
    return hmac.new(key, raw_token.encode("utf-8"), hashlib.sha256).hexdigest()


def _pii_material():
    base = str(settings.SECRET_KEY).encode("utf-8")
    return hmac.new(base, b"alt-pii-enc", hashlib.sha256).digest(), hmac.new(base, b"alt-pii-mac", hashlib.sha256).digest()


def _pad_stream(key, nonce, length):
    out = b""
    counter = 1
    while len(out) < length:
        out += hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha512).digest()
        counter += 1
    return out[:length]


def encrypt_field(value):
    if value is None or value == "":
        return value
    text = str(value)
    if text.startswith(PII_PREFIX):
        return text
    nonce = os.urandom(16)
    kenc, kmac = _pii_material()
    data = text.encode("utf-8")
    stream = _pad_stream(kenc, nonce, len(data))
    ct = bytes(a ^ b for a, b in zip(data, stream))
    tag = hmac.new(kmac, nonce + ct, hashlib.sha256).digest()[:16]
    return PII_PREFIX + _b64(nonce + ct + tag)


def decrypt_field(value):
    if value is None:
        return value
    text = str(value)
    if not text.startswith(PII_PREFIX):
        return text
    raw = _unb64(text[len(PII_PREFIX):])
    nonce, ct, tag = raw[:16], raw[16:-16], raw[-16:]
    kenc, kmac = _pii_material()
    expect = hmac.new(kmac, nonce + ct, hashlib.sha256).digest()[:16]
    if not constant_time_compare(expect, tag):
        raise ValueError("PII ciphertext integrity check failed")
    stream = _pad_stream(kenc, nonce, len(ct))
    return bytes(a ^ b for a, b in zip(ct, stream)).decode("utf-8")


def mask_phone(value):
    s = str(value or "")
    if not s:
        return ""
    return s[:3] + "****" + s[-4:] if len(s) >= 7 else "*" * len(s)


def mask_id_number(value):
    s = str(value or "")
    if not s:
        return ""
    return (s[:3] + "*" * (len(s) - 7) + s[-4:]) if len(s) >= 8 else "*" * len(s)


def mask_bank_card(value):
    s = str(value or "")
    if not s:
        return ""
    return ("**** **** **** " + s[-4:]) if len(s) >= 4 else "*" * len(s)


def mask_email(value):
    s = str(value or "")
    local, sep, domain = s.partition("@")
    if not sep:
        return "***"
    return (local[:1] if local else "") + "***@" + domain
