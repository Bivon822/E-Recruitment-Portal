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


class HRUserCreateForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput, strip=False)

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email', 'password']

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
        user.role = "hr"
        user.is_staff = True

        if commit:
            user.save()

        return user
