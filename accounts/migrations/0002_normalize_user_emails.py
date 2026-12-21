"""Prepare existing accounts for email sign-in.

Lower-cases and trims every email, then stops with a clear message if two
accounts share an email (case-insensitively) or one has no email, because the
next migration adds a unique, required email constraint.
"""

from collections import defaultdict

from django.db import migrations


def normalize_emails(apps, schema_editor):
    User = apps.get_model("accounts", "User")

    by_email = defaultdict(list)
    missing = []
    for user in User.objects.all().only("id", "username", "email"):
        email = (user.email or "").strip().lower()
        if not email:
            missing.append(user.username)
        else:
            by_email[email].append(user.username)
        if email != user.email:
            User.objects.filter(pk=user.pk).update(email=email)

    problems = []
    if missing:
        problems.append("Accounts with no email: " + ", ".join(missing))
    for email, usernames in by_email.items():
        if len(usernames) > 1:
            problems.append(f"Accounts sharing the email {email}: " + ", ".join(usernames))

    if problems:
        raise RuntimeError(
            "Cannot switch to email sign-in until every account has its own email.\n  "
            + "\n  ".join(problems)
            + "\nGive each of these accounts a unique email (e.g. in /admin/), then run migrate again."
        )


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(normalize_emails, migrations.RunPython.noop),
    ]
