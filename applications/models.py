from django.db import models
from applicants.models import ApplicantProfile
from jobs.models import Job
from django.conf import settings

from applicants.files import RandomUploadPath


class Application(models.Model):

    class Status(models.TextChoices):
        SUBMITTED = 'submitted', 'Submitted'
        UNDER_REVIEW = 'under_review', 'Under Review'
        SHORTLISTED = 'shortlisted', 'Shortlisted'
        INTERVIEW = 'interview', 'Interview'
        SELECTED = 'selected', 'Selected'
        REJECTED = 'rejected', 'Rejected'
        WITHDRAWN = 'withdrawn', 'Withdrawn'

    # Statuses where the application is still moving through the process.
    IN_PROGRESS = (Status.SUBMITTED, Status.UNDER_REVIEW, Status.SHORTLISTED, Status.INTERVIEW)
    # The applicant may withdraw until a final decision is made.
    WITHDRAWABLE = IN_PROGRESS

    # Pipeline shown to applicants as a progress tracker.
    PIPELINE = (
        (Status.SUBMITTED, "Submitted", "bi-send"),
        (Status.UNDER_REVIEW, "Under review", "bi-search"),
        (Status.SHORTLISTED, "Shortlisted", "bi-list-check"),
        (Status.INTERVIEW, "Interview", "bi-people"),
        (Status.SELECTED, "Offer", "bi-award"),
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
        choices=Status.choices,
        default=Status.SUBMITTED
    )

    applied_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('applicant', 'job')

    def __str__(self):
        return f"{self.applicant} - {self.job}"

    @property
    def reference(self):
        """Human-friendly application number, e.g. APP-2026-00042."""
        return f"APP-{self.applied_at:%Y}-{self.id:05d}"

    @property
    def is_in_progress(self):
        return self.status in self.IN_PROGRESS

    @property
    def can_withdraw(self):
        return self.status in self.WITHDRAWABLE

    @property
    def is_closed(self):
        return self.status in (self.Status.REJECTED, self.Status.WITHDRAWN)

    @property
    def progress_steps(self):
        """Steps for the applicant's progress tracker.

        Each step is a dict with label, icon and state: "done", "current",
        "upcoming" or "closed". Status history isn't stored, so a rejected or
        withdrawn application shows "Submitted" then the closing step.
        """
        if self.is_closed:
            closing_label = "Not selected" if self.status == self.Status.REJECTED else "Withdrawn"
            return [
                {"label": "Submitted", "icon": "bi-send", "state": "done"},
                {"label": closing_label, "icon": "bi-x-lg", "state": "closed"},
            ]

        order = [value for value, _, _ in self.PIPELINE]
        current = order.index(self.status) if self.status in order else 0
        steps = []
        for index, (value, label, icon) in enumerate(self.PIPELINE):
            if index < current or (index == current and self.status == self.Status.SELECTED):
                state = "done"
            elif index == current:
                state = "current"
            else:
                state = "upcoming"
            steps.append({"label": label, "icon": icon, "state": state})
        return steps
    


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
        return f"{self.application.applicant.user.display_name} - Interview"
    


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

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Notification for {self.user}: {self.message[:40]}"
    
    

class OfferLetter(models.Model):

    class Status(models.TextChoices):
        PENDING = 'Pending', 'Pending'
        ACCEPTED = 'Accepted', 'Accepted'
        DECLINED = 'Declined', 'Declined'

    application = models.OneToOneField(
        Application,
        on_delete=models.CASCADE,
        related_name="offer_letter"
    )

    file = models.FileField(upload_to=RandomUploadPath("offer_letters"))
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)

    issued_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Offer - {self.application.applicant.user.display_name}"

    