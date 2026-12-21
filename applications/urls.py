from django.urls import path
from . import views

urlpatterns = [
    # Applicant
    path('my/', views.my_applications, name='my_applications'),
    path('my/<int:id>/', views.my_application_detail, name='my_application_detail'),
    path('my/<int:id>/withdraw/', views.withdraw_application, name='withdraw_application'),
    path('my/<int:id>/submitted/', views.application_submitted, name='application_submitted'),

    # Applying and HR
    path('apply/<int:job_id>/', views.apply_job, name='apply_job'),
    path("hr/dashboard/", views.hr_dashboard, name="hr_dashboard"),
    path("hr/applicants/", views.hr_applicant_list, name="hr_applicant_list"),
    path("hr/applicant/<int:id>/", views.applicant_detail, name="applicant_detail"),
    path("hr/applications/<int:id>/update/",
    views.update_application_status,
    name="update_application_status"),
    path("hr/interview/<int:id>/", views.schedule_interview, name="schedule_interview"),
    path("hr/export/<int:id>/", views.export_applicant_pdf, name="export_applicant_pdf"),
    path("hr/calendar/", views.interview_calendar, name="interview_calendar"),
    path("hr/calendar/events/", views.interview_events, name="interview_events"),
    path('hr/delete-application/<int:id>/', views.hr_delete_application, name='hr_delete_application'),
    path('hr/offer-letter/<int:id>/', views.generate_offer_letter, name='generate_offer_letter'),
    path('notifications/read/', views.mark_notifications_read, name='mark_notifications_read'),
    path('notification/<int:id>/', views.open_notification, name='open_notification'),
    path('offer/respond/<int:id>/', views.respond_offer, name='respond_offer'),
    path('offer/<int:id>/download/', views.download_offer_letter, name='download_offer_letter'),
]