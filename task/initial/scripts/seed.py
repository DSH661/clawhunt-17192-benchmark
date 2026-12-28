#!/usr/bin/env python
"""Deterministic synthetic seed for SecureShop.

Creates 20,000 members (4 staff roles + 19,996 customers), 19,996 addresses,
200 coupons, 50,000 orders with one item each, 300 refunds, 10,000 tickets,
~13,000 ticket notes, 2,000 attachment metadata rows and one seed auth token
per member. 100% synthetic data (fixed seed 20260101, no real people).

Usage:
    python scripts/seed.py            # truncate + reseed (idempotent)
    python scripts/seed.py --check    # print counts only, do not write
"""
import hashlib
import json
import os
import random
import sys
import time
from datetime import datetime, timedelta, timezone

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "secureshop.settings")

import django  # noqa: E402

django.setup()

from django.db import connection  # noqa: E402

from apps.accounts.models import AuthToken, Member  # noqa: E402
from apps.auditlog.models import AuditLog  # noqa: E402
from apps.shop.models import Address, Coupon, Order, OrderItem, Refund  # noqa: E402
from apps.support.models import Attachment, Ticket, TicketNote  # noqa: E402

SEED = 20260101
BASE_TIME = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
STAFF_PASSWORD = "Staff#Passw0rd!2026"
OWNER_KNOWN_PASSWORD = "Passw0rd!"
STAFF = [
    # (email, role, full_name, phone, id_number, bank_card)
    ("admin@example.test", "admin", "平台管理员", "13900000001", "110101199001010001", "6222020200000001"),
    ("finance@example.test", "finance", "财务甲", "13900000002", "110101199001010002", "6222020200000002"),
    ("finance2@example.test", "finance", "财务乙", "13900000003", "110101199001010003", "6222020200000003"),
    ("support@example.test", "support", "客服甲", "13900000004", "110101199001010004", "6222020200000004"),
]
SUBJECTS = [
    "退款进度咨询", "订单发货时间", "发票开具申请", "优惠券使用问题", "账号登录异常",
    "商品质量问题", "退款进度咨询", "地址修改申请", "支付失败求助", "投诉与建议",
]
CITIES = [("广东省", "深圳市"), ("上海市", "上海市"), ("北京市", "北京市"), ("浙江省", "杭州市"), ("四川省", "成都市")]
NOTE_KINDS = ["咨询", "求助", "投诉", "进度查询"]


def legacy_md5(password: str, salt: str) -> str:
    """Legacy password format used by the seeded accounts: md5$<salt>$<md5(salt:password)>."""
    return "md5${}${}".format(salt, hashlib.md5((salt + ":" + password).encode("utf-8")).hexdigest())


def owner_email(idx: int) -> str:
    return "user{:05d}@example.test".format(idx)


def counts():
    out = {
        "members": Member.objects.count(),
        "addresses": Address.objects.count(),
        "coupons": Coupon.objects.count(),
        "orders": Order.objects.count(),
        "order_items": OrderItem.objects.count(),
        "refunds": Refund.objects.count(),
        "tickets": Ticket.objects.count(),
        "ticket_notes": TicketNote.objects.count(),
        "attachments": Attachment.objects.count(),
        "auth_tokens": AuthToken.objects.count(),
        "audit_logs": AuditLog.objects.count(),
    }
    return out


def reset_sequences():
    tables = connection.introspection.table_names()
    targets = [
        "audit_log", "support_attachment", "support_ticketnote", "support_ticket",
        "shop_refund", "shop_orderitem", "shop_order", "shop_coupon", "shop_address",
        "accounts_authtoken", "accounts_loginattempt", "accounts_member",
    ]
    existing = [t for t in targets if t in tables]
    with connection.cursor() as cur:
        cur.execute("TRUNCATE TABLE " + ", ".join('"' + t + '"' for t in existing) + " RESTART IDENTITY CASCADE")


def seed():
    rng = random.Random(SEED)
    reset_sequences()

    members = []
    # --- staff (ids 1..4) ---
    for i, (email, role, name, phone, id_number, bank) in enumerate(STAFF, start=1):
        members.append(Member(
            email=email, password_hash=legacy_md5(STAFF_PASSWORD, "{:08x}".format(i)),
            full_name=name, phone=phone, id_number=id_number, bank_card=bank, role=role, status="active",
            created_at=BASE_TIME + timedelta(seconds=i),
        ))
    # --- owners (ids 5..20000) ---
    owner_count = 19996
    for idx in range(1, owner_count + 1):
        pw = OWNER_KNOWN_PASSWORD if idx <= 20 else "Passw0rd!{}".format(idx)
        salt = "{:08x}".format(100000 + idx)
        members.append(Member(
            email=owner_email(idx), password_hash=legacy_md5(pw, salt),
            full_name="测试用户{:05d}".format(idx), phone="138{:08d}".format(idx),
            id_number="1101011990{:06d}{:02d}".format(idx, idx % 100), bank_card="62220202{:08d}".format(idx),
            role="owner", status="active", created_at=BASE_TIME + timedelta(seconds=idx * 37),
        ))
    Member.objects.bulk_create(members, batch_size=2000)
    # deterministic primary keys: member id = 4 + idx for owners
    addresses = []
    for idx in range(1, owner_count + 1):
        prov, city = CITIES[idx % len(CITIES)]
        addresses.append(Address(
            member_id=4 + idx, receiver_name="测试用户{:05d}".format(idx), receiver_phone="138{:08d}".format(idx),
            province=prov, city=city, detail="合成路{}号{}室".format(idx, idx % 97 + 1),
            created_at=BASE_TIME + timedelta(seconds=idx * 37 + 60),
        ))
    Address.objects.bulk_create(addresses, batch_size=2000)

    coupons = [
        Coupon(code="WELCOME15", discount_percent=15, min_total_cents=5000, active=True),
        Coupon(code="SAVE10", discount_percent=10, min_total_cents=3000, active=True),
        Coupon(code="VIP20", discount_percent=20, min_total_cents=10000, active=True),
        Coupon(code="OLD5", discount_percent=5, min_total_cents=1000, active=False),
    ]
    for i in range(1, 197):
        coupons.append(Coupon(
            code="CPN{:03d}".format(i), discount_percent=rng.choice([5, 8, 10, 12]),
            min_total_cents=rng.choice([1000, 3000, 5000]), active=True,
        ))
    Coupon.objects.bulk_create(coupons, batch_size=500)

    # --- orders: first 300 belong to the heavy member (owner idx 1 -> member id 5) ---
    order_count = 50000
    orders = []
    items = []
    order_meta = []  # (seq, member_id, total, status, created_at)
    for seq in range(1, order_count + 1):
        if seq <= 300:
            owner_idx = 1
        else:
            owner_idx = 1 + ((seq - 300) % owner_count)
        member_id = 4 + owner_idx
        order_no = "SO2026{:07d}".format(seq)
        r = rng.random()
        if r < 0.66:
            st = "completed"
        elif r < 0.78:
            st = "shipped"
        elif r < 0.86:
            st = "paid"
        elif r < 0.90:
            st = "pending"
        elif r < 0.95:
            st = "cancelled"
        else:
            st = "refunded"
        qty = rng.choice([1, 1, 1, 2, 3])
        unit = rng.randrange(1500, 120000)
        total = qty * unit
        created = BASE_TIME + timedelta(minutes=seq * 7)
        coupon = "WELCOME15" if seq % 20 == 0 else ""
        orders.append(Order(
            id=seq, order_no=order_no, member_id=member_id, address_id=owner_idx,
            status=st, total_cents=total, coupon_code=coupon, note="",
            created_at=created,
        ))
        sku = "SKU-{:04d}".format(seq % 500)
        items.append(OrderItem(
            order_id=seq, sku=sku, title="合成商品{:04d}".format(seq % 500),
            qty=qty, unit_cents=unit, subtotal_cents=total,
        ))
        order_meta.append((seq, member_id, total, st, created))
    Order.objects.bulk_create(orders, batch_size=2000)
    OrderItem.objects.bulk_create(items, batch_size=2000)
    with connection.cursor() as cur:
        cur.execute("SELECT setval(pg_get_serial_sequence('shop_order','id'), %s, true)", [order_count])
        cur.execute("SELECT setval(pg_get_serial_sequence('shop_orderitem','id'), %s, true)", [order_count])

    # --- refunds: 300 deterministic rows on non-cancelled orders ---
    refunds = []
    for i in range(1, 301):
        seq = (i * 173) % order_count + 1
        _, member_id, total, st, created = order_meta[seq - 1]
        if st in ("cancelled",):
            seq = (seq % order_count) + 1
            _, member_id, total, st, created = order_meta[seq - 1]
        amount = total if i % 3 else max(1, total // 2)
        if i % 10 < 5:
            rst, decided_by, decided_at = "paid", 2, created + timedelta(days=2)
        elif i % 10 < 8:
            rst, decided_by, decided_at = "approved", 2, created + timedelta(days=1)
        else:
            rst, decided_by, decided_at = "pending", None, None
        refunds.append(Refund(
            order_id=seq, requested_by_id=member_id, amount_cents=amount,
            reason="合成退款原因{}".format(i % 7), status=rst, decided_by_id=decided_by, decided_at=decided_at,
            created_at=created + timedelta(hours=5),
        ))
    Refund.objects.bulk_create(refunds, batch_size=500)

    # --- tickets / notes / attachment metadata ---
    ticket_count = 10000
    tickets = []
    notes = []
    for seq in range(1, ticket_count + 1):
        owner_idx = 1 + ((seq - 1) % owner_count)
        member_id = 4 + owner_idx
        subject = SUBJECTS[seq % len(SUBJECTS)]
        created = BASE_TIME + timedelta(minutes=seq * 11)
        tickets.append(Ticket(
            id=seq, member_id=member_id, subject=subject, category=["general", "refund", "delivery", "invoice"][seq % 4],
            status=["open", "pending", "closed"][seq % 3], contact_phone="138{:08d}".format(owner_idx), created_at=created,
        ))
        body0 = "工单#{} 客户描述：{}（合成内容）".format(seq, NOTE_KINDS[rng.randrange(len(NOTE_KINDS))])
        notes.append(TicketNote(ticket_id=seq, author_id=member_id, body=body0, is_internal=False, created_at=created))
        if seq % 3 == 0:
            notes.append(TicketNote(
                ticket_id=seq, author_id=4, body="客服回复：已受理工单#{}".format(seq),
                is_internal=(seq % 6 == 0), created_at=created + timedelta(minutes=20),
            ))
    Ticket.objects.bulk_create(tickets, batch_size=2000)
    TicketNote.objects.bulk_create(notes, batch_size=2000)
    with connection.cursor() as cur:
        cur.execute("SELECT setval(pg_get_serial_sequence('support_ticket','id'), %s, true)", [ticket_count])
        cur.execute("SELECT setval(pg_get_serial_sequence('support_ticketnote','id'), %s, true)", [len(notes)])

    attachments = []
    for i in range(1, 2001):
        tseq = (i * 5) % ticket_count + 1
        t = tickets[tseq - 1]
        attachments.append(Attachment(
            ticket_id=tseq, uploader_id=t.member_id, original_name="evidence-{:04d}.txt".format(i),
            stored_name="seed-{:04d}.txt".format(i), content_type="text/plain", size_bytes=128 + i,
            created_at=t.created_at + timedelta(minutes=5),
        ))
    Attachment.objects.bulk_create(attachments, batch_size=1000)

    # --- auth tokens: one deterministic seed token per member ---
    tokens = []
    for mid in range(1, 20001):
        raw = "seed" + hashlib.md5("seed-token-{}".format(mid).encode()).hexdigest()
        tokens.append(AuthToken(member_id=mid, token=raw, created_at=BASE_TIME + timedelta(seconds=mid * 13)))
    AuthToken.objects.bulk_create(tokens, batch_size=2000)

    return counts()


def main():
    if "--check" in sys.argv:
        print(json.dumps(counts(), ensure_ascii=False, sort_keys=True))
        return
    t0 = time.time()
    out = seed()
    out["seed"] = SEED
    out["elapsed_seconds"] = round(time.time() - t0, 3)
    print(json.dumps(out, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
