from crispy_forms.helper import FormHelper
from crispy_forms.layout import Column, Layout, Row
from django import forms
from .models import Education
from datetime import datetime
from .models import ApplicantProfile
from .models import Experience, Certification
from .models import Document, Referee
from django.contrib.auth import get_user_model
from django.utils import timezone

MIN_APPLICANT_AGE = 18
MAX_APPLICANT_AGE = 100  # catches typos such as 1905 instead of 1995


def age_on(dob, today):
    """Whole years between dob and today."""
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def years_before(today, years):
    """The same calendar day `years` years earlier (29 Feb becomes 28 Feb)."""
    try:
        return today.replace(year=today.year - years)
    except ValueError:
        return today.replace(year=today.year - years, day=28)


class GridFormMixin:
    """Lay fields out side by side.

    ``grid`` is a list of rows; each row is a list of (field name, Bootstrap column
    classes). Fields not listed are appended full width. Render with
    ``{% crispy form %}`` (the helper leaves the <form> tag to the template).
    """

    grid = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        placed = {name for row in self.grid for name, _ in row}
        rows = [
            Row(*[Column(name, css_class=cols) for name, cols in row], css_class="gx-3")
            for row in self.grid
        ]
        rows += [name for name in self.fields if name not in placed]
        self.helper = FormHelper()
        self.helper.form_tag = False
        self.helper.disable_csrf = True
        self.helper.layout = Layout(*rows)


class AccountDetailsForm(forms.ModelForm):
    """Name and phone live on the user account; edited alongside the profile."""

    class Meta:
        model = get_user_model()
        fields = ["first_name", "last_name", "phone_number"]
        labels = {"phone_number": "Phone number"}
        widgets = {
            "first_name": forms.TextInput(attrs={"autocomplete": "given-name"}),
            "last_name": forms.TextInput(attrs={"autocomplete": "family-name"}),
            "phone_number": forms.TextInput(attrs={"autocomplete": "tel", "placeholder": "07XX XXX XXX"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True




class ApplicantProfileForm(forms.ModelForm):

    class Meta:
        model = ApplicantProfile

        fields = [
            "id_number",
            "date_of_birth",
            "gender",
            "county",
            "address",
            "cv"
        ]

        widgets = {

            "date_of_birth": forms.DateInput(attrs={"type": "date"}),

            # Plain file input: the "currently" link of ClearableFileInput would
            # point at /media/, which is no longer served publicly.
            "cv": forms.FileInput(attrs={"accept": ".pdf,.doc,.docx"}),

            "address": forms.Textarea(attrs={
                "rows": 3,
                "placeholder": "e.g. P.O. Box 12345-00100, Nairobi",
            }),
            "id_number": forms.TextInput(attrs={"placeholder": "National ID or passport number"}),
            "county": forms.TextInput(attrs={"placeholder": "e.g. Nairobi"}),
        }
        labels = {
            "id_number": "ID / passport number",
            "cv": "CV / résumé",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Stop the browser's date picker from offering dates that would fail validation.
        today = timezone.localdate()
        self.fields["date_of_birth"].widget.attrs.update({
            "max": years_before(today, MIN_APPLICANT_AGE).isoformat(),
            "min": years_before(today, MAX_APPLICANT_AGE).isoformat(),
        })
        self.fields["date_of_birth"].help_text = f"You must be at least {MIN_APPLICANT_AGE} years old."

    def clean_date_of_birth(self):
        dob = self.cleaned_data.get("date_of_birth")
        if not dob:
            return dob
        today = timezone.localdate()
        if dob > today:
            raise forms.ValidationError("Date of birth cannot be in the future.")
        age = age_on(dob, today)
        if age < MIN_APPLICANT_AGE:
            raise forms.ValidationError(f"You must be at least {MIN_APPLICANT_AGE} years old to apply.")
        if age > MAX_APPLICANT_AGE:
            raise forms.ValidationError("Please enter a valid date of birth.")
        return dob



class EducationForm(GridFormMixin, forms.ModelForm):

    grid = (
        (("institution", "col-md-7"), ("qualification", "col-md-5")),
        (("course", "col-md-6"), ("start_year", "col-6 col-md-3"), ("end_year", "col-6 col-md-3")),
    )

    class Meta:
        model = Education
        fields = [
            "institution",
            "course",
            "qualification",
            "start_year",
            "end_year"
        ]
        labels = {"course": "Course / field of study"}
        widgets = {
            "institution": forms.TextInput(attrs={"placeholder": "e.g. University of Nairobi"}),
            "course": forms.TextInput(attrs={"placeholder": "e.g. Statistics"}),
            "qualification": forms.TextInput(attrs={
                "placeholder": "e.g. Bachelor's degree", "list": "qualification-options"}),
            "start_year": forms.NumberInput(attrs={"min": 1950, "max": datetime.now().year, "placeholder": "YYYY"}),
            "end_year": forms.NumberInput(attrs={"min": 1950, "max": datetime.now().year + 8, "placeholder": "YYYY"}),
        }


    def clean(self):

        cleaned_data = super().clean()

        start_year = cleaned_data.get("start_year")
        end_year = cleaned_data.get("end_year")

        current_year = datetime.now().year

        if start_year and start_year > current_year:
            raise forms.ValidationError("Start year cannot be in the future.")

        if end_year and end_year > current_year:
            raise forms.ValidationError("End year cannot be in the future.")

        if start_year and end_year and end_year < start_year:
            raise forms.ValidationError("End year cannot be before start year.")

        return cleaned_data
    



class ExperienceForm(GridFormMixin, forms.ModelForm):

    grid = (
        (("company_name", "col-md-6"), ("job_title", "col-md-6")),
        (("start_date", "col-md-6"), ("end_date", "col-md-6")),
    )

    class Meta:
        model = Experience
        fields = [
            "company_name",
            "job_title",
            "start_date",
            "end_date",
            "currently_working",
            "responsibilities",
        ]

        labels = {"currently_working": "I currently work here"}
        widgets = {
            "company_name": forms.TextInput(attrs={"placeholder": "e.g. Acme Ltd"}),
            "job_title": forms.TextInput(attrs={"placeholder": "e.g. Data Analyst"}),
            "responsibilities": forms.Textarea(attrs={
                "rows": 4, "placeholder": "Key responsibilities and achievements, one per line"}),
            "start_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "end_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def clean(self):

        cleaned_data = super().clean()

        start_date = cleaned_data.get("start_date")
        end_date = cleaned_data.get("end_date")
        currently_working = cleaned_data.get("currently_working")

        if not currently_working and not end_date:
            raise forms.ValidationError(
                "Please provide an end date or mark as currently working."
            )

        if start_date and end_date and end_date < start_date:
            raise forms.ValidationError(
                "End date cannot be before start date."
            )

        return cleaned_data
    



class DocumentForm(GridFormMixin, forms.ModelForm):

    grid = (
        (("document_type", "col-md-5"), ("file", "col-md-7")),
    )

    class Meta:
        model = Document
        fields = ["document_type", "file"]
        help_texts = {"file": "PDF, DOC or DOCX, up to 5MB."}
        widgets = {
            "file": forms.FileInput(attrs={"accept": ".pdf,.doc,.docx"}),
        }

    # Size, extension and content checks live on the model field (applicants.files.validate_document).


class RefereeForm(GridFormMixin, forms.ModelForm):

    grid = (
        (("name", "col-md-6"), ("relationship", "col-md-6")),
        (("position", "col-md-6"), ("organization", "col-md-6")),
        (("email", "col-md-6"), ("phone_number", "col-md-6")),
    )
    class Meta:
        model = Referee
        fields = [
            "name",
            "organization",
            "position",
            "email",
            "phone_number",
            "relationship",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Full name"}),
            "organization": forms.TextInput(attrs={"placeholder": "Where they work"}),
            "position": forms.TextInput(attrs={"placeholder": "Their job title"}),
            "email": forms.EmailInput(attrs={"placeholder": "name@example.com"}),
            "phone_number": forms.TextInput(attrs={"placeholder": "07XX XXX XXX"}),
            "relationship": forms.TextInput(attrs={"placeholder": "e.g. Former supervisor"}),
        }

    def clean_email(self):
        email = self.cleaned_data.get("email")
        if not email:
            raise forms.ValidationError("Email is required.")
        return email
    


class CertificationForm(GridFormMixin, forms.ModelForm):

    grid = (
        (("course_name", "col-md-8"), ("year_completed", "col-md-4")),
        (("institution", "col-md-6"), ("certificate_file", "col-md-6")),
    )
    class Meta:
        model = Certification
        fields = [
            "course_name",
            "institution",
            "year_completed",
            "certificate_file",
        ]
        labels = {"certificate_file": "Certificate (optional)"}
        help_texts = {"certificate_file": "PDF, DOC or DOCX, up to 5MB."}
        widgets = {
            "course_name": forms.TextInput(attrs={"placeholder": "e.g. Project Management Professional"}),
            "institution": forms.TextInput(attrs={"placeholder": "Issuing body"}),
            "year_completed": forms.NumberInput(attrs={"min": 1950, "max": datetime.now().year, "placeholder": "YYYY"}),
            "certificate_file": forms.FileInput(attrs={"accept": ".pdf,.doc,.docx"}),
        }

    def clean_year_completed(self):
        year = self.cleaned_data.get("year_completed")
        if year and not (1950 <= year <= datetime.now().year):
            raise forms.ValidationError("Enter a valid year of completion.")
        return year

    def clean_course_name(self):
        name = self.cleaned_data.get("course_name")
        if not name:
            raise forms.ValidationError("Course name is required.")
        return name