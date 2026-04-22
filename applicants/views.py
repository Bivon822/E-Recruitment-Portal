from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from .models import ApplicantProfile
from .forms import ApplicantProfileForm
from applications.models import Application
from .models import Education
from .forms import EducationForm
from django.contrib import messages
from .models import Experience
from .forms import ExperienceForm, RefereeForm
from .models import Document, Certification, Referee
from .forms import DocumentForm, CertificationForm
from .utils import get_profile_status




def is_profile_complete(profile):

    # Basic profile fields
    if not all([
        profile.id_number,
        profile.date_of_birth,
        profile.gender,
        profile.county,
        profile.address,
        profile.cv
    ]):
        return False

    # Education
    if not profile.educations.exists():
        return False

    # Experience
    if not profile.experiences.exists():
        return False

    # Certifications
    if not profile.certifications.exists():
        return False

    # Documents
    if not profile.documents.exists():
        return False

    # Referees
    if not profile.referees.exists():
        return False

    return True



@login_required
def applicant_dashboard(request):

    profile, created = ApplicantProfile.objects.get_or_create(user=request.user)

    applications = Application.objects.filter(applicant=profile)

    total_applications = applications.count()

    # -------- Profile Completion Logic --------

    total_sections = 6
    completed_sections = 0

    # Basic profile fields
    fields = [
        profile.id_number,
        profile.date_of_birth,
        profile.gender,
        profile.county,
        profile.address,
        profile.cv
    ]

    if all(fields):
        completed_sections += 1

    # Education
    if Education.objects.filter(applicant=profile).exists():
        completed_sections += 1

    # Experience
    if Experience.objects.filter(applicant=profile).exists():
        completed_sections += 1

    # Certifications
    if Certification.objects.filter(applicant=profile).exists():
        completed_sections += 1

    # Documents
    if Document.objects.filter(applicant=profile).exists():
        completed_sections += 1

    # Referees
    if Referee.objects.filter(applicant=profile).exists():
        completed_sections += 1

    profile_percentage = int((completed_sections / total_sections) * 100)

    context = {
        "profile": profile,
        "applications": applications,
        "total_applications": total_applications,
        "profile_percentage": profile_percentage
    }

    return render(request, "applicants/dashboard.html", context)



@login_required
def profile_detail(request):
    profile = get_object_or_404(ApplicantProfile, user=request.user)

    status = get_profile_status(profile)

    return render(request, "applicants/profile_detail.html", {
        "profile": profile,
        "status": status
    })



@login_required
def edit_profile(request):

    profile, created = ApplicantProfile.objects.get_or_create(
        user=request.user
    )

    if request.method == "POST":

        form = ApplicantProfileForm(
            request.POST,
            request.FILES,
            instance=profile
        )

        if form.is_valid():

            form.save()

            

            return redirect("applicant_dashboard")

    else:

        form = ApplicantProfileForm(instance=profile)

    return render(
        request,
        "applicants/edit_profile.html",
        {"form": form}
    )


@login_required
def education_list(request):

    # get the applicant profile
    profile = get_object_or_404(ApplicantProfile, user=request.user)

    # fetch education records for that applicant
    educations = Education.objects.filter(applicant=profile).order_by('-start_year')

    context = {
        "educations": educations
    }

    return render(request, "applicants/education_list.html", context)

@login_required
def add_education(request):

    profile = get_object_or_404(ApplicantProfile, user=request.user)

    if request.method == "POST":

        form = EducationForm(request.POST)

        if form.is_valid():

            education = form.save(commit=False)
            education.applicant = profile
            education.save()

            messages.success(request, "Education record added successfully.")

            return redirect("education_list")

    else:
        form = EducationForm()

    return render(
        request,
        "applicants/add_education.html",
        {"form": form}
    )


@login_required
def delete_education(request, id):

    profile = get_object_or_404(ApplicantProfile, user=request.user)

    education = get_object_or_404(
        Education,
        id=id,
        applicant=profile
    )

    education.delete()
    messages.warning(request, "Education record deleted successfully.")
    return redirect("education_list")


@login_required
def edit_education(request, id):

    profile = get_object_or_404(ApplicantProfile, user=request.user)

    education = get_object_or_404(
        Education,
        id=id,
        applicant=profile
    )

    if request.method == "POST":

        form = EducationForm(request.POST, instance=education)

        if form.is_valid():
            form.save()
            messages.success(request, "Education record updated successfully.")
            return redirect("education_list")

    else:
        form = EducationForm(instance=education)

    return render(
        request,
        "applicants/edit_education.html",
        {"form": form}
    )




@login_required
def experience_list(request):

    profile = get_object_or_404(ApplicantProfile, user=request.user)

    experiences = Experience.objects.filter(
        applicant=profile
    ).order_by("-start_date")

    return render(
        request,
        "applicants/experience_list.html",
        {"experiences": experiences}
    )


@login_required
def add_experience(request):

    profile = get_object_or_404(ApplicantProfile, user=request.user)

    if request.method == "POST":

        form = ExperienceForm(request.POST)

        if form.is_valid():

            experience = form.save(commit=False)
            experience.applicant = profile
            experience.save()

            messages.success(request, "Work experience added successfully.")

            return redirect("experience_list")

    else:
        form = ExperienceForm()

    return render(
        request,
        "applicants/add_experience.html",
        {"form": form}
    )


@login_required
def edit_experience(request, id):

    profile = get_object_or_404(ApplicantProfile, user=request.user)

    experience = get_object_or_404(
        Experience,
        id=id,
        applicant=profile
    )

    if request.method == "POST":

        form = ExperienceForm(request.POST, instance=experience)

        if form.is_valid():

            form.save()

            messages.success(request, "Experience updated successfully.")

            return redirect("experience_list")

    else:
        form = ExperienceForm(instance=experience)

    return render(
        request,
        "applicants/edit_experience.html",
        {"form": form}
    )


@login_required
def delete_experience(request, id):

    profile = get_object_or_404(ApplicantProfile, user=request.user)

    experience = get_object_or_404(
        Experience,
        id=id,
        applicant=profile
    )

    experience.delete()

    messages.warning(request, "Experience removed.")

    return redirect("experience_list")



@login_required
def document_list(request):

    profile = get_object_or_404(ApplicantProfile, user=request.user)

    documents = Document.objects.filter(applicant=profile)

    return render(
        request,
        "applicants/document_list.html",
        {"documents": documents}
    )


@login_required
def upload_document(request):

    profile = get_object_or_404(ApplicantProfile, user=request.user)

    if request.method == "POST":

        form = DocumentForm(request.POST, request.FILES)

        if form.is_valid():

            document = form.save(commit=False)
            document.applicant = profile
            document.save()

            messages.success(request, "Document uploaded successfully.")

            return redirect("document_list")

    else:
        form = DocumentForm()

    return render(
        request,
        "applicants/upload_document.html",
        {"form": form}
    )


@login_required
def delete_document(request, id):

    profile = get_object_or_404(ApplicantProfile, user=request.user)

    document = get_object_or_404(
        Document,
        id=id,
        applicant=profile
    )

    document.delete()

    messages.warning(request, "Document deleted.")

    return redirect("document_list")



@login_required
def referee_list(request):
    profile = get_object_or_404(ApplicantProfile, user=request.user)
    referees = Referee.objects.filter(applicant=profile)
    return render(request, "applicants/referee_list.html", {"referees": referees})


@login_required
def add_referee(request):
    profile = get_object_or_404(ApplicantProfile, user=request.user)

    if request.method == "POST":
        form = RefereeForm(request.POST)
        if form.is_valid():
            referee = form.save(commit=False)
            referee.applicant = profile
            referee.save()
            messages.success(request, "Referee added successfully.")
            return redirect("referee_list")
    else:
        form = RefereeForm()

    return render(request, "applicants/add_referee.html", {"form": form})


@login_required
def edit_referee(request, id):
    profile = get_object_or_404(ApplicantProfile, user=request.user)
    referee = get_object_or_404(Referee, id=id, applicant=profile)

    if request.method == "POST":
        form = RefereeForm(request.POST, instance=referee)
        if form.is_valid():
            form.save()
            messages.success(request, "Referee updated successfully.")
            return redirect("referee_list")
    else:
        form = RefereeForm(instance=referee)

    return render(request, "applicants/add_referee.html", {"form": form})


@login_required
def delete_referee(request, id):
    profile = get_object_or_404(ApplicantProfile, user=request.user)
    referee = get_object_or_404(Referee, id=id, applicant=profile)
    referee.delete()
    messages.warning(request, "Referee deleted successfully.")
    return redirect("referee_list")




@login_required
def certification_list(request):
    profile = get_object_or_404(ApplicantProfile, user=request.user)
    certifications = Certification.objects.filter(applicant=profile)
    return render(request, "applicants/certification_list.html", {"certifications": certifications})


@login_required
def add_certification(request):
    profile = get_object_or_404(ApplicantProfile, user=request.user)
    if request.method == "POST":
        form = CertificationForm(request.POST, request.FILES)
        if form.is_valid():
            cert = form.save(commit=False)
            cert.applicant = profile
            cert.save()
            messages.success(request, "Certification added successfully.")
            return redirect("certification_list")
    else:
        form = CertificationForm()
    return render(request, "applicants/add_certification.html", {"form": form})


@login_required
def edit_certification(request, id):
    profile = get_object_or_404(ApplicantProfile, user=request.user)
    cert = get_object_or_404(Certification, id=id, applicant=profile)
    if request.method == "POST":
        form = CertificationForm(request.POST, request.FILES, instance=cert)
        if form.is_valid():
            form.save()
            messages.success(request, "Certification updated successfully.")
            return redirect("certification_list")
    else:
        form = CertificationForm(instance=cert)
    return render(request, "applicants/add_certification.html", {"form": form})


@login_required
def delete_certification(request, id):
    profile = get_object_or_404(ApplicantProfile, user=request.user)
    cert = get_object_or_404(Certification, id=id, applicant=profile)
    cert.delete()
    messages.warning(request, "Certification deleted successfully.")
    return redirect("certification_list")


@login_required
def my_offer_letter(request):

    profile = get_object_or_404(ApplicantProfile, user=request.user)

    application = Application.objects.filter(
        applicant=profile,
        status="selected"
    ).first()

    return render(request, "applicants/offer_letter.html", {
        "application": application
    })

