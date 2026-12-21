import csv
import datetime
import logging
from io import BytesIO

from django.conf import settings as dj_settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.files.base import ContentFile
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Max, Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import get_template
from django.urls import reverse
from django.utils.html import escape
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.timezone import localdate, now
from django.utils.timezone import localtime as timezone_localtime
from django.views.decorators.http import require_POST
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from xhtml2pdf import pisa

from accounts.decorators import hr_required, manager_required, superuser_required
from accounts.permissions import scope_applications, scope_interviews, scope_jobs
from applicants.models import ApplicantProfile
from applicants.utils import get_profile_status
from applicants.views import is_profile_complete
from jobs.models import Job

from . import analytics, help_guide, reports
from .email_defaults import PLACEHOLDERS
from .emails import (
    absolute_url,
    application_context,
    interview_context,
    interview_ics,
    render_email,
    send_plain_email,
    send_templated_email,
)
from .forms import EmailTemplateForm, FeedbackForm, InterviewForm
from .models import (
    Application,
    ApplicationNote,
    EmailTemplate,
    Interview,
    InterviewFeedback,
    Notification,
    OfferLetter,
    StatusChange,
)

logger = logging.getLogger(__name__)
User = get_user_model()

Status = Application.Status
RejectionReason = Application.RejectionReason


# ================= NOTIFICATIONS (helpers) ================= #

def notify_applicant(application, message):
    """In-app notification for the applicant (shown in their top-bar bell)."""
    Notification.objects.create(user=application.applicant.user, message=message, application=application)


def hr_recipients(job):
    """Active HR officers/administrators who can see this job's department."""
    staff = User.objects.filter(is_staff=True, is_active=True).exclude(role="interviewer", is_superuser=False)
    return [u for u in staff.prefetch_related("departments")
            if u.is_superuser or not u.departments.all() or job.department in u.departments.all()]


def notify_hr(application, message):
    Notification.objects.bulk_create([
        Notification(user=user, message=message, application=application)
        for user in hr_recipients(application.job)
    ])


# ================= STATUS CHANGES ================= #

def send_status_email(application):
    """Shortlisted and rejected candidates get an email (wording is editable by HR)."""
    key = {Status.SHORTLISTED: "shortlisted", Status.REJECTED: "rejected"}.get(application.status)
    if key:
        send_templated_email(key, application.applicant.user.email, application_context(application))


def change_status(application, new_status, by, rejection_reason=""):
    """Change status (recorded in history), then email/notify the applicant."""
    note = RejectionReason(rejection_reason).label if rejection_reason in RejectionReason.values else ""
    if not application.set_status(new_status, by=by, note=note, rejection_reason=rejection_reason):
        return False
    send_status_email(application)
    notify_applicant(
        application,
        f"Your application for '{application.job.title}' is now: {application.get_status_display()}.",
    )
    return True


def _read_rejection_reason(request, new_status):
    """Rejecting requires an internal reason. Returns (reason, error)."""
    if new_status != Status.REJECTED:
        return "", None
    reason = request.POST.get("rejection_reason", "")
    if reason not in RejectionReason.values:
        return "", "Choose a reason for rejecting (it's internal and never shown to the candidate)."
    return reason, None


def _hr_application(request, id):
    """An application the signed-in staff member is allowed to see, or 404."""
    queryset = Application.objects.select_related("applicant__user", "job__department")
    return get_object_or_404(scope_applications(request.user, queryset), id=id)


# ================= INTERVIEWS ================= #

@manager_required
def schedule_interview(request, id):

    application = _hr_application(request, id)

    try:
        interview = application.interview
    except Interview.DoesNotExist:
        interview = None
    previous_panel = set(interview.panel.values_list("id", flat=True)) if interview else set()

    form = InterviewForm(request.POST or None, instance=interview)
    if request.method == "POST" and form.is_valid():
        is_new = interview is None
        interview = form.save(commit=False)
        interview.application = application
        interview.save()
        form.save_m2m()

        application.set_status(Status.INTERVIEW, by=request.user,
                               note="Interview scheduled" if is_new else "Interview rescheduled")

        ics = ("interview.ics", interview_ics(interview), "text/calendar")

        # Candidate: templated email + calendar invite + portal notification.
        send_templated_email(
            "interview_invitation", application.applicant.user.email,
            application_context(application, **interview_context(interview)), attachments=[ics],
        )
        details = interview_context(interview)
        notify_applicant(
            application,
            f"Interview {'scheduled' if is_new else 'updated'} for '{application.job.title}': "
            f"{details['interview_date']} at {details['interview_time']}.",
        )

        # Panel: everyone gets the (updated) invite; new members also get a notification.
        panel = list(interview.panel.all())
        candidate = application.applicant.user.display_name
        link = absolute_url(reverse("applicant_detail", args=[application.id]))
        send_plain_email(
            f"Interview panel: {candidate}, {application.job.title}",
            f"You are on the interview panel for {candidate} ({application.job.title}).\n\n"
            f"When: {details['interview_date']} at {details['interview_time']} ({interview.duration_minutes} min)\n"
            f"Format: {details['interview_mode']}\nWhere: {details['interview_location']}\n\n"
            f"Candidate profile and feedback form: {link}\n\nA calendar invitation is attached.",
            [member.email for member in panel],
            attachments=[ics],
        )
        Notification.objects.bulk_create([
            Notification(user=member, application=application,
                         message=f"You're on the interview panel for {candidate} ({application.job.title}) "
                                 f"on {details['interview_date']}.")
            for member in panel if member.id not in previous_panel and member != request.user
        ])

        messages.success(request, "Interview saved. The candidate and panel have been sent calendar invites.")
        return redirect("applicant_detail", id=id)

    return render(request, "applications/schedule_interview.html", {
        "form": form,
        "application": application,
        "email_preview": _interview_email_preview(application),
        "instruction_snippets": INSTRUCTION_SNIPPETS,
    })


# One-click sentences for "Additional instructions" on the scheduling form.
INSTRUCTION_SNIPPETS = (
    "Please bring your original certificates and national ID.",
    "Please arrive 15 minutes early.",
    "Ask for the HR office at reception.",
    "Dress code: business attire.",
    "Bring a copy of your CV.",
    "The interview includes a short practical test.",
)


def _interview_email_preview(application):
    """Data for the live "what the candidate will receive" preview on the scheduling form."""
    from django.conf import settings as dj_settings

    from .email_defaults import DEFAULT_INTERVIEW_INSTRUCTIONS, DEFAULTS

    template = EmailTemplate.objects.filter(key="interview_invitation").first()
    subject, body = (template.subject, template.body) if template else DEFAULTS["interview_invitation"]
    return {
        "active": template.is_active if template else True,
        "subject": subject,
        "body": body,
        "context": dict(application_context(application), organisation=dj_settings.ORGANISATION_NAME),
        "defaults": DEFAULT_INTERVIEW_INSTRUCTIONS,
        "modes": dict(Interview.Mode.choices),
    }


@hr_required
def interview_calendar(request):
    return render(request, "applications/interview_calendar.html")


@hr_required
def interview_events(request):
    interviews = scope_interviews(request.user, Interview.objects.select_related(
        "application__applicant__user", "application__job"))

    events = [
        {
            "title": f"{interview.application.applicant.user.display_name} - {interview.application.job.title}",
            "start": f"{interview.interview_date}T{interview.interview_time}",
            "end": (interview.starts_at + datetime.timedelta(minutes=interview.duration_minutes)).isoformat(),
            "description": interview.where,
            "url": reverse("applicant_detail", args=[interview.application_id]),
        }
        for interview in interviews
    ]
    return JsonResponse(events, safe=False)


@hr_required
def hr_interviews(request):
    today = localdate()
    base = scope_interviews(request.user, Interview.objects.all())
    when = request.GET.get("when", "upcoming")
    interviews = base.select_related("application__applicant__user", "application__job").prefetch_related("panel")
    if when == "past":
        interviews = interviews.filter(interview_date__lt=today).order_by("-interview_date", "-interview_time")
    else:
        when = "upcoming"
        interviews = interviews.filter(interview_date__gte=today).order_by("interview_date", "interview_time")

    page = Paginator(interviews, 20).get_page(request.GET.get("page"))
    # Which of these the signed-in user still owes feedback for.
    given = set(InterviewFeedback.objects.filter(interviewer=request.user)
                .values_list("application_id", flat=True))
    for interview in page:
        interview.on_my_panel = request.user in interview.panel.all()
        interview.feedback_given = interview.application_id in given

    return render(request, "applications/hr_interviews.html", {
        "interviews": page,
        "when": when,
        "today": today,
        "upcoming_count": base.filter(interview_date__gte=today).count(),
        "past_count": base.filter(interview_date__lt=today).count(),
    })


@hr_required
def interview_feedback(request, id):
    """Panel members (and HR managers) record a structured assessment."""
    application = _hr_application(request, id)
    try:
        interview = application.interview
    except Interview.DoesNotExist:
        interview = None

    on_panel = bool(interview and interview.panel.filter(id=request.user.id).exists())
    if not (on_panel or request.user.is_hr_manager):
        raise PermissionDenied

    existing = InterviewFeedback.objects.filter(application=application, interviewer=request.user).first()
    form = FeedbackForm(request.POST or None, instance=existing)
    if request.method == "POST" and form.is_valid():
        feedback = form.save(commit=False)
        feedback.application = application
        feedback.interviewer = request.user
        feedback.save()
        messages.success(request, "Thanks, your feedback has been saved.")
        return redirect(reverse("applicant_detail", args=[id]) + "#feedback")

    return render(request, "applications/interview_feedback.html", {
        "form": form,
        "application": application,
        "interview": interview,
        "existing": existing,
    })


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

    if not job.is_open:
        messages.error(request, "This job is no longer accepting applications.")
        return _apply_response(request, reverse("job_detail", args=[job.id]))

    if not is_profile_complete(profile):
        messages.error(
            request,
            "Please complete your profile (Education, Experience, Certifications, Documents, Referees) before applying."
        )
        return _apply_response(request, reverse("job_detail", args=[job.id]))

    source = request.POST.get("source", "")
    if source not in Application.Source.values:
        source = ""

    try:
        with transaction.atomic():
            application = Application.objects.create(applicant=profile, job=job, source=source)
            StatusChange.objects.create(
                application=application, from_status="", to_status=Status.SUBMITTED, changed_by=request.user,
            )
    except IntegrityError:
        # unique_together (applicant, job) — covers double submits too.
        messages.warning(request, "You have already applied for this job.")
        return _apply_response(request, reverse("job_detail", args=[job.id]))

    notify_hr(application, f"New application for '{job.title}' by {request.user.display_name}")
    send_templated_email("application_received", request.user.email, application_context(application))

    # The confirmation page itself tells the applicant it worked.
    return _apply_response(request, reverse("application_submitted", args=[application.id]), ok=True)


# ================= NOTIFICATIONS (views) ================= #

@login_required
@require_POST
def mark_notifications_read(request):

    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)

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

    # Internal links only (e.g. "/jobs/hr/jobs/edit/3/").
    if notification.link.startswith("/") and not notification.link.startswith("//"):
        return redirect(notification.link)

    if request.user.is_staff:
        if notification.application_id:
            return redirect("applicant_detail", id=notification.application_id)
        return redirect("hr_dashboard")

    if notification.application_id:
        return redirect("my_application_detail", id=notification.application_id)
    return redirect("applicant_dashboard")


# ================= HR DASHBOARD ================= #

@hr_required
def hr_dashboard(request):
    if request.user.is_interviewer:
        return redirect("hr_interviews")

    user = request.user
    today = localdate()
    week_ago = now() - datetime.timedelta(days=7)
    applications = scope_applications(user, Application.objects.all())
    jobs = scope_jobs(user, Job.objects.all())
    interviews = scope_interviews(user, Interview.objects.all())
    offers = OfferLetter.objects.filter(application__in=applications)

    kpis = {
        "open_jobs": jobs.filter(status=Job.Status.PUBLISHED, is_active=True, application_deadline__gte=today).count(),
        "applications": applications.count(),
        "new_this_week": applications.filter(applied_at__gte=week_ago).count(),
        "needs_review": applications.filter(status=Status.SUBMITTED).count(),
        "interviews_this_week": interviews.filter(
            interview_date__range=(today, today + datetime.timedelta(days=7))).count(),
        "offers_pending": offers.filter(status=OfferLetter.Status.PENDING).count(),
        "offers_accepted": offers.filter(status=OfferLetter.Status.ACCEPTED).count(),
    }

    # Hiring funnel: how many applications are at each stage right now.
    counts = dict(applications.values_list("status").annotate(n=Count("id")).order_by())
    total = max(kpis["applications"], 1)
    funnel = [
        {"value": value, "label": label, "count": counts.get(value, 0),
         "percent": round(counts.get(value, 0) * 100 / total)}
        for value, label in Status.choices
    ]

    top_jobs = jobs.annotate(n=Count("application")).filter(n__gt=0).order_by("-n")[:5]
    top_max = max([job.n for job in top_jobs] or [1])

    return render(request, "applications/hr_dashboard.html", {
        "kpis": kpis,
        "funnel": funnel,
        "top_jobs": top_jobs,
        "top_max": top_max,
        "recent_applications": applications.select_related("applicant__user", "job").order_by("-applied_at")[:6],
        "upcoming_interviews": interviews.filter(interview_date__gte=today)
            .select_related("application__applicant__user", "application__job")
            .order_by("interview_date", "interview_time")[:5],
        "closing_soon": jobs.filter(
            status=Job.Status.PUBLISHED, is_active=True,
            application_deadline__range=(today, today + datetime.timedelta(days=7)))
            .annotate(n=Count("application")).order_by("application_deadline")[:5],
        "pending_offers": offers.filter(status=OfferLetter.Status.PENDING)
            .select_related("application__applicant__user", "application__job").order_by("-issued_at")[:5],
        "awaiting_approval": jobs.filter(status=Job.Status.PENDING).select_related("created_by")
            if user.is_superuser else [],
        "my_feedback_due": Interview.objects.filter(panel=user, interview_date__lte=today)
            .exclude(application__feedback__interviewer=user)
            .select_related("application__applicant__user", "application__job")[:5],
    })


# ================= APPLICANT PIPELINE ================= #

def _filtered_applications(request):
    """Applications matching the list filters (shared by the list and CSV export)."""
    applications = scope_applications(request.user, Application.objects.all())
    applications = (
        applications.select_related("applicant__user", "job__department", "offer_letter")
        .prefetch_related("feedback")
        .order_by("-applied_at")
    )

    job_id = request.GET.get("job", "")
    query = request.GET.get("q", "").strip()
    offer_status = request.GET.get("offer_status", "")

    if job_id.isdigit():
        applications = applications.filter(job_id=job_id)
    if offer_status in OfferLetter.Status.values:
        applications = applications.filter(offer_letter__status=offer_status)
    if query:
        applications = applications.filter(
            Q(applicant__user__first_name__icontains=query)
            | Q(applicant__user__last_name__icontains=query)
            | Q(applicant__user__email__icontains=query)
            | Q(job__title__icontains=query)
            | Q(job__reference_number__icontains=query)
        )

    # Stage counts are computed before the stage filter so every tab shows its total.
    stage_counts = dict(applications.values_list("status").annotate(n=Count("id")).order_by())
    status = request.GET.get("status", "")
    if status in Status.values:
        applications = applications.filter(status=status)

    return applications, stage_counts, {
        "job": job_id, "q": query, "offer_status": offer_status, "status": status,
    }


@manager_required
def hr_applicant_list(request):
    applications, stage_counts, filters = _filtered_applications(request)

    page_obj = Paginator(applications, 15).get_page(request.GET.get("page"))

    params = request.GET.copy()
    params.pop("page", None)
    stage_params = request.GET.copy()
    for key in ("page", "status"):
        stage_params.pop(key, None)

    stages = [{"value": "", "label": "All", "count": sum(stage_counts.values())}] + [
        {"value": value, "label": label, "count": stage_counts.get(value, 0)}
        for value, label in Status.choices
    ]
    jobs = scope_jobs(request.user, Job.objects.order_by("title"))

    return render(request, "applications/hr_applicant_list.html", {
        "applications": page_obj,
        "jobs": jobs,
        "selected_job_obj": jobs.filter(id=filters["job"]).first() if filters["job"].isdigit() else None,
        "filters": filters,
        "stages": stages,
        "status_choices": Status.choices,
        "rejection_reasons": RejectionReason.choices,
        "offer_status_choices": OfferLetter.Status.choices,
        "filter_querystring": params.urlencode(),
        "stage_querystring": stage_params.urlencode(),
    })


def _csv_cell(value):
    """Neutralise spreadsheet formulas in user-entered text (CSV injection)."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@manager_required
def hr_export_applicants(request):
    """CSV of the applicant list with the current filters applied."""
    applications, _, _ = _filtered_applications(request)

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="applicants_{localdate():%Y%m%d}.csv"'
    response.write("\ufeff")  # BOM so Excel opens UTF-8 correctly

    writer = csv.writer(response)
    writer.writerow(["Application no.", "Applicant", "Email", "Phone", "Job", "Job ref", "Department",
                     "Status", "Applied on", "Source", "Interview score", "Rejection reason", "Offer status"])
    for app in applications:
        user = app.applicant.user
        offer = getattr(app, "offer_letter", None)
        summary = app.feedback_summary
        writer.writerow([_csv_cell(v) for v in (
            app.reference, user.get_full_name(), user.email, user.phone_number or "",
            app.job.title, app.job.reference_number, app.job.department.name,
            app.get_status_display(), timezone_localtime(app.applied_at).strftime("%Y-%m-%d %H:%M"),
            app.get_source_display(), summary["average"] if summary else "",
            app.get_rejection_reason_display(), offer.get_status_display() if offer else "",
        )])
    return response


@manager_required
@require_POST
def hr_bulk_update(request):
    """Move several applications to one stage."""
    new_status = request.POST.get("status")
    ids = [i for i in request.POST.getlist("ids") if i.isdigit()]
    back = request.POST.get("next") or reverse("hr_applicant_list")
    if not url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}):
        back = reverse("hr_applicant_list")

    if new_status not in Status.values or not ids:
        messages.error(request, "Choose at least one applicant and a stage.")
        return redirect(back)

    reason, error = _read_rejection_reason(request, new_status)
    if error:
        messages.error(request, error)
        return redirect(back)

    changed = 0
    selected = scope_applications(request.user, Application.objects.filter(id__in=ids))
    for application in selected.select_related("applicant__user", "job"):
        changed += change_status(application, new_status, by=request.user, rejection_reason=reason)

    label = Status(new_status).label
    messages.success(request, f"{changed} application{'s' if changed != 1 else ''} moved to {label}.")
    return redirect(back)


def _profile_sections(profile):
    return {
        "educations": profile.educations.order_by("-end_year"),
        "experiences": profile.experiences.order_by("-currently_working", "-start_date"),
        "certifications": profile.certifications.order_by("-year_completed"),
        "documents": profile.documents.order_by("-uploaded_at"),
        "referees": profile.referees.all(),
    }


@hr_required
def applicant_detail(request, id):
    application = _hr_application(request, id)
    profile = application.applicant

    try:
        interview = application.interview
    except Interview.DoesNotExist:
        interview = None

    feedback = list(application.feedback.select_related("interviewer"))
    on_panel = bool(interview and interview.panel.filter(id=request.user.id).exists())

    context = {
        "application": application,
        "profile": profile,
        "can_manage": request.user.is_hr_manager,
        "status_choices": Status.choices,
        "rejection_reasons": RejectionReason.choices,
        "history": application.status_changes.select_related("changed_by").order_by("-changed_at", "-id"),
        "notes": application.notes.select_related("author") if request.user.is_hr_manager else [],
        "interview": interview,
        "panel": list(interview.panel.all()) if interview else [],
        "feedback": feedback,
        "feedback_summary": application.feedback_summary,
        "can_give_feedback": on_panel or request.user.is_hr_manager,
        "my_feedback": next((f for f in feedback if f.interviewer_id == request.user.id), None),
        "other_applications": scope_applications(
            request.user, Application.objects.filter(applicant=profile).exclude(id=application.id)
        ).select_related("job"),
    }
    context.update(_profile_sections(profile))
    return render(request, "applications/applicant_detail.html", context)


@manager_required
@require_POST
def update_application_status(request, id):

    application = _hr_application(request, id)
    new_status = request.POST.get("status")

    if new_status not in Status.values:
        messages.error(request, "Invalid status.")
        return redirect("applicant_detail", id=id)

    reason, error = _read_rejection_reason(request, new_status)
    if error:
        messages.error(request, error)
        return redirect("applicant_detail", id=id)

    if change_status(application, new_status, by=request.user, rejection_reason=reason):
        messages.success(request, f"Status changed to {application.get_status_display()}.")
    else:
        messages.info(request, "The status was already set to that.")
    return redirect("applicant_detail", id=id)


@manager_required
@require_POST
def add_application_note(request, id):
    application = _hr_application(request, id)
    text = request.POST.get("text", "").strip()
    if text:
        ApplicationNote.objects.create(application=application, author=request.user, text=text[:5000])
        messages.success(request, "Note added.")
    else:
        messages.error(request, "The note was empty.")
    return redirect(reverse("applicant_detail", args=[id]) + "#notes")


# ================= ANALYTICS ================= #

ANALYTICS_PERIODS = (("30", "Last 30 days"), ("90", "Last 90 days"), ("365", "Last 12 months"), ("all", "All time"))


@manager_required
def hr_analytics(request):
    period = request.GET.get("period", "90")
    if period not in dict(ANALYTICS_PERIODS):
        period = "90"
    job_id = request.GET.get("job", "")
    jobs = scope_jobs(request.user, Job.objects.order_by("title"))
    if not (job_id.isdigit() and jobs.filter(id=job_id).exists()):
        job_id = ""

    report = analytics.build_report(
        request.user, days=None if period == "all" else int(period), job_id=int(job_id) if job_id else None,
    )
    return render(request, "applications/hr_analytics.html", {
        "report": report,
        "periods": ANALYTICS_PERIODS,
        "period": period,
        "jobs": jobs,
        "job_id": job_id,
    })


@manager_required
def hr_reports(request):
    """Recruitment report for a period, with filters, print view and CSV export."""
    filters = reports.parse_filters(request)
    query = request.GET.copy()
    query.pop("preset", None)
    query["from"], query["to"] = filters.date_from.isoformat(), filters.date_to.isoformat()
    return render(request, "applications/hr_reports.html", {
        "f": filters,
        "report": reports.build_report(request.user, filters),
        "options": reports.filter_options(request.user),
        "export_query": query.urlencode(),
        "generated_at": now(),
        "organisation": dj_settings.ORGANISATION_NAME,
    })


@manager_required
def hr_reports_export(request):
    """CSV of the applications behind the report (same filters)."""
    filters = reports.parse_filters(request)
    applications = (reports.filtered_applications(request.user, filters)
                    .select_related("applicant__user", "job__department", "offer_letter")
                    .prefetch_related("feedback").order_by("applied_at"))

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="recruitment_report_{filters.date_from:%Y%m%d}-{filters.date_to:%Y%m%d}.csv"')
    response.write("\ufeff")  # BOM so Excel opens UTF-8 correctly
    writer = csv.writer(response)
    writer.writerow([f"Recruitment report: {filters.date_from:%d %b %Y} to {filters.date_to:%d %b %Y}"])
    writer.writerow([f"Generated {timezone_localtime(now()):%d %b %Y %H:%M} by {request.user.get_full_name() or request.user.email}"])
    writer.writerow([])
    writer.writerow(["Application no.", "Applicant", "Gender", "County", "Job", "Job ref", "Department",
                     "Status", "Applied on", "Source", "Interview score", "Rejection reason", "Offer status"])
    for app in applications:
        user, profile = app.applicant.user, app.applicant
        offer = getattr(app, "offer_letter", None)
        summary = app.feedback_summary
        writer.writerow([_csv_cell(v) for v in (
            app.reference, user.get_full_name(), profile.get_gender_display() if profile.gender else "",
            profile.county or "", app.job.title, app.job.reference_number, app.job.department.name,
            app.get_status_display(), timezone_localtime(app.applied_at).strftime("%Y-%m-%d %H:%M"),
            app.get_source_display(), summary["average"] if summary else "",
            app.get_rejection_reason_display(), offer.get_status_display() if offer else "",
        )])
    return response


# ================= HELP / USER GUIDE ================= #

@hr_required
def hr_help(request):
    return render(request, "applications/help/index.html", {
        "groups": help_guide.grouped_topics(request.user),
    })


@hr_required
def hr_help_topic(request, slug):
    topic = help_guide.TOPIC_INDEX.get(slug)
    if topic is None or not help_guide.can_see(request.user, topic):
        raise Http404("No such help topic.")
    previous_topic, next_topic = help_guide.neighbours(request.user, slug)
    return render(request, "applications/help/topic.html", {
        "topic": topic,
        "section_name": help_guide.SECTION_NAMES[topic["section"]],
        "groups": help_guide.grouped_topics(request.user),
        "previous_topic": previous_topic,
        "next_topic": next_topic,
        "body_template": f"applications/help/topics/{slug}.html",
    })


# ================= TALENT POOL ================= #

@manager_required
def hr_candidates(request):
    query = request.GET.get("q", "").strip()
    county = request.GET.get("county", "").strip()
    qualification = request.GET.get("qualification", "").strip()

    candidates = (
        ApplicantProfile.objects.filter(user__is_active=True, user__is_staff=False)
        .select_related("user")
        .annotate(application_count=Count("application", distinct=True),
                  last_applied=Max("application__applied_at"))
    )
    if query:
        candidates = candidates.filter(
            Q(user__first_name__icontains=query) | Q(user__last_name__icontains=query)
            | Q(user__email__icontains=query)
            | Q(educations__course__icontains=query) | Q(educations__qualification__icontains=query)
            | Q(educations__institution__icontains=query)
            | Q(experiences__job_title__icontains=query) | Q(experiences__company_name__icontains=query)
            | Q(experiences__responsibilities__icontains=query)
            | Q(certifications__course_name__icontains=query)
        ).distinct()
    if county:
        candidates = candidates.filter(county__icontains=county)
    if qualification:
        candidates = candidates.filter(educations__qualification__icontains=qualification).distinct()

    page = Paginator(candidates.order_by("-last_applied", "-id"), 15).get_page(request.GET.get("page"))
    for profile in page:
        status = get_profile_status(profile)
        profile.completion = round(sum(status.values()) * 100 / len(status))
        latest = profile.experiences.order_by("-currently_working", "-start_date").first()
        profile.headline = f"{latest.job_title} at {latest.company_name}" if latest else ""
        top_edu = profile.educations.order_by("-end_year").first()
        profile.top_education = f"{top_edu.qualification}, {top_edu.course}" if top_edu else ""

    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "applications/hr_candidates.html", {
        "candidates": page,
        "filters": {"q": query, "county": county, "qualification": qualification},
        "filter_querystring": params.urlencode(),
        "total": candidates.count(),
    })


def _invitable_jobs(user, profile):
    return (scope_jobs(user, Job.objects.filter(status=Job.Status.PUBLISHED, is_active=True,
                                                application_deadline__gte=localdate()))
            .exclude(application__applicant=profile).order_by("title"))


@manager_required
def hr_candidate_detail(request, profile_id):
    profile = get_object_or_404(
        ApplicantProfile.objects.select_related("user").filter(user__is_staff=False), id=profile_id)
    visible = scope_applications(request.user, Application.objects.filter(applicant=profile)).select_related("job")
    status = get_profile_status(profile)

    context = {
        "profile": profile,
        "applications": visible,
        "hidden_applications": Application.objects.filter(applicant=profile).count() - visible.count(),
        "invitable_jobs": _invitable_jobs(request.user, profile),
        "completion": round(sum(status.values()) * 100 / len(status)),
        "status": status,
    }
    context.update(_profile_sections(profile))
    return render(request, "applications/hr_candidate_detail.html", context)


@manager_required
@require_POST
def hr_invite_candidate(request, profile_id):
    profile = get_object_or_404(ApplicantProfile.objects.select_related("user"), id=profile_id, user__is_staff=False)
    job = get_object_or_404(_invitable_jobs(request.user, profile), id=request.POST.get("job") or 0)
    message = request.POST.get("message", "").strip()[:1000]

    job_path = reverse("job_detail", args=[job.id])
    Notification.objects.create(
        user=profile.user, link=job_path,
        message=f"You're invited to apply for '{job.title}'. Open the job to apply before "
                f"{job.application_deadline:%d %b %Y}.",
    )
    send_plain_email(
        f"Invitation to apply: {job.title}",
        f"Dear {profile.user.short_name},\n\n"
        f"Based on your profile, we'd like to invite you to apply for the position of {job.title} "
        f"(ref {job.reference_number}). Applications close on {job.application_deadline:%d %B %Y}.\n\n"
        + (f"{message}\n\n" if message else "")
        + f"View the job and apply: {absolute_url(job_path)}\n\nKind regards,\nThe Recruitment Team",
        [profile.user.email],
    )
    messages.success(request, f"{profile.user.display_name} has been invited to apply for {job.title}.")
    return redirect("hr_candidate_detail", profile_id=profile.id)


# ================= EMAIL TEMPLATES ================= #

SAMPLE_CONTEXT = {
    "applicant_name": "Amina",
    "applicant_full_name": "Amina Otieno",
    "job_title": "Data Analyst",
    "job_reference": "REF/DA/2026/01",
    "application_number": "APP-2026-00042",
    "portal_link": "https://careers.example.org/applications/my/42/",
    "interview_date": "Monday, 12 January 2027",
    "interview_time": "10:00 AM",
    "interview_duration": "1 hour",
    "interview_mode": "In person",
    "interview_location": "Head office, 2nd floor, Room 4",
    "interview_notes": "Please bring your original certificates.",
}


@superuser_required
def hr_email_templates(request):
    from .email_defaults import DEFAULTS

    # Make sure every template exists (e.g. if one was deleted in the admin).
    for key, (subject, body) in DEFAULTS.items():
        EmailTemplate.objects.get_or_create(key=key, defaults={"subject": subject, "body": body})
    return render(request, "applications/hr_email_templates.html", {
        "templates": EmailTemplate.objects.select_related("updated_by"),
    })


@superuser_required
def hr_edit_email_template(request, key):
    from django.conf import settings as dj_settings

    from .email_defaults import DEFAULTS

    template = get_object_or_404(EmailTemplate, key=key)
    form = EmailTemplateForm(request.POST or None, instance=template)

    if request.method == "POST" and request.POST.get("action") == "reset":
        template.subject, template.body = DEFAULTS[key]
        template.updated_by = request.user
        template.save()
        messages.success(request, "Template reset to the default wording.")
        return redirect("hr_edit_email_template", key=key)

    if request.method == "POST" and form.is_valid():
        template = form.save(commit=False)
        template.updated_by = request.user
        template.save()
        if request.POST.get("action") == "test":
            context = dict(SAMPLE_CONTEXT, organisation=dj_settings.ORGANISATION_NAME)
            sent = send_templated_email(key, request.user.email, context)
            if sent:
                messages.success(request, f"Saved, and a test email was sent to {request.user.email}.")
            else:
                messages.warning(request, "Saved, but the test email could not be sent (or the email is switched off).")
        else:
            messages.success(request, "Template saved.")
        return redirect("hr_edit_email_template", key=key)

    preview = render_email(key, dict(SAMPLE_CONTEXT, organisation=dj_settings.ORGANISATION_NAME))
    return render(request, "applications/hr_edit_email_template.html", {
        "form": form,
        "template": template,
        "placeholders": PLACEHOLDERS,
        "preview": preview,
    })


# ================= TEAM ================= #

@superuser_required
def hr_team(request):
    members = (User.objects.filter(is_staff=True).prefetch_related("departments")
               .order_by("-is_active", "first_name", "email"))
    return render(request, "applications/hr_team.html", {"members": members})


@superuser_required
def hr_edit_member(request, id):
    from accounts.forms import StaffMemberForm

    member = get_object_or_404(User, id=id, is_staff=True)
    form = StaffMemberForm(request.POST or None, instance=member)
    if request.method == "POST" and form.is_valid():
        if member == request.user and form.cleaned_data["role"] != "admin":
            messages.error(request, "You can't remove your own administrator role.")
        else:
            form.save()
            messages.success(request, f"{member.display_name}'s access has been updated.")
            return redirect("hr_team")
    return render(request, "applications/hr_edit_member.html", {"form": form, "member": member})


@superuser_required
@require_POST
def hr_toggle_member(request, id):
    member = get_object_or_404(User, id=id, is_staff=True)
    if member == request.user:
        messages.error(request, "You can't deactivate your own account.")
    else:
        member.is_active = not member.is_active
        member.save(update_fields=["is_active"])
        state = "reactivated" if member.is_active else "deactivated"
        messages.success(request, f"{member.display_name} has been {state}.")
    return redirect("hr_team")


# ================= PDF / DELETE ================= #

def _p(text):
    """Escape user-supplied text for ReportLab, whose Paragraph parses markup."""
    return escape(str(text or "")).replace("\n", "<br/>")


@hr_required
def export_applicant_pdf(request, id):

    application = _hr_application(request, id)
    profile = application.applicant

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="applicant_{application.id}.pdf"'

    doc = SimpleDocTemplate(response)
    styles = getSampleStyleSheet()
    content = []

    # BASIC INFO
    content.append(Paragraph(f"Applicant: {_p(profile.user.display_name)}", styles["Title"]))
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


@manager_required
@require_POST
def hr_delete_application(request, id):
    application = _hr_application(request, id)
    application.delete()
    messages.success(request, "Application deleted successfully.")
    return redirect("hr_applicant_list")


# ================= OFFER LETTERS ================= #

@manager_required
@require_POST
def generate_offer_letter(request, id):

    application = _hr_application(request, id)

    if application.status != Status.SELECTED:
        messages.error(request, "Only selected candidates can receive offers.")
        return redirect("hr_applicant_list")

    if OfferLetter.objects.filter(application=application).exists():
        messages.warning(request, "Offer already generated.")
        return redirect("hr_applicant_list")

    from django.conf import settings as dj_settings

    html = get_template("applications/offer_letter_template.html").render({
        "application": application,
        "today": localdate(),
        "organisation": dj_settings.ORGANISATION_NAME,
        "organisation_address": dj_settings.ORGANISATION_ADDRESS,
        "organisation_contact": dj_settings.ORGANISATION_CONTACT,
        "reference_prefix": dj_settings.REFERENCE_PREFIX,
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

    sent = send_templated_email(
        "offer_letter", application.applicant.user.email,
        application_context(application, portal_link=absolute_url(
            f"{reverse('my_offer_letter')}?application={application.id}")),
        attachments=[(f"Offer_Letter_{application.job.reference_number}.pdf", pdf_bytes, "application/pdf")],
    )
    if sent:
        messages.success(request, "Offer letter sent successfully.")
    else:
        messages.warning(
            request,
            "Offer letter generated, but the email could not be sent. The applicant can still download it from their dashboard."
        )

    return redirect("hr_applicant_list")


@login_required
def download_offer_letter(request, id):
    """Serve an offer letter only to its applicant or to HR who can see the application."""
    offer = get_object_or_404(
        OfferLetter.objects.select_related("application__applicant__user"), id=id
    )

    if request.user.is_staff:
        if not scope_applications(request.user, Application.objects.filter(id=offer.application_id)).exists():
            raise PermissionDenied
    elif offer.application.applicant.user_id != request.user.id:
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
    notify_hr(
        offer.application,
        f"{request.user.display_name} {offer.get_status_display().lower()} the offer for "
        f"'{offer.application.job.title}'.",
    )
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

    application.set_status(Status.WITHDRAWN, by=request.user, note="Withdrawn by applicant")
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
