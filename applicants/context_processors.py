from django.utils.functional import SimpleLazyObject

from .utils import profile_summary


def applicant_profile(request):
    """``profile_nav``: profile completion for the applicant sidebar.

    Lazy, so pages that never use it (HR pages, public pages) run no queries.
    """
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated or user.is_staff:
        return {}

    def build():
        from .models import ApplicantProfile
        profile, _ = ApplicantProfile.objects.get_or_create(user=user)
        return profile_summary(profile)

    return {"profile_nav": SimpleLazyObject(build)}
