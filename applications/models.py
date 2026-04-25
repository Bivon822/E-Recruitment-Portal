from django.db import models
from applicants.models import ApplicantProfile
from jobs.models import Job
from django.conf import settings


class Application(models.Model):

    STATUS_CHOICES = (
        ('Pending', 'Pending'),
        ('Reviewed', 'Reviewed'),
        ('Shortlisted', 'Shortlisted'),
        ('Rejected', 'Rejected'),
    )

    applicant = models.ForeignKey(
        ApplicantProfile,
        on_delete=models.CASCADE
    )

    job = models.ForeignKey(
        Job,
        on_delete=models.CASCADE
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='Pending'
    )

    applied_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('applicant', 'job')

    def __str__(self):
        return f"{self.applicant} - {self.job}"
    


class Interview(models.Model):

    application = models.OneToOneField(
        "Application",
        on_delete=models.CASCADE,
        related_name="interview"
    )

    interview_date = models.DateField()
    interview_time = models.TimeField()
    location = models.CharField(max_length=255, blank=True, null=True)
    notes = models.TextField(blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.application.applicant.user.username} - Interview"
    


class Notification(models.Model):

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    message = models.TextField()
    application = models.ForeignKey(
        "Application",
        on_delete=models.CASCADE,
        null=True,
        blank=True
    )

    is_read = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    
    

class OfferLetter(models.Model):

    STATUS_CHOICES = (
        ('Pending', 'Pending'),
        ('Accepted', 'Accepted'),
        ('Declined', 'Declined'),
    )

    application = models.OneToOneField(
        Application,
        on_delete=models.CASCADE,
        related_name="offer_letter"
    )

    file = models.FileField(upload_to="offer_letters/")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Pending')

    issued_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Offer - {self.application.applicant.user.username}"

    