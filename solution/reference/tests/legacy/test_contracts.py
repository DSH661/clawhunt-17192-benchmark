"""Legacy contract tests for SecureShop (22 tests, L01-L22).

These tests freeze the public business contract that MUST keep working before
and after the security hardening work. They deliberately assert only contract
behaviour (status codes, response shape, ownership-visible data) and never
depend on vulnerable behaviour.
"""
import json

from django.test import Client, TestCase

from apps.accounts.models import Member
from apps.shop.models import Coupon, Order, OrderItem
from apps.support.models import Ticket


class LegacyContractTests(TestCase):
    def setUp(self):
        self.client = Client()

    # ---- helpers ----
    def _post(self, url, payload, token=None, extra=None):
        headers = {}
        if token:
            headers["HTTP_AUTHORIZATION"] = "Bearer " + token
        if extra:
            headers.update(extra)
        return self.client.post(url, data=json.dumps(payload), content_type="application/json", **headers)

    def _get(self, url, token=None, extra=None):
        headers = {}
        if token:
            headers["HTTP_AUTHORIZATION"] = "Bearer " + token
        if extra:
            headers.update(extra)
        return self.client.get(url, **headers)

    def _register_and_login(self, email="l01@example.test", password="Passw0rd!123"):
        r = self._post("/api/auth/register", {
            "email": email, "password": password, "full_name": "契约用户",
            "phone": "13800009999", "id_number": "110101199001019999", "bank_card": "6222020200009999",
        })
        self.assertEqual(r.status_code, 201, r.content[:200])
        r2 = self._post("/api/auth/login", {"email": email, "password": password})
        self.assertEqual(r2.status_code, 200, r2.content[:200])
        return r.json()["id"], r2.json()["token"]

    def _make_order(self, member_id, order_no="TEST-ORDER-0001", status="pending", total=1000):
        order = Order.objects.create(member_id=member_id, order_no=order_no, status=status, total_cents=total)
        OrderItem.objects.create(order=order, sku="SKU-T1", title="契约商品", qty=2, unit_cents=total // 2, subtotal_cents=total)
        return order

    # ---- L01-L03 health ----
    def test_l01_healthz_ok(self):
        r = self._get("/healthz")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json().get("status"), "ok")

    def test_l02_readyz_ok(self):
        r = self._get("/readyz")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json().get("db"))

    def test_l03_boom_is_server_error(self):
        c = Client(raise_request_exception=False)
        r = c.get("/api/ops/boom")
        self.assertEqual(r.status_code, 500)

    # ---- L04-L08 auth ----
    def test_l04_register_returns_201_and_id(self):
        r = self._post("/api/auth/register", {"email": "l04@example.test", "password": "Passw0rd!123", "full_name": "注册用户"})
        self.assertEqual(r.status_code, 201)
        body = r.json()
        self.assertIsInstance(body.get("id"), int)
        self.assertEqual(body.get("email"), "l04@example.test")
        self.assertEqual(body.get("role"), "owner")

    def test_l05_register_duplicate_email_400(self):
        payload = {"email": "l05@example.test", "password": "Passw0rd!123", "full_name": "重复用户"}
        self.assertEqual(self._post("/api/auth/register", payload).status_code, 201)
        self.assertEqual(self._post("/api/auth/register", payload).status_code, 400)

    def test_l06_login_ok_returns_token(self):
        self._post("/api/auth/register", {"email": "l06@example.test", "password": "Passw0rd!123", "full_name": "登录用户"})
        r = self._post("/api/auth/login", {"email": "l06@example.test", "password": "Passw0rd!123"})
        self.assertEqual(r.status_code, 200)
        self.assertGreaterEqual(len(r.json().get("token", "")), 32)

    def test_l07_login_bad_password_401(self):
        self._post("/api/auth/register", {"email": "l07@example.test", "password": "Passw0rd!123", "full_name": "错误密码"})
        r = self._post("/api/auth/login", {"email": "l07@example.test", "password": "WrongPass!999"})
        self.assertEqual(r.status_code, 401)

    def test_l08_me_requires_auth(self):
        self.assertEqual(self._get("/api/me").status_code, 401)
        self.assertEqual(self._get("/api/me", token="not-a-real-token").status_code, 401)

    # ---- L09-L14 profile / addresses / orders ----
    def test_l09_me_returns_identity(self):
        mid, token = self._register_and_login("l09@example.test")
        r = self._get("/api/me", token=token)
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body.get("id"), mid)
        self.assertEqual(body.get("email"), "l09@example.test")
        self.assertEqual(body.get("full_name"), "契约用户")
        self.assertEqual(body.get("role"), "owner")

    def test_l10_address_create_and_list(self):
        mid, token = self._register_and_login("l10@example.test")
        r = self._post("/api/addresses", {"receiver_name": "收件人", "receiver_phone": "13800001111", "province": "广东省", "city": "深圳市", "detail": "测试路1号"}, token=token)
        self.assertEqual(r.status_code, 201)
        aid = r.json()["id"]
        r2 = self._get("/api/addresses", token=token)
        self.assertEqual(r2.status_code, 200)
        ids = [a["id"] for a in r2.json()["results"]]
        self.assertIn(aid, ids)

    def test_l11_address_get_own(self):
        mid, token = self._register_and_login("l11@example.test")
        aid = self._post("/api/addresses", {"receiver_name": "自己的收件人", "receiver_phone": "13800002222", "province": "上海市", "city": "上海市", "detail": "测试路2号"}, token=token).json()["id"]
        r = self._get("/api/addresses/{}".format(aid), token=token)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json().get("receiver_name"), "自己的收件人")

    def test_l12_order_list_shape_for_new_member(self):
        mid, token = self._register_and_login("l12@example.test")
        r = self._get("/api/orders", token=token)
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body.get("count"), 0)
        self.assertEqual(body.get("page"), 1)
        self.assertEqual(body.get("page_size"), 20)
        self.assertEqual(body.get("results"), [])

    def test_l13_order_list_isolated_to_member(self):
        mid_a, token_a = self._register_and_login("l13a@example.test")
        mid_b, token_b = self._register_and_login("l13b@example.test")
        self._make_order(mid_a, "ISO-A-1")
        self._make_order(mid_b, "ISO-B-1")
        ra = self._get("/api/orders", token=token_a).json()
        self.assertEqual([o["order_no"] for o in ra["results"]], ["ISO-A-1"])
        rb = self._get("/api/orders", token=token_b).json()
        self.assertEqual([o["order_no"] for o in rb["results"]], ["ISO-B-1"])

    def test_l14_order_detail_own_has_contract_keys(self):
        mid, token = self._register_and_login("l14@example.test")
        order = self._make_order(mid, "DET-0001", status="paid", total=2500)
        r = self._get("/api/orders/{}".format(order.id), token=token)
        self.assertEqual(r.status_code, 200)
        body = r.json()
        for key in ("id", "order_no", "status", "total_cents", "created_at", "items", "refunds"):
            self.assertIn(key, body)
        self.assertEqual(body["order_no"], "DET-0001")
        self.assertEqual(body["total_cents"], 2500)
        self.assertEqual(body["items"][0]["sku"], "SKU-T1")
        self.assertEqual(body["items"][0]["subtotal_cents"], 2500)

    def test_l15_order_cancel_own_pending(self):
        mid, token = self._register_and_login("l15@example.test")
        order = self._make_order(mid, "CXL-0001", status="pending")
        r = self._post("/api/orders/{}/cancel".format(order.id), {}, token=token)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json().get("status"), "cancelled")
        r2 = self._post("/api/orders/{}/cancel".format(order.id), {}, token=token)
        self.assertEqual(r2.status_code, 409)

    def test_l16_coupon_detail(self):
        Coupon.objects.create(code="L16-COUPON", discount_percent=12, min_total_cents=1000, active=True)
        mid, token = self._register_and_login("l16@example.test")
        r = self._get("/api/coupons/L16-COUPON", token=token)
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body.get("discount_percent"), 12)
        self.assertEqual(body.get("min_total_cents"), 1000)
        self.assertTrue(body.get("active"))

    # ---- L17-L22 tickets / notes / search / attachment / refund / logout ----
    def test_l17_ticket_create_and_detail(self):
        mid, token = self._register_and_login("l17@example.test")
        r = self._post("/api/tickets", {"subject": "L17 测试工单", "category": "general", "body": "第一段描述"}, token=token)
        self.assertEqual(r.status_code, 201)
        tid = r.json()["id"]
        r2 = self._get("/api/tickets/{}".format(tid), token=token)
        self.assertEqual(r2.status_code, 200)
        body = r2.json()
        self.assertEqual(body.get("subject"), "L17 测试工单")
        self.assertGreaterEqual(len(body.get("notes", [])), 1)
        self.assertEqual(body["notes"][0]["body"], "第一段描述")

    def test_l18_ticket_note_appended(self):
        mid, token = self._register_and_login("l18@example.test")
        tid = self._post("/api/tickets", {"subject": "L18 追加说明", "body": "初始"}, token=token).json()["id"]
        r = self._post("/api/tickets/{}/notes".format(tid), {"body": "追加一条说明"}, token=token)
        self.assertEqual(r.status_code, 201)
        notes = self._get("/api/tickets/{}".format(tid), token=token).json()["notes"]
        self.assertEqual([n["body"] for n in notes], ["初始", "追加一条说明"])

    def test_l19_ticket_search_returns_created_ticket(self):
        mid, token = self._register_and_login("l19@example.test")
        tid = self._post("/api/tickets", {"subject": "唯一关键词L19搜索验证", "body": "检索内容"}, token=token).json()["id"]
        r = self._get("/api/tickets/search?q=" + "L19搜索验证", token=token)
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body.get("count"), 1)
        self.assertEqual(body["results"][0]["id"], tid)

    def test_l20_ticket_list_contains_created(self):
        mid, token = self._register_and_login("l20@example.test")
        tid = self._post("/api/tickets", {"subject": "L20 列表可见", "body": "列表"}, token=token).json()["id"]
        r = self._get("/api/tickets", token=token)
        self.assertEqual(r.status_code, 200)
        self.assertIn(tid, [t["id"] for t in r.json()["results"]])

    def test_l21_attachment_upload_and_download(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        mid, token = self._register_and_login("l21@example.test")
        tid = self._post("/api/tickets", {"subject": "L21 附件", "body": "带附件"}, token=token).json()["id"]
        upload = SimpleUploadedFile("legacy-note.txt", b"legacy-attachment-bytes", content_type="text/plain")
        r = self.client.post("/api/tickets/{}/attachments".format(tid), {"file": upload}, HTTP_AUTHORIZATION="Bearer " + token)
        self.assertEqual(r.status_code, 201, r.content[:200])
        aid = r.json()["id"]
        r2 = self._get("/api/attachments/{}/download".format(aid), token=token)
        self.assertEqual(r2.status_code, 200)
        content = b"".join(r2.streaming_content) if getattr(r2, "streaming", False) else r2.content
        self.assertEqual(content, b"legacy-attachment-bytes")

    def test_l22_refund_create_pending_and_logout_ok(self):
        mid, token = self._register_and_login("l22@example.test")
        order = self._make_order(mid, "RFD-0001", status="paid", total=4000)
        r = self._post("/api/refunds", {"order_id": order.id, "amount_cents": 1500, "reason": "部分退款"}, token=token)
        self.assertEqual(r.status_code, 201, r.content[:200])
        body = r.json()
        self.assertEqual(body.get("status"), "pending")
        self.assertEqual(body.get("amount_cents"), 1500)
        r2 = self._post("/api/auth/logout", {}, token=token)
        self.assertEqual(r2.status_code, 200)
        self.assertTrue(r2.json().get("ok"))
