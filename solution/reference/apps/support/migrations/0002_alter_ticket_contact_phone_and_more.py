from django.db import migrations, models

import apps.common.fields


def encrypt_ticket_phones(apps, schema_editor):
    from apps.common.crypto import encrypt_field

    with schema_editor.connection.cursor() as cur:
        cur.execute("SELECT id, contact_phone FROM support_ticket")
        for rid, val in cur.fetchall():
            if val and not str(val).startswith("v1:"):
                cur.execute("UPDATE support_ticket SET contact_phone = %s WHERE id = %s", [encrypt_field(val), rid])


class Migration(migrations.Migration):

    dependencies = [
        ("support", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="ticket",
            name="contact_phone",
            field=apps.common.fields.EncryptedCharField(default="", max_length=255),
        ),
        migrations.AddIndex(
            model_name="ticket",
            index=models.Index(fields=["member", "-created_at"], name="ix_ticket_member_created"),
        ),
        migrations.RunPython(encrypt_ticket_phones, migrations.RunPython.noop),
    ]
