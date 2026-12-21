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

    def __str__(self):
        return f"{self.title} ({self.reference_number})"

    @property
    def days_left(self):
        """Days until the application deadline (0 = closes today, negative = closed)."""
        return (self.application_deadline - localdate()).days

    @property
    def is_open(self):
        return self.is_active and self.days_left >= 0

    @property
    def closes_soon(self):
        return self.is_open and self.days_left <= 7