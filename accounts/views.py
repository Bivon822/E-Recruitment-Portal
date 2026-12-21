from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth import views as auth_views
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.decorators import superuser_required
from applicants.models import ApplicantProfile

from .forms import HRUserCreateForm, RegisterForm


def _home_for(user):
    return "hr_dashboard" if user.is_staff else "applicant_dashboard"


def register(request):

    if request.user.is_authenticated:
        return redirect(_home_for(request.user))

    if request.method == "POST":
        form = RegisterForm(request.POST)

        if form.is_valid():
            user = form.save()
            # The post_save signal creates the profile; this is a safety net.
            ApplicantProfile.objects.get_or_create(user=user)

            messages.success(request, "Account created successfully. Please login.")
            return redirect('login')
    else:
        form = RegisterForm()

    return render(request, "accounts/register.html", {"form": form})


def user_login(request):

    if request.user.is_authenticated:
        return redirect(_home_for(request.user))

    if request.method == "POST":

        email = request.POST.get("email", "").strip()
        password = request.POST.get("password", "")

        if not email or not password:
            messages.error(request, "Both email and password are required.")
            return render(request, "accounts/login.html", {"next": request.POST.get("next", ""), "email": email})

        # EmailBackend matches the email case-insensitively. Inactive users are
        # rejected too, with the same generic message (no account enumeration).
        user = authenticate(request, email=email, password=password)

        if user is None:
            messages.error(request, "Invalid email or password.")
            return render(request, "accounts/login.html", {"next": request.POST.get("next", ""), "email": email})

        login(request, user)
        messages.success(request, f"Welcome back, {user.first_name or user.display_name}!")

        next_url = request.POST.get("next") or request.GET.get("next")
        if next_url and url_has_allowed_host_and_scheme(
            next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            return redirect(next_url)

        return redirect(_home_for(user))

    return render(request, "accounts/login.html", {"next": request.GET.get("next", "")})


@superuser_required
def create_hr_user(request):
    """Only superusers may create new HR/staff accounts."""

    if request.method == "POST":
        form = HRUserCreateForm(request.POST)

        if form.is_valid():
            member = form.save()
            messages.success(request, f"{member.display_name} can now sign in to the HR workspace.")
            return redirect("hr_team")
    else:
        form = HRUserCreateForm()

    return render(request, "accounts/create_hr_user.html", {"form": form})


@require_POST
def user_logout(request):
    logout(request)
    messages.success(request, "You have been logged out.")
    return redirect("login")


class PasswordChangeView(auth_views.PasswordChangeView):
    """Change password while signed in; shown inside the user's own layout."""

    template_name = "accounts/password_change.html"

    def get_success_url(self):
        return reverse("hr_dashboard" if self.request.user.is_staff else "applicant_dashboard")

    def form_valid(self, form):
        messages.success(self.request, "Your password has been changed.")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["base_template"] = (
            "hr_base.html" if self.request.user.is_staff else "applicants/base_applicant.html"
        )
        return context
