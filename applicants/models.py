from django.db import models
from django.conf import settings
from django.core.validators import FileExtensionValidator

from .files import RandomUploadPath, validate_document, validate_image_size

User = settings.AUTH_USER_MODEL


class ApplicantProfile(models.Model):

    GENDER_CHOICES = (
        ('male', 'Male'),
        ('female', 'Female'),
        ('other', 'Other'),
    )

    user = models.OneToOneField(User, on_delete=models.CASCADE)

    id_number = models.CharField(max_length=20, blank=True, null=True)
    date_of_birth = models.DateField(blank=True, null=True)
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, blank=True, null=True)
    county = models.CharField(max_length=100, blank=True, null=True)
    address = models.TextField(blank=True, null=True)

    profile_photo = models.ImageField(
        upload_to=RandomUploadPath('profile_photos'),
        blank=True,
        null=True,
        validators=[
            FileExtensionValidator(['jpg', 'jpeg', 'png']),
            validate_image_size,
        ],
    )

    # CV upload
    cv = models.FileField(upload_to=RandomUploadPath('cv'), blank=True, null=True, validators=[validate_document])

    def __str__(self):
        return self.user.display_name



class Education(models.Model):

    applicant = models.ForeignKey(
        ApplicantProfile,
        on_delete=models.CASCADE,
        related_name='educations'
    )

    institution = models.CharField(max_length=200)
    course = models.CharField(max_length=200)
    qualification = models.CharField(max_length=100)
    start_year = models.IntegerField()
    end_year = models.IntegerField()

    def __str__(self):
        return f"{self.course} - {self.institution}"

class Experience(models.Model):

    applicant = models.ForeignKey(
        ApplicantProfile,
        on_delete=models.CASCADE,
        related_name="experiences"
    )

    company_name = models.CharField(max_length=255)
    job_title = models.CharField(max_length=255)
    responsibilities = models.TextField()
    start_date = models.DateField()
    end_date = models.DateField(
        null=True,
        blank=True
    )
    
    currently_working = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.job_title} at {self.company_name}"


class Certification(models.Model):

    applicant = models.ForeignKey(ApplicantProfile, on_delete=models.CASCADE, related_name='certifications')
    course_name = models.CharField(max_length=200)
    institution = models.CharField(max_length=200)
    year_completed = models.IntegerField()
    certificate_file = models.FileField(
        upload_to=RandomUploadPath('certificates'),
        blank=True,
        null=True,
        validators=[validate_document],
    )

    def __str__(self):
        return self.course_name


class Referee(models.Model):

    applicant = models.ForeignKey(ApplicantProfile, on_delete=models.CASCADE, related_name='referees')
    name = models.CharField(max_length=200)
    organization = models.CharField(max_length=200)
    position = models.CharField(max_length=200)
    email = models.EmailField()
    phone_number = models.CharField(max_length=20)
    relationship = models.CharField(max_length=100)

    def __str__(self):
        return self.name

class Document(models.Model):

    DOCUMENT_TYPES = (
        ("cv", "CV / Resume"),
        ("id", "National ID"),
        ("certificate", "Academic Certificate"),
        ("other", "Other Document"),
    )

    applicant = models.ForeignKey(
        ApplicantProfile,
        on_delete=models.CASCADE,
        related_name="documents"
    )

    document_type = models.CharField(
        max_length=50,
        choices=DOCUMENT_TYPES
    )
    file = models.FileField(upload_to=RandomUploadPath("documents"), validators=[validate_document])
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.document_type} - {self.applicant.user.display_name}"