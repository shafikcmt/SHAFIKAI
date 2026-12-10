"""Mail AI defaults.

The offline mock model never leaves the server, so it may read mail. The Gemini free tier may
use prompts to improve Google's products, so it stays `private_data_ok=False` and mail AI is
refused on it (no silent switch to a paid model). The Free plan gets small starting limits for
summaries and drafts; the owner changes them in the admin.
"""

from django.db import migrations


def seed(apps, schema_editor):
    AIModel = apps.get_model("ai_gateway", "AIModel")
    Plan = apps.get_model("usage", "Plan")
    AIModel.objects.filter(vendor="mock").update(private_data_ok=True)
    Plan.objects.filter(code="free").update(monthly_mail_summaries=30, monthly_ai_drafts=20)


class Migration(migrations.Migration):
    dependencies = [
        ("usage", "0006_plan_monthly_mail_summaries_and_more"),
        ("ai_gateway", "0002_aimodel_private_data_ok"),
    ]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
