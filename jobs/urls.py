from django.urls import path
from . import views

urlpatterns = [
    path("", views.job_list, name="job_list"),
    path('job/<int:job_id>/', views.job_detail, name='job_detail'),
    path("hr/jobs/", views.hr_job_list, name="hr_job_list"),
    path("hr/jobs/add/", views.hr_add_job, name="hr_add_job"),
    path("hr/jobs/edit/<int:id>/", views.hr_edit_job, name="hr_edit_job"),
    path("hr/jobs/delete/<int:id>/", views.hr_delete_job, name="hr_delete_job"),
    path("hr/jobs/toggle/<int:id>/", views.hr_toggle_job, name="hr_toggle_job"),
    path("hr/jobs/review/<int:id>/", views.hr_review_job, name="hr_review_job"),
    path("hr/departments/", views.hr_department_list, name="hr_department_list"),
    path("hr/departments/add/", views.hr_add_department, name="hr_add_department"),
    path('departments/edit/<int:id>/', views.hr_edit_department, name='hr_edit_department'),
    path('departments/delete/<int:id>/', views.hr_delete_department, name='hr_delete_department'),
]
