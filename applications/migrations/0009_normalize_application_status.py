"""Convert legacy application statuses to the lowercase values in Application.Status.

Older rows used 'Pending' / 'Reviewed' / capitalised names, which no template,
filter or email check recognised.
"""

from django.db import migrations

LEGACY_TO_NEW = {
    "Pending": "submitted",
    "pending": "submitted",
    "Submitted": "submitted",
    "Reviewed": "under_review",
    "reviewed": "under_review",
    "Under Review": "under_review",
    "Shortlisted": "shortlisted",
    "Interview": "interview",
    "Selected": "selected",
    "Rejected": "rejected",
}


def forwards(apps, schema_editor):
    Application = apps.get_model("applications", "Application")
    for old, new in LEGACY_TO_NEW.items():
        Application.objects.filter(status=old).update(status=new)


class Migration(migrations.Migration):

    dependencies = [
        ("applications", "0008_status_choices"),
    ]

    operations = [
        # Reverse is a no-op: the new values are valid either way.
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
