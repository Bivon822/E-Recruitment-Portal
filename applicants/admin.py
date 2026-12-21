from django.contrib import admin
from .models import ApplicantProfile, Education, Experience, Certification, Referee, Document

@admin.register(ApplicantProfile)
class ApplicantProfileAdmin(admin.ModelAdmin):

    list_display = ("user", "id_number", "county")
    search_fields = ("user__email", "user__first_name", "user__last_name", "id_number")

#admin.site.register(ApplicantProfile)
admin.site.register(Education)
admin.site.register(Experience)
admin.site.register(Certification)
admin.site.register(Referee)
admin.site.register(Document)




