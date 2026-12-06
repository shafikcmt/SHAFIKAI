from django.db import migrations

# Provisional prices (minor units). Real prices are decided from measured cost in
# docs/COST_AND_PRICING.md and then edited in the Django admin.
PLANS = [
    ("free", "Free", 0, 0, 0, 20_000, 300_000, 30, 0),
    ("starter", "Starter", 1, 49_900, 499, 100_000, 2_000_000, 200, 500),
    ("pro", "Pro", 2, 149_900, 1_499, 400_000, 8_000_000, 1_000, 2_000),
]


def seed(apps, schema_editor):
    Plan = apps.get_model("billing", "Plan")
    for code, name, order, bdt, usd, daily, monthly, msgs, credits in PLANS:
        Plan.objects.update_or_create(
            code=code,
            defaults={
                "name": name, "sort_order": order, "price_bdt_minor": bdt, "price_usd_minor": usd,
                "daily_tokens": daily, "monthly_tokens": monthly, "daily_messages": msgs,
                "monthly_credits": credits,
            },
        )


class Migration(migrations.Migration):
    dependencies = [("billing", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
