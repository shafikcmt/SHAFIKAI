"""Give the Free plan a small starting voice allowance; the owner changes it in the admin."""

from django.db import migrations


def seed(apps, schema_editor):
    Plan = apps.get_model("usage", "Plan")
    Plan.objects.filter(code="free", monthly_voice_minutes=0).update(monthly_voice_minutes=30)


class Migration(migrations.Migration):
    dependencies = [
        ("voice", "0001_initial"),
        ("usage", "0007_mail_ai_defaults"),
    ]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
