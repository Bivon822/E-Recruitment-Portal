import re

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower


class User(AbstractUser):
    """Users sign in with their email address (see accounts.backends.EmailBackend).

    ``username`` is still stored (Django and the admin need it) but is generated
    from the email at registration, so people never have to choose one.
    """

    ROLE_CHOICES = (
        ('applicant', 'Applicant'),
        ('hr', 'HR Officer'),
        ('interviewer', 'Interviewer'),
        ('admin', 'Admin'),
    )

    email = models.EmailField("email address")
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    # HR officers can be limited to some departments; empty = all departments.
    departments = models.ManyToManyField(
        "departments.Department", blank=True, related_name="hr_staff",
        help_text="Limit this HR officer to these departments. Leave empty for all departments.",
    )
    phone_number = models.CharField(max_length=15, blank=True, null=True)

    REQUIRED_FIELDS = ["email"]

    class Meta(AbstractUser.Meta):
        constraints = [
            # One account per email address, regardless of letter case.
            models.UniqueConstraint(Lower("email"), name="accounts_user_email_ci_unique"),
        ]

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    @property
    def display_name(self):
        return self.get_full_name() or self.email or self.username

    @property
    def is_interviewer(self):
        """Staff who only take part in interviews (no access to jobs or the pipeline)."""
        return self.is_staff and not self.is_superuser and self.role == "interviewer"

    @property
    def is_hr_manager(self):
        """Staff who manage jobs and applicants (HR officers and administrators)."""
        return self.is_active and self.is_staff and not self.is_interviewer

    @property
    def staff_role_label(self):
        if self.is_superuser:
            return "Administrator"
        if self.is_interviewer:
            return "Interviewer"
        return "HR officer"

    @property
    def short_name(self):
        return self.first_name or (self.email.split("@")[0] if self.email else self.username)

    def __str__(self):
        return self.display_name

    @classmethod
    def username_from_email(cls, email):
        """Build a unique, valid username from an email address."""
        base = re.sub(r"[^\w.@+-]", "_", email.strip().lower())[:150] or "user"
        candidate, n = base, 1
        while cls._default_manager.filter(username__iexact=candidate).exists():
            suffix = f"-{n}"
            candidate = base[: 150 - len(suffix)] + suffix
            n += 1
        return candidate
