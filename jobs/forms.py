from crispy_forms.helper import FormHelper
from crispy_forms.layout import Column, Fieldset, Layout, Row
from django import forms
from django.utils.timezone import localdate

from .models import Department, Job


class JobForm(forms.ModelForm):
    class Meta:
        model = Job
        # Approval fields (status, reviewer, ...) are set by the workflow, never by the form.
        fields = [
            "title", "reference_number", "department", "category", "location", "employment_type",
            "vacancies", "salary_range", "application_deadline", "description", "responsibilities",
            "requirements", "posted_by", "is_active",
        ]

        labels = {
            "is_active": "Open for applications",
            "reference_number": "Reference number",
            "salary_range": "Salary range",
        }
        help_texts = {
            "responsibilities": "One per line. Each line becomes a bullet point.",
            "requirements": "One per line. Each line becomes a bullet point.",
            "is_active": "Untick to close the job without deleting it.",
        }
        widgets = {
            "application_deadline": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "title": forms.TextInput(attrs={"placeholder": "e.g. Data Analyst"}),
            "reference_number": forms.TextInput(attrs={"placeholder": "e.g. REF/DA/2026/01"}),
            "category": forms.TextInput(attrs={"placeholder": "e.g. Research"}),
            "location": forms.TextInput(attrs={"placeholder": "e.g. Nairobi, Kenya"}),
            "salary_range": forms.TextInput(attrs={"placeholder": "e.g. KES 80,000 - 100,000"}),
            "description": forms.Textarea(attrs={"rows": 4, "placeholder": "What the role is about"}),
            "responsibilities": forms.Textarea(attrs={"rows": 5}),
            "requirements": forms.Textarea(attrs={"rows": 5}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            # HR officers limited to some departments can only post in those.
            from accounts.permissions import scope_departments
            self.fields["department"].queryset = scope_departments(user, Department.objects.order_by("name"))
        self.helper = FormHelper()
        self.helper.form_tag = False
        self.helper.disable_csrf = True
        self.helper.layout = Layout(
            Fieldset(
                "Basics",
                Row(Column("title", css_class="col-md-8"), Column("reference_number", css_class="col-md-4"), css_class="gx-3"),
                Row(Column("department", css_class="col-md-6"), Column("category", css_class="col-md-6"), css_class="gx-3"),
                Row(Column("location", css_class="col-md-6"), Column("employment_type", css_class="col-md-3"),
                    Column("vacancies", css_class="col-md-3"), css_class="gx-3"),
                Row(Column("salary_range", css_class="col-md-6"), Column("application_deadline", css_class="col-md-6"),
                    css_class="gx-3"),
            ),
            Fieldset("Description", "description", "responsibilities", "requirements"),
            Fieldset(
                "Publishing",
                Row(Column("posted_by", css_class="col-md-6"), Column("is_active", css_class="col-md-6 pt-md-4"),
                    css_class="gx-3"),
            ),
        )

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
