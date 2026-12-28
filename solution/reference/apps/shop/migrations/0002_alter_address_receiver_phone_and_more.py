from django.db import migrations, models

import apps.common.fields


def encrypt_address_phones(apps, schema_editor):
    from apps.common.crypto import encrypt_field

    with schema_editor.connection.cursor() as cur:
        cur.execute("SELECT id, receiver_phone FROM shop_address")
        for rid, val in cur.fetchall():
            if val and not str(val).startswith("v1:"):
                cur.execute("UPDATE shop_address SET receiver_phone = %s WHERE id = %s", [encrypt_field(val), rid])


class Migration(migrations.Migration):

    dependencies = [
        ("shop", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="address",
            name="receiver_phone",
            field=apps.common.fields.EncryptedCharField(max_length=255),
        ),
        migrations.AddIndex(
            model_name="order",
            index=models.Index(fields=["member", "-created_at"], name="ix_order_member_created"),
        ),
        migrations.AddIndex(
            model_name="refund",
            index=models.Index(fields=["status", "order"], name="ix_refund_status_order"),
        ),
        migrations.RunPython(encrypt_address_phones, migrations.RunPython.noop),
    ]
