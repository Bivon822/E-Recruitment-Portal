from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.forms import UserCreationForm

User = get_user_model()


def clean_unique_email(value):
    email = (value or "").strip().lower()
    if not email:
        raise forms.ValidationError("Email is required.")
    if User.objects.filter(email__iexact=email).exists():
        raise forms.ValidationError("An account with this email already exists.")
    return email


class RegisterForm(UserCreationForm):
    """Applicant sign-up. People sign in with their email; no username is asked for."""

    first_name = forms.CharField(max_length=150, required=True)
    last_name = forms.CharField(max_length=150, required=True)
    email = forms.EmailField(required=True)
    phone_number = forms.CharField(max_length=15, required=False)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = [
            'first_name',
            'last_name',
            'email',
            'phone_number',
        ]

    def clean_email(self):
        return clean_unique_email(self.cleaned_data.get("email"))

    def _post_clean(self):
        # Set the username before the parent runs password validation, so the
        # "too similar to your details" check compares against real values.
        email = self.cleaned_data.get("email")
        if email:
            self.instance.username = User.username_from_email(email)
        super()._post_clean()

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = User.username_from_email(user.email)
        user.role = "applicant"
        user.is_staff = False

        if commit:
            user.save()

        return user


STAFF_ROLE_CHOICES = (
    ("hr", "HR officer: manages jobs and applicants"),
    ("interviewer", "Interviewer: only their interviews and feedback"),
    ("admin", "Administrator: everything, incl. approvals, team and settings"),
)


class StaffRoleMixin:
    """Role + department fields shared by the add and edit staff forms."""

    def _setup_role_fields(self):
        from departments.models import Department

        self.fields["role"] = forms.ChoiceField(choices=STAFF_ROLE_CHOICES, widget=forms.RadioSelect, initial="hr")
        # Set the widget before the queryset: assigning the queryset fills the widget's choices.
        self.fields["departments"].widget = forms.CheckboxSelectMultiple()
        self.fields["departments"].queryset = Department.objects.order_by("name")
        self.fields["departments"].required = False
        self.fields["departments"].help_text = "HR officers only. Leave empty for access to all departments."
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True

    def _apply_role(self, user):
        role = self.cleaned_data["role"]
        user.is_staff = True
        user.is_superuser = role == "admin"
        user.role = role

    def _save_departments(self, user):
        # Departments only restrict HR officers.
        if self.cleaned_data["role"] == "hr":
            user.departments.set(self.cleaned_data["departments"])
        else:
            user.departments.clear()


class HRUserCreateForm(StaffRoleMixin, forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput, strip=False,
                               help_text="They can change it after signing in.")

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email', 'departments', 'password']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._setup_role_fields()
        self.order_fields(["first_name", "last_name", "email", "password", "role", "departments"])

    def clean_email(self):
        return clean_unique_email(self.cleaned_data.get("email"))

    def _post_clean(self):
        super()._post_clean()
        # Apply the same AUTH_PASSWORD_VALIDATORS that registration uses.
        password = self.cleaned_data.get("password")
        if password:
            try:
                password_validation.validate_password(password, self.instance)
            except forms.ValidationError as error:
                self.add_error("password", error)

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = User.username_from_email(user.email)
        user.set_password(self.cleaned_data['password'])
        self._apply_role(user)

        if commit:
            user.save()
            self._save_departments(user)

        return user


class StaffMemberForm(StaffRoleMixin, forms.ModelForm):
    """Change an existing staff member's name, role and department access."""

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'departments']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._setup_role_fields()
        member = self.instance
        self.initial["role"] = "admin" if member.is_superuser else ("interviewer" if member.is_interviewer else "hr")
        self.order_fields(["first_name", "last_name", "role", "departments"])

    def save(self, commit=True):
        user = super().save(commit=False)
        self._apply_role(user)
        user.save()
        self._save_departments(user)
        return user
