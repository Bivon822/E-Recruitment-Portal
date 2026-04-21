from django import forms
from .models import Job
from .models import Department


class JobForm(forms.ModelForm):
    class Meta:
        model = Job
        fields = "__all__"

        widgets = {
            "application_deadline": forms.DateInput(attrs={"type": "date"})
        }

class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = "__all__"