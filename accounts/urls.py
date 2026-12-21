from django.urls import path
from . import views

urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.user_login, name="login"),
    path("logout/", views.user_logout, name="logout"),
    path('create-hr/', views.create_hr_user, name='create_hr_user'),
    path('password/change/', views.PasswordChangeView.as_view(), name='password_change'),
]