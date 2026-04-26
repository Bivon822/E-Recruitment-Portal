from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from applicants.models import ApplicantProfile
from jobs.models import Job
from .models import Application, OfferLetter
from applicants.views import is_profile_complete
from accounts.decorators import hr_required
from django.db.models import Count
from applicants.models import (
    ApplicantProfile,
    Education,
    Experience,
    Certification,
    Document,
    Referee
)
from django.http import HttpResponse
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from .models import ApplicantProfile
from django.db.models import Count, Q
from django.core.paginator import Paginator
from django.core.mail import send_mail
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.conf import settings
import datetime
from .models import Interview
from .forms import InterviewForm
import json
from django.http import JsonResponse
from django.template.loader import get_template
from xhtml2pdf import pisa
from io import BytesIO
from django.core.files.base import ContentFile
from django.utils.timezone import now
from django.core.mail import EmailMessage
from .models import Notification
from django.contrib.auth import get_user_model

User = get_user_model()


def send_application_email(application):

    user = application.applicant.user
    job = application.job
    status = application.status

    # Only send for these statuses
    if status not in ["shortlisted", "rejected"]:
        return

    subject = "Application Status Update"

    # Render HTML template
    html_content = render_to_string(
        "emails/application_status.html",
        {
            "user": user,
            "job": job,
            "status": status,
            "year": datetime.datetime.now().year
        }
    )

    # Fallback plain text
    text_content = strip_tags(html_content)

    email = EmailMultiAlternatives(
        subject,
        text_content,
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
    )

    email.attach_alternative(html_content, "text/html")
    email.send()



def send_interview_email(application, interview):

    user = application.applicant.user
    job = application.job

    subject = "Interview Invitation"

    html_content = render_to_string(
        "emails/interview_invitation.html",
        {
            "user": user,
            "job": job,
            "interview": interview
        }
    )

    text_content = strip_tags(html_content)

    email = EmailMultiAlternatives(
        subject,
        text_content,
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
    )

    email.attach_alternative(html_content, "text/html")
    email.send()



@hr_required
def schedule_interview(request, id):

    application = get_object_or_404(Application, id=id)

    try:
        interview = application.interview
    except Interview.DoesNotExist:
        interview = None

    if request.method == "POST":
        form = InterviewForm(request.POST, instance=interview)

        if form.is_valid():
            interview = form.save(commit=False)
            interview.application = application
            interview.save()

            #  Update status automatically
            application.status = "interview"
            application.save()

            #  Send email
            send_interview_email(application, interview)

            messages.success(request, "Interview scheduled successfully.")
            return redirect("applicant_detail", id=id)

    else:
        form = InterviewForm(instance=interview)

    return render(request, "applications/schedule_interview.html", {
        "form": form,
        "application": application
    })



@hr_required
def interview_calendar(request):
    return render(request, "applications/interview_calendar.html")


@hr_required
def interview_events(request):

    interviews = Interview.objects.select_related(
        "application__applicant__user",
        "application__job"
    ).all()

    events = []

    for interview in interviews:
        events.append({
            "title": f"{interview.application.applicant.user.username} - {interview.application.job.title}",
            "start": f"{interview.interview_date}T{interview.interview_time}",
            "description": interview.location,
        })

    return JsonResponse(events, safe=False)




@login_required
def apply_job(request, job_id):

    profile = get_object_or_404(ApplicantProfile, user=request.user)

    # BLOCK if profile incomplete
    if not is_profile_complete(profile):

        messages.error(
            request,
            "Please complete your profile (Education, Experience, Certifications, Documents, Referees) before applying."
        )

        return redirect("applicant_dashboard")

    job = get_object_or_404(Job, id=job_id)

    # Prevent duplicate application
    if Application.objects.filter(applicant=profile, job=job).exists():
        messages.warning(request, "You have already applied for this job.")
        return redirect("job_detail", job_id=job.id)

    # CREATE APPLICATION (UNCHANGED)
    application = Application.objects.create(
        applicant=profile,
        job=job
    )

    # ===============================
    # NEW: CREATE HR NOTIFICATION
    # ===============================
    try:
        hr_users = User.objects.filter(is_staff=True)

        for hr in hr_users:
           Notification.objects.create(
            user=hr,
            message=f"New application for '{job.title}' by {request.user.username}",
            application=application   
        )
    except Exception as e:
        print("Notification failed:", e)
    # ===============================

    # SEND EMAIL (NEW - DOES NOT AFFECT LOGIC)
    try:
        subject = f"Application Received - {job.title}"

        html_content = render_to_string(
            "emails/application_success.html",
            {
                "user": request.user,
                "job": job,
                "application": application
            }
        )

        email = EmailMultiAlternatives(
            subject,
            "",  # fallback text
            settings.DEFAULT_FROM_EMAIL,
            [request.user.email]
        )

        email.attach_alternative(html_content, "text/html")
        email.send()

    except Exception as e:
        # Optional: log error, but don't break application flow
        print("Email failed:", e)

    #  ORIGINAL MESSAGE (UNCHANGED)
    messages.success(request, "Application submitted successfully!")

    return redirect("applicant_dashboard")



@login_required
def mark_notifications_read(request):

    Notification.objects.filter(
        user=request.user,
        is_read=False
    ).update(is_read=True)

    return redirect(request.META.get('HTTP_REFERER', 'hr_dashboard'))


@login_required
def open_notification(request, id):

    notification = get_object_or_404(Notification, id=id)

    notification.is_read = True
    notification.save()

    return redirect("applicant_detail", id=notification.application.id)

@hr_required
def hr_dashboard(request):

    jobs = Job.objects.all()

    #  Analytics
    total_applications = Application.objects.count()
    shortlisted = Application.objects.filter(status="shortlisted").count()
    rejected = Application.objects.filter(status="rejected").count()

    #  Bar Chart
    job_data = (
        Application.objects
        .values("job__title")
        .annotate(total=Count("id"))
    )
    job_labels = [item["job__title"] for item in job_data]
    job_counts = [item["total"] for item in job_data]

    #  Pie Chart
    status_data = (
        Application.objects
        .values("status")
        .annotate(total=Count("id"))
    )
    status_labels = [item["status"] for item in status_data]
    status_counts = [item["total"] for item in status_data]

    context = {
        "jobs": jobs,

        "total_applications": total_applications,
        "shortlisted": shortlisted,
        "rejected": rejected,

        "job_labels": job_labels,
        "job_counts": job_counts,
        "status_labels": status_labels,
        "status_counts": status_counts,
    }

    return render(request, "applications/hr_dashboard.html", context)




@hr_required
def hr_applicant_list(request):

    applications = Application.objects.select_related(
        "applicant__user", "job"
    ).all().order_by("-applied_at")

    jobs = Job.objects.all()

    # Filters
    job_id = request.GET.get("job")
    status = request.GET.get("status")
    query = request.GET.get("q")
    offer_status = request.GET.get("offer_status")

    
    if job_id:
        applications = applications.filter(job_id=job_id)

    if status:
        applications = applications.filter(status=status)

    if offer_status:
        applications = applications.filter(
            offer_letter__status=offer_status
        )

    if query:
        applications = applications.filter(
            Q(applicant__user__username__icontains=query) |
            Q(job__title__icontains=query)
        )

    # Pagination
    paginator = Paginator(applications, 5)
    page_number = request.GET.get("page")
    applications = paginator.get_page(page_number)

    context = {
        "applications": applications,
        "jobs": jobs,
        "selected_job": job_id,
        "selected_status": status,
        "query": query,
    }

    return render(request, "applications/hr_applicant_list.html", context)



@hr_required
def applicant_detail(request, id):

    application = get_object_or_404(Application, id=id)
    profile = application.applicant

    # Fetch ALL related data
    educations = profile.educations.all()
    experiences = profile.experiences.all()
    certifications = profile.certifications.all()
    documents = profile.documents.all()
    referees = profile.referees.all()

    return render(
        request,
        "applications/applicant_detail.html",
        {
            "application": application,
            "profile": profile,
            "educations": educations,
            "experiences": experiences,
            "certifications": certifications,
            "documents": documents,
            "referees": referees,
        }
    )



@hr_required
def update_application_status(request, id):

    application = get_object_or_404(Application, id=id)

    if request.method == "POST":
        new_status = request.POST.get("status")

        old_status = application.status
        application.status = new_status
        application.save()

        #  Send email ONLY if status changed
        if old_status != new_status:
            send_application_email(application)

        messages.success(request, "Application status updated successfully.")

    return redirect("applicant_detail", id=id)



# keep your decorator
@hr_required
def export_applicant_pdf(request, id):

    application = get_object_or_404(Application, id=id)
    profile = application.applicant

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{profile.user.username}.pdf"'

    doc = SimpleDocTemplate(response)
    styles = getSampleStyleSheet()

    content = []

    # ======================
    # BASIC INFO
    # ======================
    content.append(Paragraph(f"Applicant: {profile.user.username}", styles["Title"]))
    content.append(Spacer(1, 10))

    content.append(Paragraph(f"ID: {profile.id_number or ''}", styles["Normal"]))
    content.append(Paragraph(f"County: {profile.county or ''}", styles["Normal"]))
    content.append(Spacer(1, 10))

    # ======================
    # EDUCATION
    # ======================
    content.append(Paragraph("Education:", styles["Heading2"]))

    for edu in profile.educations.all():
        content.append(Paragraph(
            f"{edu.course} - {edu.institution} ({edu.start_year} - {edu.end_year})",
            styles["Normal"]
        ))

    content.append(Spacer(1, 10))

    # ======================
    # EXPERIENCE (FIXED HERE)
    # ======================
    content.append(Paragraph("Experience:", styles["Heading2"]))

    for exp in profile.experiences.all():

        end_date = "Present" if exp.currently_working else (exp.end_date or "")

        content.append(Paragraph(
            f"{exp.job_title} at {exp.company_name}",
            styles["Normal"]
        ))

        content.append(Paragraph(
            f"{exp.start_date} - {end_date}",
            styles["Normal"]
        ))

        content.append(Paragraph(
            f"{exp.responsibilities}",
            styles["Normal"]
        ))

        content.append(Spacer(1, 8))

    # ======================
    # CERTIFICATIONS (ADDED SAFELY)
    # ======================
    content.append(Paragraph("Certifications:", styles["Heading2"]))

    for cert in profile.certifications.all():
        content.append(Paragraph(
            f"{cert.course_name} - {cert.institution} ({cert.year_completed})",
            styles["Normal"]
        ))

    content.append(Spacer(1, 10))

    # ======================
    # REFEREES (ADDED SAFELY)
    # ======================
    content.append(Paragraph("Referees:", styles["Heading2"]))

    for ref in profile.referees.all():
        content.append(Paragraph(
            f"{ref.name} - {ref.position}, {ref.organization}",
            styles["Normal"]
        ))
        content.append(Paragraph(
            f"{ref.email} | {ref.phone_number}",
            styles["Normal"]
        ))
        content.append(Spacer(1, 6))

    doc.build(content)

    return response



@hr_required
def hr_delete_application(request, id):
    application = get_object_or_404(Application, id=id)

    application.delete()

    messages.success(request, "Application deleted successfully.")

    return redirect("hr_applicant_list")




@hr_required
def generate_offer_letter(request, id):

    application = get_object_or_404(Application, id=id)

    if application.status != "selected":
        messages.error(request, "Only selected candidates can receive offers.")
        return redirect("hr_applicant_list")

    # Prevent duplicate
    if hasattr(application, 'offer_letter'):
        messages.warning(request, "Offer already generated.")
        return redirect("hr_applicant_list")

    template = get_template("applications/offer_letter_template.html")

    html = template.render({
        "application": application,
        "today": now().date()
    })

    result = BytesIO()
    pisa.CreatePDF(html, dest=result)

    # Save file
    offer = OfferLetter(application=application)
    filename = f"offer_{application.id}.pdf"
    offer.file.save(filename, ContentFile(result.getvalue()))
    offer.save()

    # Send email
    email = EmailMessage(
        subject="Offer of Employment",
        body="Congratulations! Your offer letter is attached.",
        to=[application.applicant.user.email],
    )

    email.attach(filename, result.getvalue(), 'application/pdf')
    email.send()

    messages.success(request, "Offer letter sent successfully.")

    return redirect("hr_applicant_list")



@login_required
def respond_offer(request, id):

    offer = get_object_or_404(OfferLetter, id=id)

    # Ensure only the owner can respond
    if request.user != offer.application.applicant.user:
        messages.error(request, "Unauthorized access.")
        return redirect("applicant_dashboard")

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "accept":
            offer.status = "Accepted"

        elif action == "decline":
            offer.status = "Declined"

        offer.save()

        messages.success(request, "Your response has been recorded.")
        return redirect("my_offer_letter")

    return redirect("applicant_dashboard")


