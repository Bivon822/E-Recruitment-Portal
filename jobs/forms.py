from django import forms
from django.utils.timezone import localdate

from .models import Department, Job


class JobForm(forms.ModelForm):
    class Meta:
        model = Job
        fields = "__all__"

        widgets = {
            "application_deadline": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 4}),
            "responsibilities": forms.Textarea(attrs={"rows": 4}),
            "requirements": forms.Textarea(attrs={"rows": 4}),
        }

    def clean_application_deadline(self):
        deadline = self.cleaned_data.get("application_deadline")
        # Only block past deadlines on new jobs; old jobs can be edited as-is.
        changed = "application_deadline" in self.changed_data
        if deadline and changed and deadline < localdate():
            raise forms.ValidationError("The application deadline cannot be in the past.")
        return deadline

    def clean_vacancies(self):
        vacancies = self.cleaned_data.get("vacancies")
        if vacancies is not None and vacancies < 1:
            raise forms.ValidationError("There must be at least one vacancy.")
        return vacancies


class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = "__all__"
