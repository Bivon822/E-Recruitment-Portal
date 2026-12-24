from django.db.models.signals import post_save
from django.dispatch import receiver
from django.conf import settings
from applicants.models import ApplicantProfile

User = settings.AUTH_USER_MODEL

from django.contrib.auth import get_user_model
UserModel = get_user_model()


@receiver(post_save, sender=UserModel)
def create_applicant_profile(sender, instance, created, **kwargs):
    """
    Automatically create an ApplicantProfile for users with role 'applicant'.
    """
    if kwargs.get("raw"):
        # Loading a fixture (e.g. moving data to PostgreSQL): the profile is in the data already.
        return
    if created and instance.role == 'applicant':
        ApplicantProfile.objects.create(user=instance)