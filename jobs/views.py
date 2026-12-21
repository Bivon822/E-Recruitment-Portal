from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.urls import reverse
from django.utils import timezone
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.views.decorators.http import require_POST

from accounts.decorators import hr_required, manager_required, superuser_required
from accounts.permissions import department_ids, scope_departments, scope_jobs
from applications.models import Application
from applicants.models import ApplicantProfile

from .models import Job, Department
from .forms import JobForm, DepartmentForm
from django.utils.timezone import localdate


# ================= PUBLIC ================= #

def open_jobs():
    """Jobs that are active and whose deadline has not passed."""
    return Job.objects.filter(
        status=Job.Status.PUBLISHED, is_active=True, application_deadline__gte=localdate()
    ).select_related("department")


def home(request):
    jobs = open_jobs().order_by('-posted_at')[:6]
    return render(request, "home.html", {"jobs": jobs})



def _page_base(request):
    """Signed-in applicants get the app shell; visitors and HR get the public layout."""
    if request.user.is_authenticated and not request.user.is_staff:
        return "applicants/base_applicant.html"
    return "jobs/public_base.html"


def _applicant_profile(request):
    if request.user.is_authenticated and not request.user.is_staff:
        profile, _ = ApplicantProfile.objects.get_or_create(user=request.user)
        return profile
    return None


def job_list(request):

    jobs = open_jobs()

    query = request.GET.get("q", "").strip()
    department = request.GET.get("department", "")
    employment_type = request.GET.get("type", "")
    location = request.GET.get("location", "").strip()
    sort = request.GET.get("sort", "newest")

    if query:
        jobs = jobs.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(requirements__icontains=query)
            | Q(reference_number__icontains=query)
            | Q(category__icontains=query)
        )
    if department.isdigit():
        jobs = jobs.filter(department_id=department)
    if employment_type in dict(Job.EMPLOYMENT_TYPES):
        jobs = jobs.filter(employment_type=employment_type)
    if location:
        jobs = jobs.filter(location__icontains=location)

    jobs = jobs.order_by("application_deadline", "-posted_at") if sort == "closing" else jobs.order_by("-posted_at")

    page_obj = Paginator(jobs, 9).get_page(request.GET.get("page"))

    profile = _applicant_profile(request)
    applied = {}
    if profile:
        applied = dict(
            Application.objects.filter(applicant=profile).values_list("job_id", "id")
        )

    # Mark jobs the applicant already applied to (used by the job cards).
    for job in page_obj:
        job.applied_id = applied.get(job.id)

    params = request.GET.copy()
    params.pop("page", None)

    return render(request, "jobs/job_list.html", {
        "base_template": _page_base(request),
        "page_obj": page_obj,
        "departments": Department.objects.filter(jobs__in=open_jobs()).distinct().order_by("name"),
        "employment_types": Job.EMPLOYMENT_TYPES,
        "filters": {
            "q": query,
            "department": department,
            "type": employment_type,
            "location": location,
            "sort": sort,
        },
        "has_filters": bool(query or department or employment_type or location),
        "filter_querystring": params.urlencode(),
    })


def job_detail(request, job_id):
    from applicants.utils import profile_summary

    job = get_object_or_404(Job.objects.select_related("department"), id=job_id)
    profile = _applicant_profile(request)

    application = None
    if profile:
        application = Application.objects.filter(applicant=profile, job=job).first()

    # Closed jobs stay visible to HR and to people who already applied,
    # but are hidden from everyone else. Unpublished jobs are HR-only.
    if not (job.is_open or application or request.user.is_staff):
        raise Http404
    if not job.is_published and not request.user.is_staff:
        raise Http404

    return render(request, "jobs/job_detail.html", {
        "base_template": _page_base(request),
        "job": job,
        "is_open": job.is_open,
        "application": application,
        "already_applied": application is not None,
        "summary": profile_summary(profile) if profile else None,
        "sources": Application.Source.choices,
        "similar_jobs": open_jobs().filter(department=job.department).exclude(id=job.id).order_by("-posted_at")[:3],
    })


# ================= HR JOBS ================= #

JOB_STATUS_TABS = (
    ("open", "Open"), ("closed", "Closed"), ("pending", "Awaiting approval"), ("draft", "Drafts"), ("all", "All"),
)


def _notify(users, message, link):
    from applications.models import Notification

    Notification.objects.bulk_create([Notification(user=u, message=message, link=link) for u in users if u])


def _approvers():
    from django.contrib.auth import get_user_model

    return get_user_model().objects.filter(is_superuser=True, is_active=True)


@manager_required
def hr_job_list(request):
    today = localdate()
    query = request.GET.get("q", "").strip()
    state = request.GET.get("state", "open")

    jobs = (
        scope_jobs(request.user, Job.objects.select_related("department", "created_by"))
        .annotate(
            total_applications=Count("application", distinct=True),
            new_applications=Count("application", filter=Q(application__status="submitted"), distinct=True),
        )
        .order_by("-posted_at")
    )
    if query:
        jobs = jobs.filter(
            Q(title__icontains=query) | Q(location__icontains=query)
            | Q(department__name__icontains=query) | Q(reference_number__icontains=query)
        )

    published = Q(status=Job.Status.PUBLISHED)
    is_open = published & Q(is_active=True, application_deadline__gte=today)
    filters = {
        "open": is_open,
        "closed": published & ~Q(is_active=True, application_deadline__gte=today),
        "pending": Q(status=Job.Status.PENDING),
        "draft": Q(status=Job.Status.DRAFT),
        "all": Q(),
    }
    if state not in filters:
        state = "open"
    counts = {key: jobs.filter(f).count() for key, f in filters.items()}
    jobs = jobs.filter(filters[state])

    params = request.GET.copy()
    params.pop("page", None)

    return render(request, "jobs/hr_job_list.html", {
        "page_obj": Paginator(jobs, 10).get_page(request.GET.get("page")),
        "query": query,
        "state": state,
        "tabs": [(key, label, counts[key]) for key, label in JOB_STATUS_TABS],
        "filter_querystring": params.urlencode(),
    })


def _save_job(request, form, job_before=None):
    """Save the job according to the button pressed: draft, submit for approval, or publish."""
    action = request.POST.get("action", "draft")
    job = form.save(commit=False)
    is_admin = request.user.is_superuser
    if action == "publish" and not is_admin:
        # Only administrators publish; for HR officers this means "send for approval".
        action = "submit"
    was_published = job_before is not None and job_before.status == Job.Status.PUBLISHED

    if job.created_by_id is None:
        job.created_by = request.user

    if action == "publish" and is_admin:
        job.status = Job.Status.PUBLISHED
        job.reviewed_by = request.user
        job.reviewed_at = timezone.now()
        job.review_comment = ""
        note = f"'{job.title}' is published on the careers site."
    elif was_published:
        # Edits to a live job by an HR officer keep it live.
        note = f"'{job.title}' has been updated."
    elif action == "submit":
        job.status = Job.Status.PENDING
        note = f"'{job.title}' was submitted for approval."
    else:
        job.status = Job.Status.DRAFT
        note = f"'{job.title}' was saved as a draft."
    job.save()

    if job.status == Job.Status.PENDING and action == "submit":
        _notify([u for u in _approvers() if u != request.user],
                f"{request.user.display_name} submitted '{job.title}' for approval.",
                reverse("hr_edit_job", args=[job.id]))
    messages.success(request, note)
    return job


@manager_required
def hr_add_job(request):
    form = JobForm(request.POST or None, user=request.user, initial={"posted_by": request.user.display_name})
    if request.method == "POST" and form.is_valid():
        _save_job(request, form)
        return redirect("hr_job_list")
    return render(request, "jobs/hr_add_job.html", {"form": form, "job": None})


def _hr_job(request, id):
    return get_object_or_404(scope_jobs(request.user, Job.objects.select_related("created_by", "reviewed_by")), id=id)


@manager_required
def hr_edit_job(request, id):
    job = _hr_job(request, id)
    before = Job.objects.get(id=job.id)
    form = JobForm(request.POST or None, instance=job, user=request.user)
    if request.method == "POST" and form.is_valid():
        _save_job(request, form, job_before=before)
        return redirect("hr_job_list")
    return render(request, "jobs/hr_add_job.html", {"form": form, "job": job})


@superuser_required
@require_POST
def hr_review_job(request, id):
    """Administrators approve a submitted job, or send it back with a comment."""
    job = get_object_or_404(Job, id=id)
    if job.status != Job.Status.PENDING:
        messages.error(request, "Only jobs awaiting approval can be reviewed.")
        return redirect("hr_edit_job", id=job.id)
    action = request.POST.get("action")
    comment = request.POST.get("comment", "").strip()[:2000]
    link = reverse("hr_edit_job", args=[job.id])

    if action == "approve":
        job.status = Job.Status.PUBLISHED
        job.review_comment = comment
        message = f"'{job.title}' was approved and is now live on the careers site."
    elif action == "send_back":
        if not comment:
            messages.error(request, "Add a comment explaining what needs to change.")
            return redirect("hr_edit_job", id=job.id)
        job.status = Job.Status.DRAFT
        job.review_comment = comment
        message = f"'{job.title}' was sent back for changes: {comment}"
    else:
        messages.error(request, "Unknown action.")
        return redirect("hr_edit_job", id=job.id)

    job.reviewed_by = request.user
    job.reviewed_at = timezone.now()
    job.save(update_fields=["status", "review_comment", "reviewed_by", "reviewed_at"])
    if job.created_by and job.created_by != request.user:
        _notify([job.created_by], message, link)
    messages.success(request, "Job approved and published." if action == "approve" else "Job sent back to the author.")
    return redirect(f"{reverse('hr_job_list')}?state={'open' if action == 'approve' else 'draft'}")


@manager_required
@require_POST
def hr_toggle_job(request, id):
    """Close a published job to new applications, or reopen it."""
    job = _hr_job(request, id)
    if not job.is_published:
        messages.error(request, "Only published jobs can be opened or closed.")
        return redirect("hr_job_list")
    job.is_active = not job.is_active
    job.save(update_fields=["is_active"])
    if job.is_active and job.application_deadline < localdate():
        messages.warning(request, f"'{job.title}' is active again, but its deadline has passed. "
                                  "Edit the job to extend the deadline.")
    else:
        messages.success(request, f"'{job.title}' is now {'open' if job.is_active else 'closed'} for applications.")
    next_url = request.POST.get("next", "")
    if next_url.startswith("/") and not next_url.startswith("//"):
        return redirect(next_url)
    return redirect("hr_job_list")


@manager_required
def hr_delete_job(request, id):
    job = _hr_job(request, id)
    application_count = Application.objects.filter(job=job).count()

    if request.method == "POST":
        # Deleting a job would delete every application for it, so only allow
        # it while nobody has applied. Otherwise HR should close the job.
        if application_count:
            messages.error(request, "This job has applications and can't be deleted. Close it instead.")
            return redirect("hr_job_list")
        job.delete()
        messages.success(request, "Job deleted.")
        return redirect("hr_job_list")

    return render(request, "jobs/hr_delete_job.html", {"job": job, "application_count": application_count})


# ================= HR DEPARTMENTS ================= #

def _can_manage_departments(user):
    """Only staff with access to every department may add, rename or delete departments."""
    return department_ids(user) is None


@manager_required
def hr_department_list(request):
    departments = (
        scope_departments(request.user, Department.objects.all())
        .annotate(
            job_count=Count("jobs", distinct=True),
            open_jobs=Count("jobs", filter=Q(jobs__status=Job.Status.PUBLISHED, jobs__is_active=True,
                                             jobs__application_deadline__gte=localdate()), distinct=True),
        )
        .order_by("name")
    )
    return render(request, "jobs/hr_department_list.html", {
        "departments": Paginator(departments, 12).get_page(request.GET.get("page")),
        "can_manage_departments": _can_manage_departments(request.user),
    })


def _department_form(request, instance=None):
    if not _can_manage_departments(request.user):
        raise PermissionDenied
    form = DepartmentForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        department = form.save()
        messages.success(request, f"Department '{department.name}' saved.")
        return redirect("hr_department_list")
    return render(request, "jobs/hr_add_department.html", {"form": form, "department": instance})


@manager_required
def hr_add_department(request):
    return _department_form(request)


@manager_required
def hr_edit_department(request, id):
    return _department_form(request, get_object_or_404(Department, id=id))


@manager_required
def hr_delete_department(request, id):
    if not _can_manage_departments(request.user):
        raise PermissionDenied
    department = get_object_or_404(Department, id=id)
    job_count = department.jobs.count()

    if request.method == "POST":
        # Deleting a department would delete its jobs and their applications.
        if job_count:
            messages.error(request, "This department still has jobs. Move or delete them first.")
            return redirect("hr_department_list")
        department.delete()
        messages.success(request, "Department deleted.")
        return redirect("hr_department_list")

    return render(request, "jobs/hr_delete_department.html", {"department": department, "job_count": job_count})
