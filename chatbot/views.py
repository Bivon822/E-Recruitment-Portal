from django.shortcuts import render
from django.http import JsonResponse
import json

from applicants.models import ApplicantProfile
from applications.models import Application
from jobs.models import Job


def chatbot_response(request):
    data = json.loads(request.body)
    message = data.get("message", "").lower()
    user = request.user

    reply = "Sorry, I didn't understand that. Try asking about jobs, applications, or account help."

    # =========================
    # 🔹 GENERAL HELP (ALL USERS)
    # =========================
    if "create account" in message or "register" in message or "signup" in message:
        reply = "To create an account, click on Register and fill in your details, then verify your email."

    elif "login" in message:
        reply = "Click on Login and enter your username and password."

    elif "forgot password" in message or "reset password" in message:
        reply = "Click 'Forgot Password' on the login page. A reset link will be sent to your email."

    elif "how to apply" in message or "apply job" in message:
        reply = (
            "To apply for a job:\n"
            "1. Login to your account\n"
            "2. Complete your profile\n"
            "3. Go to Jobs\n"
            "4. Click 'Apply'"
        )

    elif "profile" in message:
        reply = (
            "Complete your profile under 'My Profile'. "
            "You must fill Education, Experience, Certifications, Documents, and Referees before applying."
        )

    elif "why can't i apply" in message or "apply not working" in message:
        reply = "You may need to complete your profile before applying."

    elif "dashboard" in message:
        reply = "Your dashboard shows your applications, profile status, and important updates."

    # =========================
    # 🔹 APPLICANT LOGIC
    # =========================
    elif user.is_authenticated and not user.is_staff:

        try:
            profile = ApplicantProfile.objects.get(user=user)

            if "my applications" in message:
                apps = Application.objects.filter(applicant=profile)

                if apps.exists():
                    reply = "📄 Your Applications:\n"
                    for app in apps:
                        reply += f"• {app.job.title} — {app.status}\n"
                else:
                    reply = "You have not applied for any jobs yet."

            elif "status" in message:
                apps = Application.objects.filter(applicant=profile)

                if apps.exists():
                    reply = "Your application statuses:\n"
                    for app in apps:
                        reply += f"• {app.job.title}: {app.status}\n"
                else:
                    reply = "No applications found."

            elif "offer" in message:
                app = Application.objects.filter(
                    applicant=profile,
                    status="Selected"
                ).first()

                if app and hasattr(app, "offer_letter"):
                    reply = "🎉 You have an offer letter. Check your dashboard to download it."
                else:
                    reply = "No offer letter available yet."

        except ApplicantProfile.DoesNotExist:
            reply = "Please complete your profile first."

    # =========================
    # 🔹 HR LOGIC
    # =========================
    elif user.is_authenticated and user.is_staff:

        if "applicants" in message:
            total = Application.objects.count()
            reply = f"Total applications received: {total}"

        elif "recent" in message:
            apps = Application.objects.order_by("-applied_at")[:5]

            if apps:
                reply = "Recent applications:\n"
                for app in apps:
                    reply += f"• {app.applicant.user.username} → {app.job.title}\n"
            else:
                reply = "No applications yet."

        elif "jobs" in message:
            total = Job.objects.count()
            reply = f"There are {total} jobs in the system."

    # =========================
    # 🔹 JOB LIST (ALL USERS)
    # =========================
    if "jobs" in message and "my" not in message:
        jobs = Job.objects.filter(is_active=True)[:5]

        if jobs:
            reply = "Available jobs:\n"
            for job in jobs:
                reply += f"• {job.title} ({job.location})\n"
        else:
            reply = "No jobs available at the moment."

    return JsonResponse({"reply": reply})