from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

UserModel = get_user_model()


class EmailBackend(ModelBackend):
    """Authenticate with ``email`` + ``password`` (email match is case-insensitive).

    Usage: ``authenticate(request, email=..., password=...)``.
    Calls that pass ``username`` (e.g. the Django admin login) fall through to
    the regular ModelBackend listed after this one in AUTHENTICATION_BACKENDS.
    """

    def authenticate(self, request, email=None, password=None, **kwargs):
        if not email or password is None:
            return None

        try:
            user = UserModel._default_manager.get(email__iexact=email.strip())
        except UserModel.DoesNotExist:
            # Run the hasher anyway so response time doesn't reveal whether
            # an account exists for this email.
            UserModel().set_password(password)
            return None
        except UserModel.MultipleObjectsReturned:
            # Prevented by the unique email constraint; refuse rather than guess.
            return None

        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
