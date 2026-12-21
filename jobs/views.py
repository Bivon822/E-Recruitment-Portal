from django.http import Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q

from accounts.decorators import hr_required
from applications.models import Application
from applicants.models import ApplicantProfile

from .models import Job, Department
from .forms import JobForm, DepartmentForm
from django.utils.timezone import localdate


# ================= PUBLIC ================= #

def open_jobs():
    """Jobs that are active and whose deadline has not passed."""
    return Job.objects.filter(
        is_active=True, application_deadline__gte=localdate()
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
    # but are hidden from everyone else.
    if not (job.is_open or application or request.user.is_staff):
        raise Http404

    return render(request, "jobs/job_detail.html", {
        "base_template": _page_base(request),
        "job": job,
        "is_open": job.is_open,
        "application": application,
        "already_applied": application is not None,
        "summary": profile_summary(profile) if profile else None,
        "similar_jobs": open_jobs().filter(department=job.department).exclude(id=job.id).order_by("-posted_at")[:3],
    })


# ================= HR JOBS ================= #


@hr_required
def hr_job_list(request):

    query = request.GET.get("q", "")

    jobs_list = Job.objects.all().order_by("-posted_at")

    if query:
        jobs_list = jobs_list.filter(
            Q(title__icontains=query) |
            Q(location__icontains=query) |
            Q(department__name__icontains=query)
        )

    paginator = Paginator(jobs_list, 5)

    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    return render(request, "jobs/hr_job_list.html", {
        "page_obj": page_obj,
        "query": query
    })


@hr_required
def hr_add_job(request):
    if request.method == "POST":
        form = JobForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Job has been successfully created.")
            return redirect("hr_job_list")
    else:
        form = JobForm()

    return render(request, "jobs/hr_add_job.html", {"form": form})


@hr_required
def hr_edit_job(request, id):
    job = get_object_or_404(Job, id=id)

    if request.method == "POST":
        form = JobForm(request.POST, instance=job)
        if form.is_valid():
            form.save()
            messages.success(request, "Job has been successfully updated.")
            return redirect("hr_job_list")
    else:
        form = JobForm(instance=job)

    return render(request, "jobs/hr_add_job.html", {"form": form, "job": job})


@hr_required
def hr_delete_job(request, id):
    job = get_object_or_404(Job, id=id)

    if request.method == "POST":
        job.delete()
        messages.success(request, "Job deleted successfully.")
        return redirect("hr_job_list")

    return render(request, "jobs/hr_delete_job.html", {"job": job})


# ================= HR DEPARTMENTS ================= #

@hr_required
def hr_department_list(request):
    departments_list = Department.objects.all().order_by("-id")

    paginator = Paginator(departments_list, 5)
    page = request.GET.get('page')
    departments = paginator.get_page(page)

    return render(request, "jobs/hr_department_list.html", {
        "departments": departments
    })


@hr_required
def hr_add_department(request):
    if request.method == "POST":
        form = DepartmentForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Department added successfully.")
            return redirect("hr_department_list")
    else:
        form = DepartmentForm()

    return render(request, "jobs/hr_add_department.html", {"form": form})


# EDIT DEPARTMENT
@hr_required
def hr_edit_department(request, id):
    department = get_object_or_404(Department, id=id)

    if request.method == "POST":
        form = DepartmentForm(request.POST, instance=department)
        if form.is_valid():
            form.save()
            messages.success(request, "Department updated successfully.")
            return redirect("hr_department_list")
    else:
        form = DepartmentForm(instance=department)

    return render(request, "jobs/hr_add_department.html", {"form": form})


#  DELETE DEPARTMENT 
@hr_required
def hr_delete_department(request, id):
    department = get_object_or_404(Department, id=id)

    if request.method == "POST":
        department.delete()
        messages.success(request, "Department deleted successfully.")
        return redirect("hr_department_list")

    return render(request, "jobs/hr_delete_department.html", {
        "department": department
    })
