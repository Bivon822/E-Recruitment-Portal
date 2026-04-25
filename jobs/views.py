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
from applications.models import Notification


# ================= PUBLIC ================= #

def home(request):
    jobs = Job.objects.filter(is_active=True).order_by('-posted_at')[:6]
    return render(request, "home.html", {"jobs": jobs})



def job_list(request):

    jobs_list = Job.objects.filter(is_active=True).order_by('-posted_at')

    paginator = Paginator(jobs_list, 6)

    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    if request.user.is_authenticated:
        return render(request, "jobs/job_list.html", {
            "page_obj": page_obj
        })
    else:
        return render(request, "jobs/job_list_public.html", {
            "page_obj": page_obj
        })


def job_detail(request, job_id):
    job = get_object_or_404(Job, id=job_id)
    already_applied = False

    if request.user.is_authenticated:
        try:
            profile = ApplicantProfile.objects.get(user=request.user)
            already_applied = Application.objects.filter(
                applicant=profile,
                job=job
            ).exists()
        except ApplicantProfile.DoesNotExist:
            pass

        return render(request, "jobs/job_detail.html", {
            "job": job,
            "already_applied": already_applied
        })

    return render(request, "jobs/job_detail_public.html", {"job": job})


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

    return render(request, "jobs/hr_add_job.html", {"form": form})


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

@hr_required
def hr_dashboard(request):

    notifications = Notification.objects.filter(
        user=request.user
    ).order_by('-applied_at ')[:5]

    unread_count = Notification.objects.filter(
        user=request.user,
        is_read=False
    ).count()

    return render(request, "jobs/hr_dashboard.html", {
        "notifications": notifications,
        "unread_count": unread_count
    })
    