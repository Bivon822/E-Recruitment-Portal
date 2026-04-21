from django.contrib import admin
from .models import Job

#admin.site.register(Job)
@admin.register(Job)
class JobAdmin(admin.ModelAdmin):

    list_display = ("title", "department", "location", "application_deadline")
    search_fields = ("title", "reference_number")
    list_filter = ("department", "location")