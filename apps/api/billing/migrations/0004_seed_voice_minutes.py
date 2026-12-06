from django.db import migrations

# Provisional limits; see docs/COST_AND_PRICING.md. Editable in the Django admin.
MINUTES = {"free": 5, "starter": 60, "pro": 300}


def seed(apps, schema_editor):
    Plan = apps.get_model("billing", "Plan")
    for code, minutes in MINUTES.items():
        Plan.objects.filter(code=code).update(voice_minutes_monthly=minutes)


class Migration(migrations.Migration):
    dependencies = [("billing", "0003_plan_voice_minutes_monthly")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
