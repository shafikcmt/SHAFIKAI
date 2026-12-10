from django.db import migrations

TEMPLATES = [
    {
        "name": "Morning check-in",
        "description": "Go through today's reminders and your notes, then give a short plan.",
        "triggers": ["morning check-in", "plan my day"],
        "steps": (
            "1. List the user's upcoming reminders.\n"
            "2. Look for notes about today's work.\n"
            "3. Reply with a short plan for the day: the three most important things first."
        ),
        "allowed_tools": ["list_reminders", "search_notes"],
    },
    {
        "name": "Research and save",
        "description": "Search the web on a topic, summarise it and offer to save a note.",
        "triggers": ["research this", "find out about"],
        "steps": (
            "1. Search the web for the topic the user gives.\n"
            "2. Summarise the findings in 5 short bullet points with the sources.\n"
            "3. Offer to save the summary as a note (the user approves it)."
        ),
        "allowed_tools": ["web_search", "save_note"],
    },
    {
        "name": "Answer from my documents",
        "description": "Answer a question only from the documents you uploaded.",
        "triggers": ["check my documents", "from my files"],
        "steps": (
            "1. Search the uploaded documents for the question.\n"
            "2. Answer only from what you found and name the document.\n"
            "3. If nothing was found, say so instead of guessing."
        ),
        "allowed_tools": ["search_knowledge"],
    },
]


def seed(apps, schema_editor):
    SkillTemplate = apps.get_model("skills", "SkillTemplate")
    for t in TEMPLATES:
        SkillTemplate.objects.get_or_create(name=t["name"], defaults={**t, "published": True})


def unseed(apps, schema_editor):
    SkillTemplate = apps.get_model("skills", "SkillTemplate")
    SkillTemplate.objects.filter(name__in=[t["name"] for t in TEMPLATES]).delete()


class Migration(migrations.Migration):
    dependencies = [("skills", "0001_initial")]

    operations = [migrations.RunPython(seed, unseed)]
