from django.contrib import admin
from .models import Application
from applicants.models import ApplicantProfile


class ApplicantInline(admin.StackedInline):
    model = ApplicantProfile
    extra = 0


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):

    list_display = ("applicant", "job", "status", "applied_at")
    list_filter = ("status", "job")
    search_fields = ("applicant__user__email", "applicant__user__first_name", "applicant__user__last_name", "job__title")
    list_editable = ("status",)