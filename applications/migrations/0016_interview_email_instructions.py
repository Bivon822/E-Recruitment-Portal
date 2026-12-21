"""Upgrade the interview invitation email to the new wording.

Adds the interview length and puts the instructions under a
"What you need to know:" heading. Only updates the template if HR hasn't
edited it, so customised wording is never overwritten.
"""

from django.db import migrations

OLD_BODY = """Dear {applicant_name},

We are pleased to invite you to an interview for the position of {job_title}.

Date: {interview_date}
Time: {interview_time}
Format: {interview_mode}
Where: {interview_location}

{interview_notes}

A calendar invitation is attached. Please let us know if you are unable to attend.

Kind regards,
The Recruitment Team
{organisation}"""


def upgrade(apps, schema_editor):
    from applications.email_defaults import DEFAULTS

    EmailTemplate = apps.get_model("applications", "EmailTemplate")
    template = EmailTemplate.objects.filter(key="interview_invitation").first()
    if template and template.body.replace("\r\n", "\n").strip() == OLD_BODY.strip():
        template.body = DEFAULTS["interview_invitation"][1]
        template.save(update_fields=["body"])


class Migration(migrations.Migration):

    dependencies = [
        ("applications", "0015_notification_link"),
    ]

    operations = [
        migrations.RunPython(upgrade, migrations.RunPython.noop),
    ]
