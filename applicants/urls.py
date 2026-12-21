from django.urls import path
from . import views

urlpatterns = [
    path("dashboard/", views.applicant_dashboard, name="applicant_dashboard"),
    path("profile/", views.profile_detail, name="profile_detail"),
    path('profile/edit/', views.edit_profile, name='edit_profile'),
    path('education/', views.education_list, name='education_list'),
    path('education/add/', views.add_education, name='add_education'),
    path('education/delete/<int:id>/', views.delete_education, name='delete_education'),
    path('education/edit/<int:id>/', views.edit_education, name='edit_education'),
    path("experience/", views.experience_list, name="experience_list"),
    path("experience/add/", views.add_experience, name="add_experience"),
    path("experience/edit/<int:id>/", views.edit_experience, name="edit_experience"),
    path("experience/delete/<int:id>/", views.delete_experience, name="delete_experience"),
    path("documents/", views.document_list, name="document_list"),
    path("documents/upload/", views.upload_document, name="upload_document"),
    path("documents/delete/<int:id>/", views.delete_document, name="delete_document"),
    path("referees/", views.referee_list, name="referee_list"),
    path("referees/add/", views.add_referee, name="add_referee"),
    path("referees/edit/<int:id>/", views.edit_referee, name="edit_referee"),
    path("referees/delete/<int:id>/", views.delete_referee, name="delete_referee"),
    path("certifications/", views.certification_list, name="certification_list"),
    path("certifications/add/", views.add_certification, name="add_certification"),
    path("certifications/edit/<int:id>/", views.edit_certification, name="edit_certification"),
    path("certifications/delete/<int:id>/", views.delete_certification, name="delete_certification"),
    path('offer-letter/', views.my_offer_letter, name='my_offer_letter'),

    # Protected file downloads (owner or HR only)
    path("files/cv/<int:profile_id>/", views.serve_cv, name="serve_cv"),
    path("files/document/<int:id>/", views.serve_document, name="serve_document"),
    path("files/certificate/<int:id>/", views.serve_certificate, name="serve_certificate"),
]