"""Add a free-tier live model and make it the Free plan's default.

Gemini's free tier needs only GEMINI_API_KEY (no card). It runs only when
AI_ALLOW_LIVE_CALLS=true; until then the app keeps using the offline mock model. The model name
is editable in the admin if Google renames it. Prices are 0 because the free tier is used.
"""

from django.db import migrations


def seed(apps, schema_editor):
    AIModel = apps.get_model("ai_gateway", "AIModel")
    Plan = apps.get_model("usage", "Plan")
    model, _ = AIModel.objects.get_or_create(
        key="gemini-flash-free",
        defaults={
            "display_name": "Gemini Flash (free tier)",
            "vendor": "gemini",
            "provider_model": "gemini/gemini-flash-latest",
            "input_price_micros_per_mtok": 0,
            "output_price_micros_per_mtok": 0,
            "max_output_tokens": 1024,
            "allow_platform_key": True,
        },
    )
    Plan.objects.filter(code="free").update(default_model=model)


def unseed(apps, schema_editor):
    AIModel = apps.get_model("ai_gateway", "AIModel")
    Plan = apps.get_model("usage", "Plan")
    mock = AIModel.objects.filter(key="mock-small").first()
    Plan.objects.filter(code="free").update(default_model=mock)
    AIModel.objects.filter(key="gemini-flash-free").delete()


class Migration(migrations.Migration):
    dependencies = [("usage", "0002_seed_mock_model_and_free_plan")]

    operations = [migrations.RunPython(seed, unseed)]
