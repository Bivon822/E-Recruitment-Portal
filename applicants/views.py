import os
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.timezone import localdate, localtime
from django.views.decorators.http import require_POST

from applications.models import Application, Interview, OfferLetter

from .forms import (
    AccountDetailsForm,
    ApplicantProfileForm,
    CertificationForm,
    DocumentForm,
    EducationForm,
    ExperienceForm,
    RefereeForm,
)
from .models import ApplicantProfile, Certification, Document, Education, Experience, Referee
from .utils import get_profile_status, profile_summary


def is_profile_complete(profile):
    """Single source of truth for "can this applicant apply?" (see utils.get_profile_status)."""
    return all(get_profile_status(profile).values())


def applicant_required(view_func):
    """Logged-in applicants only; HR staff are sent to their own dashboard."""

    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if request.user.is_staff:
            return redirect("hr_dashboard")
        return view_func(request, *args, **kwargs)

    return wrapper


def _profile(request):
    profile, _ = ApplicantProfile.objects.get_or_create(user=request.user)
    return profile


def _form_page(request, form, *, title, subtitle, back, submit, icon, multipart=False, extra=None):
    """Render the shared add/edit form page."""
    context = {
        "form": form,
        "title": title,
        "subtitle": subtitle,
        "back_url_name": back,
        "submit_label": submit,
        "icon": icon,
        "multipart": multipart,
        "is_edit": bool(getattr(form.instance, "pk", None)),
    }
    context.update(extra or {})
    return render(request, "applicants/form_page.html", context)


# ================= DASHBOARD ================= #

@applicant_required
def applicant_dashboard(request):
    from jobs.views import open_jobs

    profile = _profile(request)
    applications = (
        Application.objects.filter(applicant=profile)
        .select_related("job__department")
        .order_by("-applied_at")
    )

    stats = {
        "total": applications.count(),
        "in_progress": applications.filter(status__in=Application.IN_PROGRESS).count(),
        "interviews": applications.filter(status=Application.Status.INTERVIEW).count(),
        "offers": applications.filter(
            Q(status=Application.Status.SELECTED) | Q(offer_letter__isnull=False)
        ).distinct().count(),
    }

    upcoming_interviews = (
        Interview.objects
        .filter(application__applicant=profile, interview_date__gte=localdate(),
                application__status__in=Application.IN_PROGRESS)
        .select_related("application__job")
        .order_by("interview_date", "interview_time")[:3]
    )

    recommended_jobs = (
        open_jobs()
        .exclude(application__applicant=profile)
        .order_by("-posted_at")[:3]
    )

    # Offers waiting for a decision are the most important thing to show.
    pending_offers = (
        OfferLetter.objects
        .filter(application__applicant=profile, status=OfferLetter.Status.PENDING)
        .select_related("application__job")
        .order_by("-issued_at")
    )

    hour = localtime().hour
    greeting = "Good morning" if hour < 12 else "Good afternoon" if hour < 17 else "Good evening"

    summary = profile_summary(profile)

    return render(request, "applicants/dashboard.html", {
        "profile": profile,
        "summary": summary,
        "profile_percentage": summary["percent"],
        "stats": stats,
        "recent_applications": applications[:4],
        "upcoming_interviews": upcoming_interviews,
        "recommended_jobs": recommended_jobs,
        "greeting": greeting,
        "pending_offers": pending_offers,
    })


# ================= PERSONAL INFO ================= #

@applicant_required
def profile_detail(request):
    profile = _profile(request)
    return render(request, "applicants/profile_detail.html", {
        "profile": profile,
        "summary": profile_summary(profile),
        "status": get_profile_status(profile),
    })


@applicant_required
def edit_profile(request):
    profile = _profile(request)

    if request.method == "POST":
        account_form = AccountDetailsForm(request.POST, instance=request.user, prefix="account")
        form = ApplicantProfileForm(request.POST, request.FILES, instance=profile)

        if account_form.is_valid() and form.is_valid():
            account_form.save()
            form.save()
            messages.success(request, "Personal information saved.")
            return redirect("profile_detail")
    else:
        account_form = AccountDetailsForm(instance=request.user, prefix="account")
        form = ApplicantProfileForm(instance=profile)

    return render(request, "applicants/edit_profile.html", {
        "form": form,
        "account_form": account_form,
        "profile": profile,
    })


# ================= EDUCATION ================= #

@applicant_required
def education_list(request):
    profile = _profile(request)
    return render(request, "applicants/education_list.html", {
        "educations": Education.objects.filter(applicant=profile).order_by("-end_year", "-start_year"),
    })


def _education_form(request, instance=None):
    form = EducationForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        education = form.save(commit=False)
        education.applicant = _profile(request)
        education.save()
        messages.success(request, "Education saved.")
        return redirect("education_list")
    return _form_page(
        request, form,
        title="Edit education" if instance else "Add education",
        subtitle="Add your highest and most relevant qualifications first.",
        back="education_list", submit="Save education", icon="bi-mortarboard",
        extra={"datalist": ("Certificate", "Diploma", "Higher Diploma", "Bachelor's degree",
                            "Postgraduate Diploma", "Master's degree", "PhD")},
    )


@applicant_required
def add_education(request):
    return _education_form(request)


@applicant_required
def edit_education(request, id):
    education = get_object_or_404(Education, id=id, applicant=_profile(request))
    return _education_form(request, education)


@applicant_required
@require_POST
def delete_education(request, id):
    get_object_or_404(Education, id=id, applicant=_profile(request)).delete()
    messages.success(request, "Education record deleted.")
    return redirect("education_list")


# ================= EXPERIENCE ================= #

@applicant_required
def experience_list(request):
    profile = _profile(request)
    return render(request, "applicants/experience_list.html", {
        "experiences": Experience.objects.filter(applicant=profile).order_by("-currently_working", "-start_date"),
    })


def _experience_form(request, instance=None):
    form = ExperienceForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        experience = form.save(commit=False)
        experience.applicant = _profile(request)
        if experience.currently_working:
            experience.end_date = None
        experience.save()
        messages.success(request, "Work experience saved.")
        return redirect("experience_list")
    return _form_page(
        request, form,
        title="Edit experience" if instance else "Add experience",
        subtitle="Start with your current or most recent role.",
        back="experience_list", submit="Save experience", icon="bi-briefcase",
    )


@applicant_required
def add_experience(request):
    return _experience_form(request)


@applicant_required
def edit_experience(request, id):
    experience = get_object_or_404(Experience, id=id, applicant=_profile(request))
    return _experience_form(request, experience)


@applicant_required
@require_POST
def delete_experience(request, id):
    get_object_or_404(Experience, id=id, applicant=_profile(request)).delete()
    messages.success(request, "Experience removed.")
    return redirect("experience_list")


# ================= DOCUMENTS ================= #

REQUIRED_DOCUMENTS = (("cv", "CV / Resume"), ("id", "National ID"))


@applicant_required
def document_list(request):
    profile = _profile(request)
    documents = Document.objects.filter(applicant=profile).order_by("-uploaded_at")
    uploaded_types = set(documents.values_list("document_type", flat=True))
    return render(request, "applicants/document_list.html", {
        "documents": documents,
        "required_documents": [
            {"type": key, "label": label, "uploaded": key in uploaded_types}
            for key, label in REQUIRED_DOCUMENTS
        ],
    })


@applicant_required
def upload_document(request):
    initial = {}
    if request.GET.get("type") in dict(Document.DOCUMENT_TYPES):
        initial["document_type"] = request.GET["type"]

    form = DocumentForm(request.POST or None, request.FILES or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        document = form.save(commit=False)
        document.applicant = _profile(request)
        document.save()
        messages.success(request, "Document uploaded.")
        return redirect("document_list")
    return _form_page(
        request, form,
        title="Upload a document",
        subtitle="Your CV and National ID are required before you can apply.",
        back="document_list", submit="Upload document", icon="bi-cloud-arrow-up", multipart=True,
    )


@applicant_required
@require_POST
def delete_document(request, id):
    get_object_or_404(Document, id=id, applicant=_profile(request)).delete()
    messages.success(request, "Document deleted.")
    return redirect("document_list")


# ================= REFEREES ================= #

@applicant_required
def referee_list(request):
    profile = _profile(request)
    return render(request, "applicants/referee_list.html", {
        "referees": Referee.objects.filter(applicant=profile),
    })


def _referee_form(request, instance=None):
    form = RefereeForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        referee = form.save(commit=False)
        referee.applicant = _profile(request)
        referee.save()
        messages.success(request, "Referee saved.")
        return redirect("referee_list")
    return _form_page(
        request, form,
        title="Edit referee" if instance else "Add referee",
        subtitle="Choose people who know your work well and have agreed to be contacted.",
        back="referee_list", submit="Save referee", icon="bi-person-lines-fill",
    )


@applicant_required
def add_referee(request):
    return _referee_form(request)


@applicant_required
def edit_referee(request, id):
    referee = get_object_or_404(Referee, id=id, applicant=_profile(request))
    return _referee_form(request, referee)


@applicant_required
@require_POST
def delete_referee(request, id):
    get_object_or_404(Referee, id=id, applicant=_profile(request)).delete()
    messages.success(request, "Referee removed.")
    return redirect("referee_list")


# ================= CERTIFICATIONS ================= #

@applicant_required
def certification_list(request):
    profile = _profile(request)
    return render(request, "applicants/certification_list.html", {
        "certifications": Certification.objects.filter(applicant=profile).order_by("-year_completed"),
    })


def _certification_form(request, instance=None):
    form = CertificationForm(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        cert = form.save(commit=False)
        cert.applicant = _profile(request)
        cert.save()
        messages.success(request, "Certification saved.")
        return redirect("certification_list")
    return _form_page(
        request, form,
        title="Edit certification" if instance else "Add certification",
        subtitle="Professional certificates, short courses and licences.",
        back="certification_list", submit="Save certification", icon="bi-patch-check", multipart=True,
    )


@applicant_required
def add_certification(request):
    return _certification_form(request)


@applicant_required
def edit_certification(request, id):
    cert = get_object_or_404(Certification, id=id, applicant=_profile(request))
    return _certification_form(request, cert)


@applicant_required
@require_POST
def delete_certification(request, id):
    get_object_or_404(Certification, id=id, applicant=_profile(request)).delete()
    messages.success(request, "Certification deleted.")
    return redirect("certification_list")


# ================= OFFER LETTER ================= #

@applicant_required
def my_offer_letter(request):

    applications = Application.objects.filter(applicant=_profile(request)).select_related("job__department")

    # A specific offer (?application=<id>), scoped to the signed-in applicant.
    requested = request.GET.get("application", "")
    if requested.isdigit():
        application = get_object_or_404(applications, id=requested)
    else:
        # Otherwise: an offer still awaiting a response, then the latest offer,
        # then a selected application whose letter is still being prepared.
        with_offer = applications.filter(offer_letter__isnull=False)
        application = (
            with_offer.filter(offer_letter__status="Pending").order_by("-offer_letter__issued_at").first()
            or with_offer.order_by("-offer_letter__issued_at").first()
            or applications.filter(status=Application.Status.SELECTED).order_by("-applied_at").first()
        )

    other_offers = (
        applications.filter(offer_letter__isnull=False)
        .exclude(id=application.id if application else None)
        .order_by("-offer_letter__issued_at")
    )

    return render(request, "applicants/offer_letter.html", {
        "application": application,
        "other_offers": other_offers,
    })


# ================= PROTECTED FILE DOWNLOADS ================= #

def _serve_file(request, owner_profile, field_file):
    """Return the file only to its owner or to HR staff."""
    if not (request.user.is_staff or owner_profile.user_id == request.user.id):
        raise PermissionDenied
    if not field_file:
        raise Http404
    try:
        handle = field_file.open("rb")
    except FileNotFoundError:
        raise Http404
    return FileResponse(handle, filename=os.path.basename(field_file.name))


@login_required
def serve_cv(request, profile_id):
    profile = get_object_or_404(ApplicantProfile, id=profile_id)
    return _serve_file(request, profile, profile.cv)


@login_required
def serve_document(request, id):
    document = get_object_or_404(Document.objects.select_related("applicant"), id=id)
    return _serve_file(request, document.applicant, document.file)


@login_required
def serve_certificate(request, id):
    cert = get_object_or_404(Certification.objects.select_related("applicant"), id=id)
    return _serve_file(request, cert.applicant, cert.certificate_file)
