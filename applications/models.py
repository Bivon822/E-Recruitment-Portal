from django.core.validators import MaxValueValidator, MinValueValidator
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

    class Source(models.TextChoices):
        CAREERS_SITE = "careers_site", "Careers website"
        LINKEDIN = "linkedin", "LinkedIn"
        SOCIAL_MEDIA = "social_media", "Other social media"
        REFERRAL = "referral", "Referral from someone"
        NEWSPAPER = "newspaper", "Newspaper / print"
        JOB_BOARD = "job_board", "Job board"
        OTHER = "other", "Other"

    class RejectionReason(models.TextChoices):
        QUALIFICATIONS = "qualifications", "Did not meet minimum qualifications"
        EXPERIENCE = "experience", "Not enough relevant experience"
        STRONGER = "stronger_candidates", "Other candidates were a stronger fit"
        INTERVIEW = "interview", "Interview performance"
        INCOMPLETE = "incomplete", "Incomplete or late application"
        POSITION = "position_filled", "Position filled / cancelled"
        OTHER = "other", "Other"

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.SUBMITTED
    )

    applied_at = models.DateTimeField(auto_now_add=True)

    source = models.CharField(max_length=30, choices=Source.choices, blank=True)
    # Internal only; never shown to the applicant.
    rejection_reason = models.CharField(max_length=30, choices=RejectionReason.choices, blank=True)

    class Meta:
        unique_together = ('applicant', 'job')

    def __str__(self):
        return f"{self.applicant} - {self.job}"

    def set_status(self, new_status, by=None, note="", rejection_reason=""):
        """Change the status and record it in the history. Returns True if it changed."""
        if new_status == self.status:
            return False
        old_status = self.status
        self.status = new_status
        self.rejection_reason = rejection_reason if new_status == self.Status.REJECTED else ""
        self.save(update_fields=["status", "rejection_reason"])
        StatusChange.objects.create(
            application=self, from_status=old_status, to_status=new_status,
            changed_by=by, note=note,
        )
        return True

    def status_dates(self):
        """{status: datetime it was last entered}, from the history."""
        dates = {}
        for change in self.status_changes.all():  # ordered oldest first
            dates[change.to_status] = change.changed_at
        dates.setdefault(self.Status.SUBMITTED, self.applied_at)
        return dates

    @property
    def feedback_summary(self):
        """Average scores over all interviewer feedback, or None."""
        entries = list(self.feedback.all())
        if not entries:
            return None
        return {
            "count": len(entries),
            "average": round(sum(e.average for e in entries) / len(entries), 1),
            "recommendations": [e.get_recommendation_display() for e in entries],
        }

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
        dates = self.status_dates()

        if self.is_closed:
            closing_label = "Not selected" if self.status == self.Status.REJECTED else "Withdrawn"
            return [
                {"label": "Submitted", "icon": "bi-send", "state": "done",
                 "date": dates.get(self.Status.SUBMITTED)},
                {"label": closing_label, "icon": "bi-x-lg", "state": "closed",
                 "date": dates.get(self.status)},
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
            steps.append({"label": label, "icon": icon, "state": state,
                          "date": dates.get(value) if state != "upcoming" else None})
        return steps
    


class StatusChange(models.Model):
    """Audit trail: every status change, who made it and when."""

    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="status_changes")
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20, choices=Application.Status.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    note = models.CharField(max_length=255, blank=True)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["changed_at", "id"]

    def __str__(self):
        return f"{self.application_id}: {self.from_status or '-'} -> {self.to_status}"

    @property
    def to_label(self):
        return Application.Status(self.to_status).label if self.to_status in Application.Status.values else self.to_status

    @property
    def from_label(self):
        return Application.Status(self.from_status).label if self.from_status in Application.Status.values else ""


class ApplicationNote(models.Model):
    """Internal HR notes on an application. Never shown to applicants."""

    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Note on {self.application_id} by {self.author}"


class Interview(models.Model):

    application = models.OneToOneField(
        "Application",
        on_delete=models.CASCADE,
        related_name="interview"
    )

    class Mode(models.TextChoices):
        IN_PERSON = "in_person", "In person"
        VIDEO = "video", "Video call"
        PHONE = "phone", "Phone call"

    interview_date = models.DateField()
    interview_time = models.TimeField()
    duration_minutes = models.PositiveSmallIntegerField(default=60)
    mode = models.CharField(max_length=20, choices=Mode.choices, default=Mode.IN_PERSON)
    location = models.CharField(max_length=255, blank=True, null=True)
    meeting_link = models.URLField(blank=True)
    notes = models.TextField(blank=True, null=True)
    panel = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name="interview_panels",
        limit_choices_to={"is_staff": True, "is_active": True},
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.application.applicant.user.display_name} - Interview"

    @property
    def starts_at(self):
        import datetime

        from django.utils import timezone
        return timezone.make_aware(datetime.datetime.combine(self.interview_date, self.interview_time))

    @property
    def where(self):
        """Human-friendly location: the room, or the meeting link for calls."""
        if self.mode == self.Mode.VIDEO and self.meeting_link:
            return self.meeting_link
        return self.location or self.get_mode_display()


class InterviewFeedback(models.Model):
    """One interviewer's structured assessment of a candidate."""

    class Recommendation(models.TextChoices):
        STRONG_YES = "strong_yes", "Strong hire"
        YES = "yes", "Hire"
        NO = "no", "No hire"
        STRONG_NO = "strong_no", "Strong no hire"

    SCORE = [MinValueValidator(1), MaxValueValidator(5)]

    application = models.ForeignKey("Application", on_delete=models.CASCADE, related_name="feedback")
    interviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    technical = models.PositiveSmallIntegerField("Technical skills", validators=SCORE)
    communication = models.PositiveSmallIntegerField("Communication", validators=SCORE)
    experience = models.PositiveSmallIntegerField("Relevant experience", validators=SCORE)
    culture = models.PositiveSmallIntegerField("Values & team fit", validators=SCORE)
    recommendation = models.CharField(max_length=20, choices=Recommendation.choices)
    comments = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    CRITERIA = ("technical", "communication", "experience", "culture")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["application", "interviewer"], name="one_feedback_per_interviewer"),
        ]
        ordering = ["-updated_at"]

    @property
    def average(self):
        return round(sum(getattr(self, c) for c in self.CRITERIA) / len(self.CRITERIA), 1)

    @property
    def scores(self):
        return [(self._meta.get_field(c).verbose_name, getattr(self, c)) for c in self.CRITERIA]

    @property
    def is_positive(self):
        return self.recommendation in (self.Recommendation.STRONG_YES, self.Recommendation.YES)


class EmailTemplate(models.Model):
    """HR-editable wording for automatic emails to applicants."""

    class Key(models.TextChoices):
        APPLICATION_RECEIVED = "application_received", "Application received"
        SHORTLISTED = "shortlisted", "Shortlisted"
        REJECTED = "rejected", "Not selected (rejection)"
        INTERVIEW = "interview_invitation", "Interview invitation"
        OFFER = "offer_letter", "Offer letter"

    key = models.CharField(max_length=40, choices=Key.choices, unique=True)
    subject = models.CharField(max_length=200)
    body = models.TextField()
    is_active = models.BooleanField(default=True, help_text="Untick to stop sending this email.")
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")

    class Meta:
        ordering = ["key"]

    def __str__(self):
        return self.get_key_display()
    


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
    # Optional in-site path to open (e.g. a job awaiting approval); used when there's no application.
    link = models.CharField(max_length=300, blank=True)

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

    