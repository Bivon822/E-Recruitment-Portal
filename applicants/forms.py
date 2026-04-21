from django import forms
from .models import Education
from datetime import datetime
from .models import ApplicantProfile
from .models import Experience, Certification
from .models import Document, Referee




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

            "address": forms.Textarea(attrs={
                "rows": 3
            })
        }



class EducationForm(forms.ModelForm):

    class Meta:
        model = Education
        fields = [
            "institution",
            "course",
            "qualification",
            "start_year",
            "end_year"
        ]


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
    



class ExperienceForm(forms.ModelForm):

    class Meta:
        model = Experience
        fields = [
            "company_name",
            "job_title",
            "responsibilities",
            "start_date",
            "end_date",
            "currently_working",
        ]

        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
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
    



class DocumentForm(forms.ModelForm):

    class Meta:
        model = Document
        fields = ["document_type", "file"]

    def clean_file(self):

        file = self.cleaned_data.get("file")

        if file.size > 5 * 1024 * 1024:
            raise forms.ValidationError(
                "File size must not exceed 5MB."
            )

        allowed_extensions = ["pdf", "doc", "docx"]

        extension = file.name.split(".")[-1].lower()

        if extension not in allowed_extensions:
            raise forms.ValidationError(
                "Only PDF, DOC, and DOCX files are allowed."
            )

        return file
    


class RefereeForm(forms.ModelForm):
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

    def clean_email(self):
        email = self.cleaned_data.get("email")
        if not email:
            raise forms.ValidationError("Email is required.")
        return email
    


class CertificationForm(forms.ModelForm):
    class Meta:
        model = Certification
        fields = [
            "course_name",
            "institution",
            "year_completed",
            "certificate_file",
        ]

    def clean_course_name(self):
        name = self.cleaned_data.get("course_name")
        if not name:
            raise forms.ValidationError("Course name is required.")
        return name