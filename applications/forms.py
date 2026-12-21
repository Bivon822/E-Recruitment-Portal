from django import forms
from django.contrib.auth import get_user_model
from django.utils.timezone import localdate

from .email_defaults import PLACEHOLDERS
from .models import EmailTemplate, Interview, InterviewFeedback


class StaffChoiceField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, user):
        return f"{user.display_name} ({user.staff_role_label})"


class InterviewForm(forms.ModelForm):
    panel = StaffChoiceField(
        queryset=get_user_model().objects.none(), required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Interview panel",
        help_text="Panel members get a calendar invite and can submit feedback.",
    )

    class Meta:
        model = Interview
        fields = ["interview_date", "interview_time", "duration_minutes", "mode", "location", "meeting_link",
                  "notes", "panel"]
        help_texts = {
            "notes": "Date, time, format and location are added to the email automatically. "
                     "Leave this empty to use the standard instructions for the format.",
        }
        labels = {
            "interview_date": "Date",
            "interview_time": "Start time",
            "duration_minutes": "Duration (minutes)",
            "mode": "Format",
            "location": "Room / address",
            "meeting_link": "Meeting link",
            "notes": "Additional instructions (optional)",
        }
        widgets = {
            "interview_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "interview_time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "duration_minutes": forms.NumberInput(attrs={"min": 15, "max": 480, "step": 15}),
            "location": forms.TextInput(attrs={"placeholder": "e.g. Head office, 2nd floor, Room 4"}),
            "meeting_link": forms.URLInput(attrs={"placeholder": "https://meet.google.com/... or Teams/Zoom link"}),
            "notes": forms.Textarea(attrs={"rows": 3, "placeholder": "e.g. Bring your original certificates. Ask for Jane at reception."}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["panel"].queryset = (
            get_user_model().objects.filter(is_staff=True, is_active=True).order_by("first_name", "email")
        )

    def clean_interview_date(self):
        date = self.cleaned_data.get("interview_date")
        if date and date < localdate() and "interview_date" in self.changed_data:
            raise forms.ValidationError("The interview date can't be in the past.")
        return date

    def clean(self):
        cleaned = super().clean()
        mode = cleaned.get("mode")
        if mode == Interview.Mode.VIDEO and not cleaned.get("meeting_link"):
            self.add_error("meeting_link", "Add the meeting link for a video interview.")
        if mode == Interview.Mode.IN_PERSON and not cleaned.get("location"):
            self.add_error("location", "Add the room or address for an in-person interview.")
        return cleaned


SCORE_CHOICES = [(i, str(i)) for i in range(1, 6)]


class FeedbackForm(forms.ModelForm):
    class Meta:
        model = InterviewFeedback
        fields = ["technical", "communication", "experience", "culture", "recommendation", "comments"]
        widgets = {
            "technical": forms.RadioSelect(choices=SCORE_CHOICES),
            "communication": forms.RadioSelect(choices=SCORE_CHOICES),
            "experience": forms.RadioSelect(choices=SCORE_CHOICES),
            "culture": forms.RadioSelect(choices=SCORE_CHOICES),
            "recommendation": forms.RadioSelect,
            "comments": forms.Textarea(attrs={"rows": 4, "class": "form-control",
                                             "placeholder": "Strengths, concerns and evidence from the interview"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _no_blank_choice(self)


def _no_blank_choice(form):
    # RadioSelect shouldn't offer an empty "Select an option" button.
    form.fields["recommendation"].choices = InterviewFeedback.Recommendation.choices


class EmailTemplateForm(forms.ModelForm):
    class Meta:
        model = EmailTemplate
        fields = ["subject", "body", "is_active"]
        labels = {"is_active": "Send this email"}
        widgets = {"body": forms.Textarea(attrs={"rows": 14, "spellcheck": "true"})}

    def clean_body(self):
        body = self.cleaned_data["body"]
        try:
            body.format_map({key: "" for key in PLACEHOLDERS})
        except KeyError as error:
            raise forms.ValidationError(f"Unknown placeholder {{{error.args[0]}}}. Use only the ones listed.")
        except (ValueError, IndexError):
            raise forms.ValidationError("Curly braces must only be used around placeholders, e.g. {job_title}.")
        return body

    def clean_subject(self):
        subject = self.cleaned_data["subject"]
        try:
            subject.format_map({key: "" for key in PLACEHOLDERS})
        except (KeyError, ValueError, IndexError):
            raise forms.ValidationError("The subject has an unknown or broken placeholder.")
        return subject
