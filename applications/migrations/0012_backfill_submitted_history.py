"""Record the original submission of existing applications in the status history.

Only the submission date is known for older applications; later status changes
were not tracked before this release, so no dates are invented for them.
"""

from django.db import migrations


def backfill(apps, schema_editor):
    Application = apps.get_model("applications", "Application")
    StatusChange = apps.get_model("applications", "StatusChange")
    for application in Application.objects.all().only("id", "applied_at", "applicant__user_id").select_related("applicant"):
        if StatusChange.objects.filter(application_id=application.id).exists():
            continue
        change = StatusChange.objects.create(
            application_id=application.id, from_status="", to_status="submitted",
            changed_by_id=application.applicant.user_id,
        )
        # auto_now_add set "now"; use the real submission time instead.
        StatusChange.objects.filter(pk=change.pk).update(changed_at=application.applied_at)


class Migration(migrations.Migration):

    dependencies = [
        ("applications", "0011_status_history_and_notes"),
    ]

    operations = [
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
