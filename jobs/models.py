from django.conf import settings
from django.db import models
from django.utils.timezone import localdate
from departments.models import Department


class Job(models.Model):

    EMPLOYMENT_TYPES = (
        ('full_time', 'Full Time'),
        ('part_time', 'Part Time'),
        ('contract', 'Contract'),
        ('internship', 'Internship'),
    )

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING = "pending", "Pending approval"
        PUBLISHED = "published", "Published"

    reference_number = models.CharField(max_length=50, unique=True)

    title = models.CharField(max_length=200)

    department = models.ForeignKey(
        Department,
        on_delete=models.CASCADE,
        related_name='jobs'
    )

    category = models.CharField(max_length=100, blank=True, null=True)

    location = models.CharField(max_length=100)

    employment_type = models.CharField(
        max_length=50,
        choices=EMPLOYMENT_TYPES,
        blank=True,
        null=True
    )

    vacancies = models.PositiveIntegerField()

    description = models.TextField()

    responsibilities = models.TextField(blank=True, null=True)

    requirements = models.TextField(blank=True, null=True)

    salary_range = models.CharField(max_length=50, blank=True, null=True)

    application_deadline = models.DateField()

    posted_at = models.DateTimeField(auto_now_add=True)

    posted_by = models.CharField(max_length=200, blank=True, null=True)

    is_active = models.BooleanField(default=True)

    # Approval workflow: HR officers submit, administrators publish.
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PUBLISHED)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_comment = models.TextField(blank=True)

    def __str__(self):
        return f"{self.title} ({self.reference_number})"

    @property
    def days_left(self):
        """Days until the application deadline (0 = closes today, negative = closed)."""
        return (self.application_deadline - localdate()).days

    @property
    def is_published(self):
        return self.status == self.Status.PUBLISHED

    @property
    def is_open(self):
        return self.is_published and self.is_active and self.days_left >= 0

    @property
    def closes_soon(self):
        return self.is_open and self.days_left <= 7