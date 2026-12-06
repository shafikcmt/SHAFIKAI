from django.db import migrations, models

# Provisional limits (docs/COST_AND_PRICING.md): editable in the admin.
LIMITS = {"free": 1, "starter": 2, "pro": 5}


def seed(apps, schema_editor):
    Plan = apps.get_model("billing", "Plan")
    for code, n in LIMITS.items():
        Plan.objects.filter(code=code).update(device_limit=n)


class Migration(migrations.Migration):
    dependencies = [("billing", "0004_seed_voice_minutes")]
    operations = [
        migrations.AddField(
            model_name="plan",
            name="device_limit",
            field=models.PositiveSmallIntegerField(default=1),
        ),
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
