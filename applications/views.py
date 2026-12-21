import datetime
import logging
from io import BytesIO

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.files.base import ContentFile
from django.core.mail import EmailMessage, EmailMultiAlternatives
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.template.loader import get_template, render_to_string
from django.utils.html import escape, strip_tags
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.timezone import localdate, now
from django.views.decorators.http import require_POST
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from xhtml2pdf import pisa

from accounts.decorators import hr_required
from applicants.models import ApplicantProfile
from applicants.views import is_profile_complete
from jobs.models import Job

from .forms import InterviewForm
from .models import Application, Interview, Notification, OfferLetter

logger = logging.getLogger(__name__)
User = get_user_model()

Status = Application.Status


# ================= EMAIL HELPERS ================= #

def _send_html_email(subject, template, context, recipient):
    """Send an HTML email. Failures are logged instead of breaking the request."""
    if not recipient:
        return False
    try:
        html_content = render_to_string(template, context)
        email = EmailMultiAlternatives(
            subject,
            strip_tags(html_content),
            settings.DEFAULT_FROM_EMAIL,
            [recipient],
        )
        email.attach_alternative(html_content, "text/html")
        email.send()
        return True
    except Exception:
        logger.exception("Failed to send '%s' email to user", subject)
        return False


def send_application_email(application):
    if application.status not in (Status.SHORTLISTED, Status.REJECTED):
        return

    user = application.applicant.user
    _send_html_email(
        "Application Status Update",
        "emails/application_status.html",
        {
            "user": user,
            "job": application.job,
            "status": application.status,
            "year": datetime.datetime.now().year,
        },
        user.email,
    )


def send_interview_email(application, interview):
    user = application.applicant.user
    _send_html_email(
        "Interview Invitation",
        "emails/interview_invitation.html",
        {"user": user, "job": application.job, "interview": interview},
        user.email,
    )


# ================= IN-APP NOTIFICATIONS ================= #

def notify_applicant(application, message):
    """In-app notification for the applicant (shown in their top-bar bell)."""
    Notification.objects.create(
        user=application.applicant.user, message=message, application=application
    )


def notify_hr(application, message):
    Notification.objects.bulk_create([
        Notification(user=hr, message=message, application=application)
        for hr in User.objects.filter(is_staff=True, is_active=True)
    ])


# ================= INTERVIEWS ================= #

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

            application.status = Status.INTERVIEW
            application.save(update_fields=["status"])

            send_interview_email(application, interview)
            notify_applicant(
                application,
                f"Interview scheduled for '{application.job.title}' on "
                f"{interview.interview_date:%d %b %Y} at {interview.interview_time:%H:%M}.",
            )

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
    )

    events = [
        {
            "title": f"{interview.application.applicant.user.display_name} - {interview.application.job.title}",
            "start": f"{interview.interview_date}T{interview.interview_time}",
            "description": interview.location,
        }
        for interview in interviews
    ]

    return JsonResponse(events, safe=False)


# ================= APPLYING ================= #

def _apply_response(request, url, ok=False):
    """Redirect normally, or return JSON for the in-page progress dialog.

    The JSON variant lets the browser show submission progress and then
    navigate itself, without consuming the flash messages meant for the next page.
    """
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"redirect": url, "ok": ok})
    return redirect(url)


@login_required
@require_POST
def apply_job(request, job_id):

    if request.user.is_staff:
        messages.error(request, "HR accounts cannot apply for jobs.")
        return _apply_response(request, reverse("job_detail", args=[job_id]))

    profile = get_object_or_404(ApplicantProfile, user=request.user)
    job = get_object_or_404(Job, id=job_id)

    if not job.is_active or job.application_deadline < localdate():
        messages.error(request, "This job is no longer accepting applications.")
        return _apply_response(request, reverse("job_detail", args=[job.id]))

    if not is_profile_complete(profile):
        messages.error(
            request,
            "Please complete your profile (Education, Experience, Certifications, Documents, Referees) before applying."
        )
        return _apply_response(request, reverse("job_detail", args=[job.id]))

    try:
        with transaction.atomic():
            application = Application.objects.create(applicant=profile, job=job)
    except IntegrityError:
        # unique_together (applicant, job) — covers double submits too.
        messages.warning(request, "You have already applied for this job.")
        return _apply_response(request, reverse("job_detail", args=[job.id]))

    notify_hr(application, f"New application for '{job.title}' by {request.user.display_name}")

    _send_html_email(
        f"Application Received - {job.title}",
        "emails/application_success.html",
        {"user": request.user, "job": job, "application": application},
        request.user.email,
    )

    # The confirmation page itself tells the applicant it worked.
    return _apply_response(request, reverse("application_submitted", args=[application.id]), ok=True)


# ================= NOTIFICATIONS ================= #

@login_required
@require_POST
def mark_notifications_read(request):

    Notification.objects.filter(
        user=request.user,
        is_read=False
    ).update(is_read=True)

    next_url = request.POST.get("next") or request.META.get("HTTP_REFERER")
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(next_url)
    return redirect("hr_dashboard" if request.user.is_staff else "applicant_dashboard")


@login_required
def open_notification(request, id):

    # Only the notification's owner can open it.
    notification = get_object_or_404(Notification, id=id, user=request.user)

    if not notification.is_read:
        notification.is_read = True
        notification.save(update_fields=["is_read"])

    if request.user.is_staff:
        if notification.application_id:
            return redirect("applicant_detail", id=notification.application_id)
        return redirect("hr_dashboard")

    if notification.application_id:
        return redirect("my_application_detail", id=notification.application_id)
    return redirect("applicant_dashboard")


# ================= HR DASHBOARD & APPLICANTS ================= #

@hr_required
def hr_dashboard(request):

    total_applications = Application.objects.count()
    shortlisted = Application.objects.filter(status=Status.SHORTLISTED).count()
    rejected = Application.objects.filter(status=Status.REJECTED).count()

    job_data = (
        Application.objects
        .values("job__title")
        .annotate(total=Count("id"))
        .order_by("job__title")
    )

    status_names = dict(Status.choices)
    status_data = (
        Application.objects
        .values("status")
        .annotate(total=Count("id"))
        .order_by("status")
    )

    context = {
        "jobs": Job.objects.all(),
        "total_applications": total_applications,
        "shortlisted": shortlisted,
        "rejected": rejected,
        "job_labels": [item["job__title"] for item in job_data],
        "job_counts": [item["total"] for item in job_data],
        "status_labels": [status_names.get(item["status"], item["status"]) for item in status_data],
        "status_counts": [item["total"] for item in status_data],
    }

    return render(request, "applications/hr_dashboard.html", context)


@hr_required
def hr_applicant_list(request):

    applications = (
        Application.objects
        .select_related("applicant__user", "job", "offer_letter")
        .order_by("-applied_at")
    )

    job_id = request.GET.get("job", "")
    status = request.GET.get("status", "")
    query = request.GET.get("q", "").strip()
    offer_status = request.GET.get("offer_status", "")

    if job_id.isdigit():
        applications = applications.filter(job_id=job_id)

    if status in Status.values:
        applications = applications.filter(status=status)

    if offer_status in OfferLetter.Status.values:
        applications = applications.filter(offer_letter__status=offer_status)

    if query:
        applications = applications.filter(
            Q(applicant__user__email__icontains=query) |
            Q(applicant__user__first_name__icontains=query) |
            Q(applicant__user__last_name__icontains=query) |
            Q(job__title__icontains=query)
        )

    paginator = Paginator(applications, 10)
    page_obj = paginator.get_page(request.GET.get("page"))

    # Keep the active filters when moving between pages.
    filter_params = request.GET.copy()
    filter_params.pop("page", None)

    context = {
        "applications": page_obj,
        "jobs": Job.objects.all(),
        "selected_job": job_id,
        "selected_status": status,
        "selected_offer_status": offer_status,
        "query": query,
        "status_choices": Status.choices,
        "offer_status_choices": OfferLetter.Status.choices,
        "filter_querystring": filter_params.urlencode(),
    }

    return render(request, "applications/hr_applicant_list.html", context)


@hr_required
def applicant_detail(request, id):

    application = get_object_or_404(
        Application.objects.select_related("applicant__user", "job"), id=id
    )
    profile = application.applicant

    return render(
        request,
        "applications/applicant_detail.html",
        {
            "application": application,
            "profile": profile,
            "educations": profile.educations.all(),
            "experiences": profile.experiences.all(),
            "certifications": profile.certifications.all(),
            "documents": profile.documents.all(),
            "referees": profile.referees.all(),
            "status_choices": Status.choices,
        }
    )


@hr_required
@require_POST
def update_application_status(request, id):

    application = get_object_or_404(Application, id=id)
    new_status = request.POST.get("status")

    if new_status not in Status.values:
        messages.error(request, "Invalid status.")
        return redirect("applicant_detail", id=id)

    if new_status != application.status:
        application.status = new_status
        application.save(update_fields=["status"])
        send_application_email(application)
        notify_applicant(
            application,
            f"Your application for '{application.job.title}' is now: {application.get_status_display()}.",
        )

    messages.success(request, "Application status updated successfully.")
    return redirect("applicant_detail", id=id)


def _p(text):
    """Escape user-supplied text for ReportLab, whose Paragraph parses markup."""
    return escape(str(text or "")).replace("\n", "<br/>")


@hr_required
def export_applicant_pdf(request, id):

    application = get_object_or_404(Application, id=id)
    profile = application.applicant

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="applicant_{application.id}.pdf"'

    doc = SimpleDocTemplate(response)
    styles = getSampleStyleSheet()
    content = []

    # BASIC INFO
    full_name = profile.user.display_name
    content.append(Paragraph(f"Applicant: {_p(full_name)}", styles["Title"]))
    content.append(Spacer(1, 10))
    content.append(Paragraph(f"Job: {_p(application.job.title)}", styles["Normal"]))
    content.append(Paragraph(f"Status: {_p(application.get_status_display())}", styles["Normal"]))
    content.append(Paragraph(f"ID: {_p(profile.id_number)}", styles["Normal"]))
    content.append(Paragraph(f"County: {_p(profile.county)}", styles["Normal"]))
    content.append(Spacer(1, 10))

    # EDUCATION
    content.append(Paragraph("Education:", styles["Heading2"]))
    for edu in profile.educations.all():
        content.append(Paragraph(
            f"{_p(edu.course)} - {_p(edu.institution)} ({edu.start_year} - {edu.end_year})",
            styles["Normal"]
        ))
    content.append(Spacer(1, 10))

    # EXPERIENCE
    content.append(Paragraph("Experience:", styles["Heading2"]))
    for exp in profile.experiences.all():
        end_date = "Present" if exp.currently_working else (exp.end_date or "")
        content.append(Paragraph(f"{_p(exp.job_title)} at {_p(exp.company_name)}", styles["Normal"]))
        content.append(Paragraph(f"{exp.start_date} - {end_date}", styles["Normal"]))
        content.append(Paragraph(_p(exp.responsibilities), styles["Normal"]))
        content.append(Spacer(1, 8))

    # CERTIFICATIONS
    content.append(Paragraph("Certifications:", styles["Heading2"]))
    for cert in profile.certifications.all():
        content.append(Paragraph(
            f"{_p(cert.course_name)} - {_p(cert.institution)} ({cert.year_completed})",
            styles["Normal"]
        ))
    content.append(Spacer(1, 10))

    # REFEREES
    content.append(Paragraph("Referees:", styles["Heading2"]))
    for ref in profile.referees.all():
        content.append(Paragraph(
            f"{_p(ref.name)} - {_p(ref.position)}, {_p(ref.organization)}",
            styles["Normal"]
        ))
        content.append(Paragraph(f"{_p(ref.email)} | {_p(ref.phone_number)}", styles["Normal"]))
        content.append(Spacer(1, 6))

    doc.build(content)
    return response


@hr_required
@require_POST
def hr_delete_application(request, id):
    application = get_object_or_404(Application, id=id)
    application.delete()
    messages.success(request, "Application deleted successfully.")
    return redirect("hr_applicant_list")


# ================= OFFER LETTERS ================= #

@hr_required
@require_POST
def generate_offer_letter(request, id):

    application = get_object_or_404(
        Application.objects.select_related("applicant__user", "job"), id=id
    )

    if application.status != Status.SELECTED:
        messages.error(request, "Only selected candidates can receive offers.")
        return redirect("hr_applicant_list")

    if OfferLetter.objects.filter(application=application).exists():
        messages.warning(request, "Offer already generated.")
        return redirect("hr_applicant_list")

    html = get_template("applications/offer_letter_template.html").render({
        "application": application,
        "today": localdate(),
    })

    result = BytesIO()
    pdf = pisa.CreatePDF(html, dest=result)
    if pdf.err:
        logger.error("Offer letter PDF generation failed for application %s", application.id)
        messages.error(request, "Could not generate the offer letter PDF.")
        return redirect("hr_applicant_list")

    pdf_bytes = result.getvalue()

    try:
        with transaction.atomic():
            offer = OfferLetter(application=application)
            offer.file.save("offer.pdf", ContentFile(pdf_bytes), save=False)
            offer.save()
    except IntegrityError:
        # Another request created the offer at the same time.
        messages.warning(request, "Offer already generated.")
        return redirect("hr_applicant_list")

    notify_applicant(
        application,
        f"Congratulations! You have received an offer for '{application.job.title}'. Open it to respond.",
    )

    try:
        email = EmailMessage(
            subject="Offer of Employment",
            body="Congratulations! Your offer letter is attached.",
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[application.applicant.user.email],
        )
        email.attach(f"Offer_Letter_{application.job.reference_number}.pdf", pdf_bytes, "application/pdf")
        email.send()
        messages.success(request, "Offer letter sent successfully.")
    except Exception:
        logger.exception("Failed to email offer letter for application %s", application.id)
        messages.warning(
            request,
            "Offer letter generated, but the email could not be sent. The applicant can still download it from their dashboard."
        )

    return redirect("hr_applicant_list")


@login_required
def download_offer_letter(request, id):
    """Serve an offer letter only to its applicant or to HR."""
    offer = get_object_or_404(
        OfferLetter.objects.select_related("application__applicant__user"), id=id
    )

    if not (request.user.is_staff or offer.application.applicant.user_id == request.user.id):
        raise PermissionDenied

    if not offer.file:
        raise Http404
    return FileResponse(offer.file.open("rb"), as_attachment=True, filename="Offer_Letter.pdf")


@login_required
@require_POST
def respond_offer(request, id):

    offer = get_object_or_404(OfferLetter, id=id)

    if request.user.id != offer.application.applicant.user_id:
        raise PermissionDenied

    if offer.status != OfferLetter.Status.PENDING:
        messages.warning(request, "You have already responded to this offer.")
        return redirect(f"{reverse('my_offer_letter')}?application={offer.application_id}")

    action = request.POST.get("action")
    if action == "accept":
        offer.status = OfferLetter.Status.ACCEPTED
    elif action == "decline":
        offer.status = OfferLetter.Status.DECLINED
    else:
        messages.error(request, "Invalid response.")
        return redirect(f"{reverse('my_offer_letter')}?application={offer.application_id}")

    offer.save(update_fields=["status"])
    messages.success(request, "Your response has been recorded.")
    return redirect(f"{reverse('my_offer_letter')}?application={offer.application_id}")


# ================= APPLICANT: MY APPLICATIONS ================= #

APPLICATION_TABS = (
    ("all", "All"),
    ("active", "In progress"),
    ("offers", "Offers"),
    ("closed", "Closed"),
)


def _own_applications(request):
    profile = get_object_or_404(ApplicantProfile, user=request.user)
    return (
        Application.objects
        .filter(applicant=profile)
        .select_related("job__department", "offer_letter", "interview")
        .order_by("-applied_at")
    )


@login_required
def my_applications(request):

    if request.user.is_staff:
        return redirect("hr_applicant_list")

    applications = _own_applications(request)
    closed = (Status.REJECTED, Status.WITHDRAWN)
    counts = {
        "all": applications.count(),
        "active": applications.filter(status__in=Application.IN_PROGRESS).count(),
        "offers": applications.filter(Q(status=Status.SELECTED) | Q(offer_letter__isnull=False)).distinct().count(),
        "closed": applications.filter(status__in=closed).count(),
    }

    tab = request.GET.get("tab", "all")
    if tab == "active":
        applications = applications.filter(status__in=Application.IN_PROGRESS)
    elif tab == "offers":
        applications = applications.filter(Q(status=Status.SELECTED) | Q(offer_letter__isnull=False)).distinct()
    elif tab == "closed":
        applications = applications.filter(status__in=closed)
    else:
        tab = "all"

    return render(request, "applications/my_applications.html", {
        "applications": applications,
        "tabs": [(key, label, counts[key]) for key, label in APPLICATION_TABS],
        "active_tab": tab,
    })


@login_required
def my_application_detail(request, id):

    if request.user.is_staff:
        return redirect("applicant_detail", id=id)

    # Scoped to the signed-in applicant: other people's applications are a 404.
    application = get_object_or_404(_own_applications(request), id=id)

    try:
        interview = application.interview
    except Interview.DoesNotExist:
        interview = None

    try:
        offer = application.offer_letter
    except OfferLetter.DoesNotExist:
        offer = None

    return render(request, "applications/my_application_detail.html", {
        "application": application,
        "job": application.job,
        "interview": interview,
        "offer": offer,
    })


@login_required
@require_POST
def withdraw_application(request, id):

    application = get_object_or_404(_own_applications(request), id=id)

    if not application.can_withdraw:
        messages.error(request, "This application can no longer be withdrawn.")
        return redirect("my_application_detail", id=id)

    application.status = Status.WITHDRAWN
    application.save(update_fields=["status"])
    notify_hr(
        application,
        f"{request.user.display_name} withdrew their application for '{application.job.title}'.",
    )

    messages.success(request, f"Your application for '{application.job.title}' has been withdrawn.")
    return redirect("my_application_detail", id=id)


@login_required
def application_submitted(request, id):
    """Confirmation screen shown right after applying."""

    if request.user.is_staff:
        return redirect("applicant_detail", id=id)

    application = get_object_or_404(_own_applications(request), id=id)
    return render(request, "applications/application_submitted.html", {
        "application": application,
        "job": application.job,
    })

