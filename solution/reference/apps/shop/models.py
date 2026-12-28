from django.db import models
from django.utils import timezone

from apps.common.fields import EncryptedCharField


class Address(models.Model):
    member = models.ForeignKey("accounts.Member", on_delete=models.CASCADE, related_name="addresses", db_column="member_id")
    receiver_name = models.CharField(max_length=120)
    receiver_phone = EncryptedCharField(max_length=255)
    province = models.CharField(max_length=64)
    city = models.CharField(max_length=64)
    detail = models.CharField(max_length=255)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "shop_address"


class Coupon(models.Model):
    code = models.CharField(max_length=32, unique=True)
    discount_percent = models.IntegerField(default=0)
    min_total_cents = models.IntegerField(default=0)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "shop_coupon"


class Order(models.Model):
    order_no = models.CharField(max_length=32, unique=True)
    member = models.ForeignKey("accounts.Member", on_delete=models.CASCADE, related_name="orders", db_column="member_id")
    address = models.ForeignKey(Address, on_delete=models.SET_NULL, null=True, blank=True, related_name="orders", db_column="address_id")
    status = models.CharField(max_length=16, default="pending")
    total_cents = models.IntegerField(default=0)
    coupon_code = models.CharField(max_length=32, default="")
    note = models.CharField(max_length=255, default="")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "shop_order"
        indexes = [models.Index(fields=["member", "-created_at"], name="ix_order_member_created")]


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items", db_column="order_id")
    sku = models.CharField(max_length=32)
    title = models.CharField(max_length=120)
    qty = models.IntegerField(default=1)
    unit_cents = models.IntegerField(default=0)
    subtotal_cents = models.IntegerField(default=0)

    class Meta:
        db_table = "shop_orderitem"


class Refund(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="refunds", db_column="order_id")
    requested_by = models.ForeignKey("accounts.Member", on_delete=models.CASCADE, related_name="requested_refunds", db_column="requested_by_id")
    amount_cents = models.IntegerField(default=0)
    reason = models.CharField(max_length=255, default="")
    status = models.CharField(max_length=16, default="pending")  # pending|approved|paid|rejected
    decided_by = models.ForeignKey(
        "accounts.Member", on_delete=models.SET_NULL, null=True, blank=True, related_name="decided_refunds", db_column="decided_by_id"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "shop_refund"
        indexes = [models.Index(fields=["status", "order"], name="ix_refund_status_order")]
