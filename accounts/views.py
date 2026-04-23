from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.contrib.auth import get_user_model
from applicants.models import ApplicantProfile
from accounts.decorators import hr_required
from .forms import HRUserCreateForm

User = get_user_model()


def register(request):

    if request.method == "POST":

        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '')

        #  Basic validation layer (important upgrade)
        if not username or not email or not password:
            messages.error(request, "All fields are required")
            return redirect('register')

        if len(password) < 6:
            messages.error(request, "Password must be at least 6 characters long")
            return redirect('register')

        if User.objects.filter(username=username).exists():
            messages.error(request, "Username already exists")
            return redirect('register')

        if User.objects.filter(email=email).exists():
            messages.error(request, "Email already registered")
            return redirect('register')

        #  Create user safely
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password
        )

        # Create profile
        ApplicantProfile.objects.get_or_create(user=user)

        messages.success(request, "Account created successfully. Please login.")

        return redirect('login')

    return render(request, "accounts/register.html")




def user_login(request):

    if request.user.is_authenticated:
        return redirect(
            "hr_dashboard" if request.user.is_staff else "applicant_dashboard"
        )

    if request.method == "POST":

        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        if not username or not password:
            messages.error(request, "Both username and password are required.")
            return redirect("login")

        user = authenticate(request, username=username, password=password)

        if user is not None:

            if not user.is_active:
                messages.error(request, "Account is inactive. Contact admin.")
                return redirect("login")

            login(request, user)

            messages.success(request, f"Welcome back, {user.username}! You have successfully logged in.")

            # Role-based redirect
            if user.is_staff:
                return redirect("hr_dashboard")
            else:
                return redirect("applicant_dashboard")

        else:
            messages.error(request, "Invalid username or password.")
            return redirect("login")

    return render(request, "accounts/login.html")



@hr_required
def create_hr_user(request):

    if request.method == "POST":
        form = HRUserCreateForm(request.POST)

        if form.is_valid():
            user = form.save()
            print("USER CREATED:", user.username)  # DEBUG

            messages.success(request, "New HR/Admin created successfully.")
            return redirect("hr_dashboard")

        else:
            print("FORM ERRORS:", form.errors)  # DEBUG

    else:
        form = HRUserCreateForm()

    return render(request, "accounts/create_hr_user.html", {"form": form})
    



def user_logout(request):
    logout(request)
    return redirect("login")