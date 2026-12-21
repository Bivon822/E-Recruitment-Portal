from django.db import migrations

from applications.email_defaults import DEFAULTS


def seed(apps, schema_editor):
    EmailTemplate = apps.get_model("applications", "EmailTemplate")
    for key, (subject, body) in DEFAULTS.items():
        EmailTemplate.objects.get_or_create(key=key, defaults={"subject": subject, "body": body})


class Migration(migrations.Migration):

    dependencies = [
        ("applications", "0013_panels_feedback_templates"),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
