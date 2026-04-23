from django import forms
from .models import User
from django.contrib.auth.forms import UserCreationForm
from django import forms
from django.contrib.auth import get_user_model



class RegisterForm(UserCreationForm):

    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = [
            'username',
            'first_name',
            'last_name',
            'email',
            'phone_number',
            'password1',
            'password2'
        ]

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = "applicant"

        if commit:
            user.save()

        return user
    


User = get_user_model()


class HRUserCreateForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ['username', 'email', 'password']

    def save(self, commit=True):
        user = super().save(commit=False)

        #  HASH PASSWORD (VERY IMPORTANT)
        user.set_password(self.cleaned_data['password'])

        #  MAKE USER HR
        user.is_staff = True

        if commit:
            user.save()

        return user