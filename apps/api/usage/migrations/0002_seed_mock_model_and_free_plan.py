"""Seed the mock model and a default Free plan so a fresh install can chat offline.

Limits are starting values only; the owner changes them in the admin. Real models and paid
plans are added in the admin (models) and in M4 (billing).
"""

from django.db import migrations


def seed(apps, schema_editor):
    AIModel = apps.get_model("ai_gateway", "AIModel")
    Plan = apps.get_model("usage", "Plan")
    mock, _ = AIModel.objects.get_or_create(
        key="mock-small",
        defaults={
            "display_name": "Mock (offline test model)",
            "vendor": "mock",
            "provider_model": "mock-small",
            "input_price_micros_per_mtok": 0,
            "output_price_micros_per_mtok": 0,
            "max_output_tokens": 512,
            "allow_platform_key": True,
        },
    )
    Plan.objects.get_or_create(
        code="free",
        defaults={
            "name": "Free",
            "daily_token_limit": 20_000,
            "monthly_token_limit": 300_000,
            "default_model": mock,
            "is_default": True,
        },
    )


class Migration(migrations.Migration):
    dependencies = [
        ("usage", "0001_initial"),
        ("ai_gateway", "0001_initial"),
    ]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
