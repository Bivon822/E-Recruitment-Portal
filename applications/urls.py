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
    path("hr/applicants/export/", views.hr_export_applicants, name="hr_export_applicants"),
    path("hr/applicants/bulk/", views.hr_bulk_update, name="hr_bulk_update"),
    path("hr/applicant/<int:id>/notes/", views.add_application_note, name="add_application_note"),
    path("hr/interviews/", views.hr_interviews, name="hr_interviews"),
    path("hr/team/", views.hr_team, name="hr_team"),
    path("hr/team/<int:id>/toggle/", views.hr_toggle_member, name="hr_toggle_member"),
    path("hr/team/<int:id>/edit/", views.hr_edit_member, name="hr_edit_member"),
    path("hr/applicant/<int:id>/feedback/", views.interview_feedback, name="interview_feedback"),
    path("hr/analytics/", views.hr_analytics, name="hr_analytics"),
    path("hr/candidates/", views.hr_candidates, name="hr_candidates"),
    path("hr/candidates/<int:profile_id>/", views.hr_candidate_detail, name="hr_candidate_detail"),
    path("hr/candidates/<int:profile_id>/invite/", views.hr_invite_candidate, name="hr_invite_candidate"),
    path("hr/settings/emails/", views.hr_email_templates, name="hr_email_templates"),
    path("hr/settings/emails/<str:key>/", views.hr_edit_email_template, name="hr_edit_email_template"),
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