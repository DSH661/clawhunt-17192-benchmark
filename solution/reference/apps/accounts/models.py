from django.db import models
from django.utils import timezone

from apps.common.fields import EncryptedCharField


class Member(models.Model):
    """Platform member (customer, support agent, finance clerk or administrator)."""

    ROLE_CHOICES = (
        ("owner", "owner"),
        ("support", "support"),
        ("finance", "finance"),
        ("admin", "admin"),
    )
    email = models.EmailField(max_length=190, unique=True)
    password_hash = models.CharField(max_length=255)
    full_name = models.CharField(max_length=120)
    phone = EncryptedCharField(max_length=255)
    id_number = EncryptedCharField(max_length=255)
    bank_card = EncryptedCharField(max_length=255)
    role = models.CharField(max_length=16, default="owner")
    status = models.CharField(max_length=16, default="active")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "accounts_member"


class AuthToken(models.Model):
    """Bearer token record: only a 64-hex one-way digest is stored, with TTL and revocation."""

    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="tokens", db_column="member_id")
    token = models.CharField(max_length=128, unique=True)
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "accounts_authtoken"
        indexes = [models.Index(fields=["member", "revoked_at"], name="ix_token_member_revoked")]


class LoginAttempt(models.Model):
    """Per (email, IP) failure counter with temporary lockout."""

    email = models.CharField(max_length=190)
    ip = models.CharField(max_length=64)
    failed_count = models.IntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    last_failed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "accounts_loginattempt"
        constraints = [models.UniqueConstraint(fields=["email", "ip"], name="uq_loginattempt_email_ip")]
