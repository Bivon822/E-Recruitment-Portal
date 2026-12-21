import datetime
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.timezone import localdate

from applicants.models import (
    ApplicantProfile,
    Certification,
    Document,
    Education,
    Experience,
    Referee,
)
from departments.models import Department
from jobs.models import Job
from jobs.views import open_jobs

from .models import (Application, ApplicationNote, EmailTemplate, Interview, InterviewFeedback,
                     Notification, OfferLetter, StatusChange)

User = get_user_model()

PDF_BYTES = b"%PDF-1.4\n%test\n"

MEDIA_ROOT = tempfile.mkdtemp()


def make_applicant(username):
    user = User.objects.create_user(username, f"{username}@example.com", "x", role="applicant")
    profile = ApplicantProfile.objects.get(user=user)
    return user, profile


def complete_profile(profile):
    profile.id_number = "12345678"
    profile.date_of_birth = datetime.date(1995, 1, 1)
    profile.gender = "female"
    profile.county = "Nairobi"
    profile.address = "Somewhere"
    profile.save()
    Education.objects.create(applicant=profile, institution="UoN", course="CS",
                             qualification="BSc", start_year=2013, end_year=2017)
    Experience.objects.create(applicant=profile, company_name="Acme", job_title="Dev",
                              responsibilities="Code", start_date=datetime.date(2018, 1, 1),
                              currently_working=True)
    Certification.objects.create(applicant=profile, course_name="Cert", institution="X",
                                 year_completed=2020)
    Referee.objects.create(applicant=profile, name="Ref", organization="Org", position="Boss",
                           email="ref@example.com", phone_number="1", relationship="Manager")
    for doc_type in ("cv", "id"):
        Document.objects.create(applicant=profile, document_type=doc_type,
                                file=SimpleUploadedFile(f"{doc_type}.pdf", PDF_BYTES))


@override_settings(MEDIA_ROOT=MEDIA_ROOT)
class BaseTestCase(TestCase):

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_ROOT, ignore_errors=True)

    def setUp(self):
        self.hr = User.objects.create_user("hr", "hr@example.com", "x", is_staff=True, role="hr")
        self.user, self.profile = make_applicant("alice")
        self.other_user, self.other_profile = make_applicant("mallory")
        self.department = Department.objects.create(name="Research")
        self.job = Job.objects.create(
            reference_number="REF-1", title="Data Analyst", department=self.department,
            location="Nairobi", vacancies=1, description="Analyse data",
            application_deadline=localdate() + datetime.timedelta(days=10),
        )


class HRAccessTests(BaseTestCase):

    def test_applicants_cannot_open_hr_pages(self):
        application = Application.objects.create(applicant=self.profile, job=self.job)
        self.client.force_login(self.user)
        for url in [
            reverse("hr_dashboard"),
            reverse("hr_applicant_list"),
            reverse("applicant_detail", args=[application.id]),
            reverse("export_applicant_pdf", args=[application.id]),
            reverse("hr_job_list"),
            reverse("interview_events"),
        ]:
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_hr_pages_render(self):
        application = Application.objects.create(applicant=self.profile, job=self.job)
        self.client.force_login(self.hr)
        for url in [
            reverse("hr_dashboard"),
            reverse("hr_applicant_list") + "?status=submitted&q=ali&page=1",
            reverse("applicant_detail", args=[application.id]),
            reverse("interview_calendar"),
            reverse("hr_job_list"),
            reverse("hr_department_list"),
            reverse("hr_add_job"),
            reverse("hr_edit_job", args=[self.job.id]),
            reverse("schedule_interview", args=[application.id]),
            reverse("job_detail", args=[self.job.id]),
        ]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        pdf = self.client.get(reverse("export_applicant_pdf", args=[application.id]))
        self.assertEqual(pdf["Content-Type"], "application/pdf")


class JobDetailTests(BaseTestCase):

    def test_job_detail_shows_apply_form_or_closed(self):
        url = reverse("job_detail", args=[self.job.id])
        self.assertEqual(self.client.get(url).status_code, 200)  # public

        self.client.force_login(self.user)
        apply_action = 'action="%s"' % reverse("apply_job", args=[self.job.id])

        # Incomplete profile: the missing sections are listed and there's no apply form.
        response = self.client.get(url)
        self.assertContains(response, "Finish your profile to apply")
        self.assertNotContains(response, apply_action)

        complete_profile(self.profile)
        self.assertContains(self.client.get(url), apply_action)

        self.job.is_active = False
        self.job.save()
        self.assertEqual(self.client.get(url).status_code, 404)  # closed, never applied
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 404)

        Application.objects.create(applicant=self.profile, job=self.job)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(url).status_code, 200)  # applicants keep access


class ApplyTests(BaseTestCase):

    def test_apply_requires_post(self):
        complete_profile(self.profile)
        self.client.force_login(self.user)
        response = self.client.get(reverse("apply_job", args=[self.job.id]))
        self.assertEqual(response.status_code, 405)
        self.assertFalse(Application.objects.exists())

    def test_apply_with_complete_profile(self):
        complete_profile(self.profile)
        self.client.force_login(self.user)
        response = self.client.post(reverse("apply_job", args=[self.job.id]))
        application = Application.objects.get()
        self.assertRedirects(response, reverse("application_submitted", args=[application.id]))
        self.assertEqual(application.status, Application.Status.SUBMITTED)
        self.assertTrue(Notification.objects.filter(user=self.hr, application=application).exists())
        self.assertEqual(len(mail.outbox), 1)

        # Second attempt is rejected, not duplicated.
        self.client.post(reverse("apply_job", args=[self.job.id]))
        self.assertEqual(Application.objects.count(), 1)

    def test_cannot_apply_with_incomplete_profile(self):
        self.client.force_login(self.user)
        self.client.post(reverse("apply_job", args=[self.job.id]))
        self.assertFalse(Application.objects.exists())

    def test_cannot_apply_after_deadline(self):
        complete_profile(self.profile)
        self.job.application_deadline = localdate() - datetime.timedelta(days=1)
        self.job.save()
        self.client.force_login(self.user)
        self.client.post(reverse("apply_job", args=[self.job.id]))
        self.assertFalse(Application.objects.exists())


class HRActionTests(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.application = Application.objects.create(applicant=self.profile, job=self.job)

    def test_delete_application_requires_post(self):
        self.client.force_login(self.hr)
        url = reverse("hr_delete_application", args=[self.application.id])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertTrue(Application.objects.exists())
        self.client.post(url)
        self.assertFalse(Application.objects.exists())

    def test_invalid_status_is_rejected(self):
        self.client.force_login(self.hr)
        url = reverse("update_application_status", args=[self.application.id])
        self.client.post(url, {"status": "<script>"})
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.SUBMITTED)

        self.client.post(url, {"status": "shortlisted"})
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.SHORTLISTED)
        self.assertEqual(len(mail.outbox), 1)

    def test_notification_belongs_to_owner(self):
        other_hr = User.objects.create_user("hr2", "hr2@example.com", "x", is_staff=True)
        note = Notification.objects.create(user=other_hr, message="hi", application=self.application)
        self.client.force_login(self.hr)
        self.assertEqual(self.client.get(reverse("open_notification", args=[note.id])).status_code, 404)

        self.client.force_login(other_hr)
        response = self.client.get(reverse("open_notification", args=[note.id]))
        self.assertRedirects(response, reverse("applicant_detail", args=[self.application.id]))

    def test_mark_notifications_read_requires_post_and_safe_redirect(self):
        Notification.objects.create(user=self.hr, message="hi")
        self.client.force_login(self.hr)
        url = reverse("mark_notifications_read")
        self.assertEqual(self.client.get(url).status_code, 405)
        response = self.client.post(url, {"next": "https://evil.example.com/"})
        self.assertRedirects(response, reverse("hr_dashboard"))
        self.assertFalse(Notification.objects.filter(is_read=False).exists())


class OfferLetterTests(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.application = Application.objects.create(
            applicant=self.profile, job=self.job, status=Application.Status.SELECTED
        )

    def test_generate_offer_requires_post_and_is_private(self):
        self.client.force_login(self.hr)
        url = reverse("generate_offer_letter", args=[self.application.id])
        self.assertEqual(self.client.get(url).status_code, 405)

        self.client.post(url)
        offer = OfferLetter.objects.get(application=self.application)
        self.assertRegex(offer.file.name, r"^offer_letters/[0-9a-f]{32}\.pdf$")
        self.assertEqual(len(mail.outbox), 1)

        # Posting again does not create a second offer.
        self.client.post(url)
        self.assertEqual(OfferLetter.objects.count(), 1)

        download = reverse("download_offer_letter", args=[offer.id])

        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(download).status_code, 403)

        self.client.force_login(self.user)
        response = self.client.get(download)
        self.assertEqual(response.status_code, 200)
        response.close()

        self.client.force_login(self.hr)
        response = self.client.get(download)
        self.assertEqual(response.status_code, 200)
        response.close()

    def test_only_owner_can_respond_once(self):
        offer = OfferLetter.objects.create(
            application=self.application,
            file=SimpleUploadedFile("offer.pdf", PDF_BYTES),
        )
        url = reverse("respond_offer", args=[offer.id])

        self.client.force_login(self.other_user)
        self.assertEqual(self.client.post(url, {"action": "accept"}).status_code, 403)

        self.client.force_login(self.user)
        self.client.post(url, {"action": "decline"})
        offer.refresh_from_db()
        self.assertEqual(offer.status, OfferLetter.Status.DECLINED)

        self.client.post(url, {"action": "accept"})
        offer.refresh_from_db()
        self.assertEqual(offer.status, OfferLetter.Status.DECLINED)

        response = self.client.get(reverse("my_offer_letter"))
        self.assertContains(response, "You declined this offer")


class MyApplicationsTests(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.application = Application.objects.create(applicant=self.profile, job=self.job)

    def test_list_and_detail_are_scoped_to_owner(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("my_applications"))
        self.assertContains(response, self.job.title)
        for tab in ("active", "offers", "closed", "bogus"):
            self.assertEqual(self.client.get(reverse("my_applications") + "?tab=" + tab).status_code, 200)

        detail = reverse("my_application_detail", args=[self.application.id])
        self.assertContains(self.client.get(detail), "Application progress")

        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(detail).status_code, 404)

    def test_withdraw(self):
        url = reverse("withdraw_application", args=[self.application.id])

        self.client.force_login(self.other_user)
        self.assertEqual(self.client.post(url).status_code, 404)

        self.client.force_login(self.user)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.WITHDRAWN)
        self.assertTrue(Notification.objects.filter(user=self.hr, application=self.application).exists())

        # A decided application can't be withdrawn.
        self.application.status = Application.Status.SELECTED
        self.application.save()
        self.client.post(url)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.SELECTED)

    def test_status_change_notifies_applicant(self):
        self.client.force_login(self.hr)
        self.client.post(reverse("update_application_status", args=[self.application.id]),
                         {"status": "under_review"})
        note = Notification.objects.get(user=self.user)
        self.assertIn("Under Review", note.message)

        # The applicant opens it and lands on their own application page.
        self.client.force_login(self.user)
        response = self.client.get(reverse("open_notification", args=[note.id]))
        self.assertRedirects(response, reverse("my_application_detail", args=[self.application.id]))

    def test_progress_steps(self):
        steps = self.application.progress_steps
        self.assertEqual([s["state"] for s in steps], ["current", "upcoming", "upcoming", "upcoming", "upcoming"])
        self.application.status = Application.Status.INTERVIEW
        self.assertEqual([s["state"] for s in self.application.progress_steps],
                         ["done", "done", "done", "current", "upcoming"])
        self.application.status = Application.Status.REJECTED
        self.assertEqual([s["state"] for s in self.application.progress_steps], ["done", "closed"])


class JobSearchTests(BaseTestCase):

    def test_filters(self):
        other_dept = Department.objects.create(name="Finance")
        Job.objects.create(
            reference_number="REF-2", title="Accountant", department=other_dept, location="Kisumu",
            vacancies=2, description="Books", employment_type="contract",
            application_deadline=localdate() + datetime.timedelta(days=3),
        )
        url = reverse("job_list")

        def titles(query):
            return [job.title for job in self.client.get(url + query).context["page_obj"]]

        self.assertEqual(sorted(titles("")), ["Accountant", "Data Analyst"])
        self.assertEqual(titles("?q=analyst"), ["Data Analyst"])
        self.assertEqual(titles("?department=%d" % other_dept.id), ["Accountant"])
        self.assertEqual(titles("?type=contract"), ["Accountant"])
        self.assertEqual(titles("?location=kisu"), ["Accountant"])
        self.assertEqual(titles("?sort=closing")[0], "Accountant")

    def test_applied_marker(self):
        Application.objects.create(applicant=self.profile, job=self.job)
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("job_list")), "Applied")


class ShellTests(BaseTestCase):

    def test_staff_are_redirected_from_applicant_pages(self):
        self.client.force_login(self.hr)
        self.assertRedirects(self.client.get(reverse("applicant_dashboard")), reverse("hr_dashboard"))
        self.assertRedirects(self.client.get(reverse("education_list")), reverse("hr_dashboard"))

    def test_password_change(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("password_change")).status_code, 200)
        response = self.client.post(reverse("password_change"), {
            "old_password": "x", "new_password1": "Sturdy-Passw0rd!", "new_password2": "Sturdy-Passw0rd!",
        })
        self.assertRedirects(response, reverse("applicant_dashboard"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Sturdy-Passw0rd!"))

        self.client.force_login(self.hr)
        self.assertEqual(self.client.get(reverse("password_change")).status_code, 200)


class ApplicationSubmittedTests(BaseTestCase):

    XHR = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}

    def test_background_submit_returns_json(self):
        """The progress dialog posts in the background and follows the JSON reply."""
        self.client.force_login(self.user)

        # Incomplete profile: not accepted, sent back to the job page.
        response = self.client.post(reverse("apply_job", args=[self.job.id]), **self.XHR)
        self.assertEqual(response.json(), {"redirect": reverse("job_detail", args=[self.job.id]), "ok": False})
        self.assertFalse(Application.objects.exists())

        complete_profile(self.profile)
        response = self.client.post(reverse("apply_job", args=[self.job.id]), **self.XHR)
        application = Application.objects.get()
        self.assertEqual(response.json(), {
            "redirect": reverse("application_submitted", args=[application.id]), "ok": True,
        })

    def test_confirmation_page(self):
        complete_profile(self.profile)
        self.client.force_login(self.user)
        response = self.client.post(reverse("apply_job", args=[self.job.id]), follow=True)
        application = Application.objects.get()
        self.assertContains(response, "Application submitted!")
        self.assertContains(response, application.reference)
        self.assertRegex(application.reference, r"^APP-\d{4}-\d{5}$")

        # Only the applicant can see it.
        self.client.force_login(self.other_user)
        url = reverse("application_submitted", args=[application.id])
        self.assertEqual(self.client.get(url).status_code, 404)


class NavigationTests(BaseTestCase):

    def test_sidebar_has_four_destinations(self):
        self.client.force_login(self.user)
        html = self.client.get(reverse("applicant_dashboard")).content.decode()
        sidebar = html[html.index('id="appSidebar"'):html.index("</nav>", html.index('id="appSidebar"'))]
        self.assertEqual(sidebar.count('class="app-nav-link'), 4)
        for name in ("applicant_dashboard", "job_list", "my_applications", "profile_detail"):
            self.assertIn('href="%s"' % reverse(name), sidebar)

    def test_profile_pages_have_section_tabs(self):
        self.client.force_login(self.user)
        for name in ("profile_detail", "education_list", "experience_list",
                     "certification_list", "document_list", "referee_list"):
            response = self.client.get(reverse(name))
            self.assertContains(response, 'class="profile-nav"', msg_prefix=name)
            self.assertContains(response, 'aria-current="page"', msg_prefix=name)

    def test_dashboard_shows_pending_offer(self):
        application = Application.objects.create(
            applicant=self.profile, job=self.job, status=Application.Status.SELECTED)
        offer = OfferLetter.objects.create(application=application, file=SimpleUploadedFile("o.pdf", PDF_BYTES))
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("applicant_dashboard")), "You have a job offer for Data Analyst")

        offer.status = OfferLetter.Status.ACCEPTED
        offer.save()
        self.assertNotContains(self.client.get(reverse("applicant_dashboard")), "You have a job offer")

    def test_offer_page_shows_the_requested_offer(self):
        other_job = Job.objects.create(
            reference_number="REF-9", title="Field Officer", department=self.department, location="Kisumu",
            vacancies=1, description="x", application_deadline=localdate() + datetime.timedelta(days=5))
        first = Application.objects.create(applicant=self.profile, job=self.job, status=Application.Status.SELECTED)
        second = Application.objects.create(applicant=self.profile, job=other_job, status=Application.Status.SELECTED)
        for app in (first, second):
            OfferLetter.objects.create(application=app, file=SimpleUploadedFile("o.pdf", PDF_BYTES))

        self.client.force_login(self.user)
        url = reverse("my_offer_letter")
        response = self.client.get(url + "?application=%d" % second.id)
        self.assertEqual(response.context["application"], second)
        self.assertContains(response, "Your other offers")  # the first offer is still reachable

        # Responding returns to the same offer.
        response = self.client.post(reverse("respond_offer", args=[second.offer_letter.id]), {"action": "accept"})
        self.assertRedirects(response, url + "?application=%d" % second.id)

        # Someone else's application id is a 404, not a leak.
        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(url + "?application=%d" % first.id).status_code, 404)


class HRWorkspaceTests(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.application = Application.objects.create(applicant=self.profile, job=self.job)
        self.other_application = Application.objects.create(applicant=self.other_profile, job=self.job)
        self.client.force_login(self.hr)

    def test_hr_pages_render(self):
        for url in [
            reverse("hr_dashboard"),
            reverse("hr_applicant_list") + "?status=submitted&job=%d&q=a" % self.job.id,
            reverse("hr_interviews"), reverse("hr_interviews") + "?when=past",
            reverse("interview_calendar"),
            reverse("hr_job_list") + "?state=closed", reverse("hr_job_list") + "?state=all&q=data",
            reverse("hr_department_list"), reverse("hr_add_department"),
            reverse("hr_add_job"), reverse("password_change"),
        ]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_experience_is_shown_to_hr(self):
        complete_profile(self.profile)  # adds "Dev" at "Acme"
        response = self.client.get(reverse("applicant_detail", args=[self.application.id]))
        self.assertContains(response, "Dev")
        self.assertContains(response, "Acme")

    def test_status_change_is_recorded(self):
        self.client.post(reverse("update_application_status", args=[self.application.id]), {"status": "shortlisted"})
        change = StatusChange.objects.get(application=self.application, to_status="shortlisted")
        self.assertEqual(change.from_status, "submitted")
        self.assertEqual(change.changed_by, self.hr)
        response = self.client.get(reverse("applicant_detail", args=[self.application.id]))
        self.assertContains(response, "Submitted → Shortlisted")

        # The applicant's tracker shows the date the stage was reached.
        self.application.refresh_from_db()
        steps = {step["label"]: step for step in self.application.progress_steps}
        self.assertIsNotNone(steps["Shortlisted"]["date"])

    def test_bulk_update(self):
        response = self.client.post(reverse("hr_bulk_update"), {
            "status": "under_review", "ids": [self.application.id, self.other_application.id],
            "next": reverse("hr_applicant_list"),
        })
        self.assertRedirects(response, reverse("hr_applicant_list"))
        self.assertEqual(Application.objects.filter(status="under_review").count(), 2)
        self.assertEqual(Notification.objects.filter(user__in=[self.user, self.other_user]).count(), 2)

        # Unsafe redirect targets are ignored.
        response = self.client.post(reverse("hr_bulk_update"), {
            "status": "shortlisted", "ids": [self.application.id], "next": "https://evil.example.com/",
        })
        self.assertRedirects(response, reverse("hr_applicant_list"))

        # Applicants can't use it.
        self.client.force_login(self.user)
        response = self.client.post(reverse("hr_bulk_update"), {"status": "selected", "ids": [self.application.id]})
        self.assertEqual(response.status_code, 403)

    def test_csv_export(self):
        self.user.first_name = "=HYPERLINK(evil)"
        self.user.save()
        response = self.client.get(reverse("hr_export_applicants") + "?job=%d" % self.job.id)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        body = response.content.decode("utf-8-sig")
        self.assertIn(self.application.reference, body)
        self.assertIn("'=HYPERLINK(evil)", body)  # formula neutralised

    def test_notes_are_hr_only(self):
        url = reverse("add_application_note", args=[self.application.id])
        self.client.post(url, {"text": "Strong candidate"})
        self.assertEqual(ApplicationNote.objects.get().author, self.hr)
        detail = self.client.get(reverse("applicant_detail", args=[self.application.id]))
        self.assertContains(detail, "Strong candidate")

        self.client.force_login(self.user)
        self.assertEqual(self.client.post(url, {"text": "x"}).status_code, 403)
        mine = self.client.get(reverse("my_application_detail", args=[self.application.id]))
        self.assertNotContains(mine, "Strong candidate")

    def test_job_with_applications_cannot_be_deleted(self):
        url = reverse("hr_delete_job", args=[self.job.id])
        self.assertContains(self.client.get(url), "be deleted")
        self.client.post(url)
        self.assertTrue(Job.objects.filter(id=self.job.id).exists())
        self.assertEqual(Application.objects.count(), 2)

        # Departments with jobs are protected too.
        self.client.post(reverse("hr_delete_department", args=[self.department.id]))
        self.assertTrue(Department.objects.filter(id=self.department.id).exists())

    def test_close_and_reopen_job(self):
        url = reverse("hr_toggle_job", args=[self.job.id])
        self.client.post(url)
        self.job.refresh_from_db()
        self.assertFalse(self.job.is_active)
        self.client.post(url)
        self.job.refresh_from_db()
        self.assertTrue(self.job.is_active)

    def test_offer_response_notifies_hr(self):
        self.application.status = Application.Status.SELECTED
        self.application.save()
        offer = OfferLetter.objects.create(application=self.application, file=SimpleUploadedFile("o.pdf", PDF_BYTES))
        self.client.force_login(self.user)
        self.client.post(reverse("respond_offer", args=[offer.id]), {"action": "accept"})
        self.assertTrue(Notification.objects.filter(user=self.hr, message__icontains="accepted the offer").exists())

    def test_team_management_is_superuser_only(self):
        self.assertEqual(self.client.get(reverse("hr_team")).status_code, 403)

        admin = User.objects.create_superuser("admin", "admin@example.com", "x")
        self.client.force_login(admin)
        self.assertContains(self.client.get(reverse("hr_team")), self.hr.email)

        self.client.post(reverse("hr_toggle_member", args=[self.hr.id]))
        self.hr.refresh_from_db()
        self.assertFalse(self.hr.is_active)

        # Admins can't deactivate themselves.
        self.client.post(reverse("hr_toggle_member", args=[admin.id]))
        admin.refresh_from_db()
        self.assertTrue(admin.is_active)

    def test_interview_calendar_events_link_to_candidate(self):
        Interview.objects.create(application=self.application, interview_date=localdate(),
                                 interview_time=datetime.time(10, 0), location="Room 4")
        events = self.client.get(reverse("interview_events")).json()
        self.assertEqual(events[0]["url"], reverse("applicant_detail", args=[self.application.id]))


class SevenFeaturesTests(BaseTestCase):
    """Scoring, email templates, panels, analytics, approvals, talent pool, roles."""

    def setUp(self):
        super().setUp()
        self.application = Application.objects.create(applicant=self.profile, job=self.job)
        self.admin = User.objects.create_superuser("admin", "admin@example.com", "x")
        self.interviewer = User.objects.create_user("iv", "iv@example.com", "x", is_staff=True, role="interviewer")

    def _interview(self, panel=()):
        interview = Interview.objects.create(application=self.application, interview_date=localdate(),
                                             interview_time=datetime.time(10, 0), location="Room 4")
        interview.panel.set(panel)
        return interview

    # 1. Scoring & feedback ------------------------------------------------
    def test_panel_member_gives_feedback_and_score_is_averaged(self):
        self._interview(panel=[self.interviewer])
        self.client.force_login(self.interviewer)
        url = reverse("interview_feedback", args=[self.application.id])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.post(url, {"technical": 5, "communication": 4, "experience": 4, "culture": 3,
                               "recommendation": "yes", "comments": "Solid"})
        self.client.force_login(self.hr)
        self.client.post(url, {"technical": 3, "communication": 3, "experience": 3, "culture": 3,
                               "recommendation": "no"})
        self.assertEqual(InterviewFeedback.objects.count(), 2)
        self.assertEqual(self.application.feedback_summary["average"], 3.5)  # (4.0 + 3.0) / 2
        self.assertContains(self.client.get(reverse("hr_applicant_list")), "3.5")

        # Editing replaces your own entry rather than adding another.
        self.client.post(url, {"technical": 4, "communication": 4, "experience": 4, "culture": 4,
                               "recommendation": "yes"})
        self.assertEqual(InterviewFeedback.objects.filter(interviewer=self.hr).count(), 1)

    # 2. Email templates & rejection reasons -------------------------------
    def test_rejection_requires_reason_and_uses_editable_template(self):
        template = EmailTemplate.objects.get(key="rejected")
        template.subject = "Update on {job_title}"
        template.body = "Hello {applicant_name}, about {job_title}."
        template.save()

        self.client.force_login(self.hr)
        url = reverse("update_application_status", args=[self.application.id])
        self.client.post(url, {"status": "rejected"})  # no reason
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, "submitted")

        self.client.post(url, {"status": "rejected", "rejection_reason": "experience"})
        self.application.refresh_from_db()
        self.assertEqual(self.application.rejection_reason, "experience")
        self.assertEqual(mail.outbox[-1].subject, "Update on Data Analyst")
        self.assertIn("Hello", mail.outbox[-1].body)
        # The reason is internal: never in the candidate's email or page.
        self.assertNotIn("experience", mail.outbox[-1].body.lower())
        self.client.force_login(self.user)
        page = self.client.get(reverse("my_application_detail", args=[self.application.id]))
        self.assertNotContains(page, "Not enough relevant experience")

    def test_switched_off_template_sends_nothing(self):
        EmailTemplate.objects.filter(key="shortlisted").update(is_active=False)
        self.client.force_login(self.hr)
        self.client.post(reverse("update_application_status", args=[self.application.id]), {"status": "shortlisted"})
        self.assertEqual(len(mail.outbox), 0)

    def test_template_editor_is_admin_only_and_validates_placeholders(self):
        url = reverse("hr_edit_email_template", args=["shortlisted"])
        self.client.force_login(self.hr)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(url), "Placeholders")
        response = self.client.post(url, {"subject": "Hi", "body": "Hello {unknown_thing}", "is_active": "on"})
        self.assertContains(response, "Unknown placeholder")
        self.client.post(url, {"subject": "Hi {job_title}", "body": "Hello {applicant_name}", "is_active": "on",
                               "action": "test"})
        self.assertEqual(mail.outbox[-1].subject, "Hi Data Analyst")  # sample data used for the test email

    # 3. Interview panels & calendar invites -------------------------------
    def test_scheduling_sends_calendar_invites_to_candidate_and_panel(self):
        self.client.force_login(self.hr)
        response = self.client.post(reverse("schedule_interview", args=[self.application.id]), {
            "interview_date": (localdate() + datetime.timedelta(days=3)).isoformat(),
            "interview_time": "10:30", "duration_minutes": 45, "mode": "video",
            "meeting_link": "https://meet.example.com/abc", "notes": "Bring ID",
            "panel": [self.interviewer.id],
        })
        self.assertRedirects(response, reverse("applicant_detail", args=[self.application.id]))
        interview = Interview.objects.get()
        self.assertEqual(list(interview.panel.all()), [self.interviewer])
        recipients = {addr for m in mail.outbox for addr in m.to}
        self.assertEqual(recipients, {self.user.email, self.interviewer.email})
        for message in mail.outbox:
            ics = [a for a in message.attachments if a[0] == "interview.ics"]
            self.assertTrue(ics, message.subject)
            content = ics[0][1].decode() if isinstance(ics[0][1], bytes) else ics[0][1]
            self.assertIn("BEGIN:VEVENT", content)
            self.assertIn("meet.example.com", content)
        self.assertTrue(Notification.objects.filter(user=self.interviewer).exists())

    def test_video_interview_needs_link(self):
        self.client.force_login(self.hr)
        response = self.client.post(reverse("schedule_interview", args=[self.application.id]), {
            "interview_date": localdate().isoformat(), "interview_time": "10:30", "duration_minutes": 60,
            "mode": "video", "meeting_link": "",
        })
        self.assertContains(response, "Add the meeting link")

    # 4. Analytics ---------------------------------------------------------
    def test_analytics_funnel_and_time_to_hire(self):
        self.application.set_status("shortlisted", by=self.hr)
        self.application.set_status("selected", by=self.hr)
        other = Application.objects.create(applicant=self.other_profile, job=self.job, source="linkedin")
        other.set_status("rejected", by=self.hr, rejection_reason="experience")

        from applications.analytics import build_report
        report = build_report(self.hr)
        funnel = {row["value"]: row["reached"] for row in report["funnel"]}
        self.assertEqual(funnel["submitted"], 2)
        self.assertEqual(funnel["shortlisted"], 1)
        self.assertEqual(funnel["selected"], 1)
        self.assertIsNotNone(report["time_to_hire"])
        self.assertEqual(report["reasons"][0]["label"], "Not enough relevant experience")
        self.assertIn("LinkedIn", [row["label"] for row in report["sources"]])

        self.client.force_login(self.hr)
        for query in ("", "?period=30", "?period=all&job=%d" % self.job.id, "?period=bogus"):
            self.assertEqual(self.client.get(reverse("hr_analytics") + query).status_code, 200)

    # 5. Job approval workflow --------------------------------------------
    def _job_data(self, **extra):
        data = {"title": "Field Officer", "reference_number": "FO-1", "department": self.department.id,
                "location": "Kisumu", "vacancies": 1, "description": "Fieldwork",
                "application_deadline": (localdate() + datetime.timedelta(days=10)).isoformat(),
                "is_active": "on"}
        data.update(extra)
        return data

    def test_officer_submits_and_admin_approves(self):
        self.client.force_login(self.hr)
        self.client.post(reverse("hr_add_job"), self._job_data(action="submit"))
        job = Job.objects.get(reference_number="FO-1")
        self.assertEqual(job.status, "pending")
        self.assertEqual(job.created_by, self.hr)
        self.assertNotIn(job, list(open_jobs()))                       # not on the careers site
        self.client.logout()
        self.assertEqual(self.client.get(reverse("job_detail", args=[job.id])).status_code, 404)
        self.assertTrue(Notification.objects.filter(user=self.admin, link__contains=str(job.id)).exists())

        # Officers can't publish directly, even by posting action=publish.
        self.client.force_login(self.hr)
        self.client.post(reverse("hr_edit_job", args=[job.id]), self._job_data(action="publish"))
        job.refresh_from_db()
        self.assertNotEqual(job.status, "published")
        self.assertEqual(self.client.post(reverse("hr_review_job", args=[job.id]), {"action": "approve"}).status_code, 403)

        # Sending back needs a comment.
        self.client.force_login(self.admin)
        self.client.post(reverse("hr_review_job", args=[job.id]), {"action": "send_back"})
        job.refresh_from_db()
        self.assertNotEqual(job.status, "draft")
        self.client.post(reverse("hr_review_job", args=[job.id]), {"action": "send_back", "comment": "Add salary"})
        job.refresh_from_db()
        self.assertEqual((job.status, job.review_comment), ("draft", "Add salary"))
        self.assertTrue(Notification.objects.filter(user=self.hr, message__contains="Add salary").exists())

        job.status = "pending"
        job.save()
        self.client.post(reverse("hr_review_job", args=[job.id]), {"action": "approve"})
        job.refresh_from_db()
        self.assertEqual(job.status, "published")
        self.assertIn(job, list(open_jobs()))

    def test_admin_can_publish_directly(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("hr_add_job"), self._job_data(action="publish"))
        self.assertEqual(Job.objects.get(reference_number="FO-1").status, "published")

    # 6. Talent pool -------------------------------------------------------
    def test_talent_pool_search_and_invite(self):
        complete_profile(self.profile)  # experience "Dev" at "Acme"
        self.client.force_login(self.hr)
        response = self.client.get(reverse("hr_candidates") + "?q=acme")
        self.assertContains(response, self.user.email)
        self.assertNotContains(response, self.other_user.email)

        other_job = Job.objects.create(reference_number="REF-7", title="Analyst II", department=self.department,
                                       location="Nairobi", vacancies=1, description="x",
                                       application_deadline=localdate() + datetime.timedelta(days=5))
        detail = self.client.get(reverse("hr_candidate_detail", args=[self.profile.id]))
        self.assertContains(detail, "Analyst II")            # can invite to a job not yet applied for
        self.assertNotContains(detail, '<option value="%d">' % self.job.id)  # already applied
        self.client.post(reverse("hr_invite_candidate", args=[self.profile.id]), {"job": other_job.id, "message": "Fit!"})
        note = Notification.objects.get(user=self.user, link=reverse("job_detail", args=[other_job.id]))
        self.assertIn("Analyst II", note.message)
        self.assertIn("Fit!", mail.outbox[-1].body)

        # Opening the notification goes straight to the job.
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get(reverse("open_notification", args=[note.id])),
                             reverse("job_detail", args=[other_job.id]))

    # 7. Roles & permissions -----------------------------------------------
    def test_interviewer_only_sees_their_interviews(self):
        other_application = Application.objects.create(applicant=self.other_profile, job=self.job)
        self._interview(panel=[self.interviewer])
        self.client.force_login(self.interviewer)

        self.assertRedirects(self.client.get(reverse("hr_dashboard")), reverse("hr_interviews"))
        self.assertRedirects(self.client.get(reverse("hr_applicant_list")), reverse("hr_interviews"))
        self.assertEqual(self.client.get(reverse("applicant_detail", args=[self.application.id])).status_code, 200)
        self.assertEqual(self.client.get(reverse("applicant_detail", args=[other_application.id])).status_code, 404)
        detail = self.client.get(reverse("applicant_detail", args=[self.application.id]))
        self.assertNotContains(detail, "Move to stage")
        self.assertNotContains(detail, "Internal notes")
        self.assertEqual(self.client.post(reverse("update_application_status", args=[self.application.id]),
                                          {"status": "selected"}).status_code, 403)
        self.assertEqual(len(self.client.get(reverse("interview_events")).json()), 1)

    def test_officer_limited_to_their_departments(self):
        finance = Department.objects.create(name="Finance")
        finance_job = Job.objects.create(reference_number="FIN-1", title="Accountant", department=finance,
                                         location="Nairobi", vacancies=1, description="x",
                                         application_deadline=localdate() + datetime.timedelta(days=5))
        finance_app = Application.objects.create(applicant=self.other_profile, job=finance_job)
        self.hr.departments.set([self.department])

        self.client.force_login(self.hr)
        listing = self.client.get(reverse("hr_applicant_list"))
        self.assertContains(listing, self.application.reference)
        self.assertNotContains(listing, finance_app.reference)
        self.assertEqual(self.client.get(reverse("applicant_detail", args=[finance_app.id])).status_code, 404)
        self.assertEqual(self.client.get(reverse("hr_edit_job", args=[finance_job.id])).status_code, 404)
        self.assertNotIn("Accountant", self.client.get(reverse("hr_export_applicants")).content.decode())
        self.client.post(reverse("hr_bulk_update"), {"status": "shortlisted", "ids": [finance_app.id]})
        finance_app.refresh_from_db()
        self.assertEqual(finance_app.status, "submitted")
        # Can't add departments either (that needs access to all of them).
        self.assertEqual(self.client.get(reverse("hr_add_department")).status_code, 403)

    def test_admin_manages_roles(self):
        self.client.force_login(self.admin)
        # Department checkboxes are actually listed (regression: the widget lost its choices).
        self.assertContains(self.client.get(reverse("create_hr_user")), self.department.name)
        self.assertContains(self.client.get(reverse("hr_edit_member", args=[self.hr.id])), self.department.name)
        self.client.post(reverse("hr_edit_member", args=[self.hr.id]),
                         {"first_name": "Hana", "last_name": "R", "role": "hr", "departments": [self.department.id]})
        self.hr.refresh_from_db()
        self.assertEqual(list(self.hr.departments.all()), [self.department])
        self.client.post(reverse("hr_edit_member", args=[self.hr.id]),
                         {"first_name": "Hana", "last_name": "R", "role": "interviewer"})
        self.hr.refresh_from_db()
        self.assertTrue(self.hr.is_interviewer)
        self.assertFalse(self.hr.departments.exists())
        # Admins can't demote themselves.
        self.client.post(reverse("hr_edit_member", args=[self.admin.id]),
                         {"first_name": "A", "last_name": "B", "role": "hr"})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_superuser)


class InterviewMessageAndBrandingTests(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.application = Application.objects.create(applicant=self.profile, job=self.job)
        self.client.force_login(self.hr)

    def _schedule(self, **extra):
        data = {"interview_date": (localdate() + datetime.timedelta(days=5)).isoformat(),
                "interview_time": "08:00", "duration_minutes": 90, "mode": "in_person",
                "location": "Nairobi, Kenya", "notes": ""}
        data.update(extra)
        return self.client.post(reverse("schedule_interview", args=[self.application.id]), data)

    def _candidate_email(self):
        return [m for m in mail.outbox if self.user.email in m.to][-1]

    def test_empty_notes_use_default_instructions_and_greeting_fallback(self):
        self.assertEqual(self.user.first_name, "")  # no name on this account
        self._schedule()
        body = self._candidate_email().body
        self.assertIn("Dear Candidate,", body)
        self.assertNotIn("alice", body.split("\n")[0])        # never the email prefix
        self.assertIn("What you need to know:", body)
        self.assertIn("Please arrive 10 minutes early", body)  # in-person default
        self.assertIn("8:00 AM (1 hour 30 minutes)", body)

    def test_custom_notes_replace_the_default(self):
        self.user.first_name = "Momanyi"
        self.user.save()
        self._schedule(notes="Ask for Jane at reception.", mode="video", meeting_link="https://meet.example.com/x")
        body = self._candidate_email().body
        self.assertIn("Dear Momanyi,", body)
        self.assertIn("Ask for Jane at reception.", body)
        self.assertNotIn("check your camera", body)            # default not added on top
        self.assertIn("https://meet.example.com/x", body)

    def test_video_default_instructions(self):
        self._schedule(mode="video", meeting_link="https://meet.example.com/x", location="")
        self.assertIn("check your camera, microphone", self._candidate_email().body)

    def test_seeded_interview_template_has_new_wording(self):
        body = EmailTemplate.objects.get(key="interview_invitation").body
        self.assertIn("What you need to know:", body)
        self.assertIn("{interview_duration}", body)

    def test_schedule_page_has_preview_and_quick_add(self):
        response = self.client.get(reverse("schedule_interview", args=[self.application.id]))
        self.assertContains(response, 'id="email-preview-data"')
        self.assertContains(response, "What the candidate will receive")
        self.assertContains(response, "Please bring your original certificates and national ID.")
        self.assertContains(response, "Additional instructions (optional)")

    def test_branding_is_neutral(self):
        self._schedule()
        email = self._candidate_email()
        html = email.alternatives[0][0]
        self.assertIn("E-Recruitment Portal", html)
        for text in (email.body, html):
            self.assertNotIn("APHRC", text)
            self.assertNotIn("PSC", text)

        self.application.status = Application.Status.SELECTED
        self.application.save()
        from django.template.loader import get_template
        letter = get_template("applications/offer_letter_template.html").render({
            "application": self.application, "today": localdate(),
            "organisation": "E-Recruitment Portal", "organisation_address": "", "organisation_contact": "",
            "reference_prefix": "ERP",
        })
        self.assertIn("E-RECRUITMENT PORTAL", letter)
        self.assertIn("ERP/%d/" % self.application.id, letter)
        self.assertNotIn("Public Service Commission", letter)
        self.assertNotIn("Sir/Madam", letter)



class ReportsTests(BaseTestCase):
    """HR > Reports: figures, filters, scoping, access and CSV export."""

    def setUp(self):
        super().setUp()
        self.interviewer = User.objects.create_user("iv", "iv@example.com", "x", is_staff=True, role="interviewer")
        self.other_department = Department.objects.create(name="Finance")
        self.other_job = Job.objects.create(
            reference_number="REF-2", title="Accountant", department=self.other_department,
            location="Nairobi", vacancies=1, description="Count",
            application_deadline=localdate() + datetime.timedelta(days=10),
        )
        complete_profile(self.profile)
        self.app = Application.objects.create(applicant=self.profile, job=self.job, source="website")
        # Reached interview, then rejected: still counts as shortlisted + interviewed.
        for status in ("shortlisted", "interview"):
            self.app.set_status(status, by=self.hr)
        self.app.set_status("rejected", by=self.hr)
        Application.objects.filter(pk=self.app.pk).update(rejection_reason="experience")
        self.finance_app = Application.objects.create(applicant=self.other_profile, job=self.other_job)
        Interview.objects.create(application=self.app, interview_date=localdate(),
                                 interview_time=datetime.time(9, 0), location="Room 1")
        self.url = reverse("hr_reports")

    def test_report_counts_furthest_stage_reached(self):
        self.client.force_login(self.hr)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        k = response.context["report"]["kpis"]
        self.assertEqual((k["received"], k["shortlisted"], k["interviewed"], k["rejected"]), (2, 1, 1, 1))
        self.assertContains(response, "Showing:")
        self.assertContains(response, "Applications by job")
        self.assertEqual(len(response.context["report"]["interviews"]), 1)
        reasons = response.context["report"]["by_reason"]
        self.assertEqual(reasons[0]["count"], 1)

    def test_filters_narrow_the_report(self):
        self.client.force_login(self.hr)
        response = self.client.get(self.url, {"department": self.other_department.id})
        self.assertEqual(response.context["report"]["kpis"]["received"], 1)
        response = self.client.get(self.url, {"source": "none"})
        self.assertEqual(response.context["report"]["kpis"]["received"], 1)
        response = self.client.get(self.url, {"status": "rejected"})
        self.assertEqual(response.context["report"]["kpis"]["received"], 1)
        # A period before anything happened shows the empty state.
        response = self.client.get(self.url, {"from": "2020-01-01", "to": "2020-01-31"})
        self.assertEqual(response.context["report"]["kpis"]["received"], 0)
        self.assertContains(response, "Nothing to report")

    def test_reversed_dates_are_swapped_and_bad_values_ignored(self):
        self.client.force_login(self.hr)
        response = self.client.get(self.url, {"from": "2026-02-01", "to": "2026-01-01",
                                              "status": "bogus", "department": "x"})
        f = response.context["f"]
        self.assertLess(f.date_from, f.date_to)
        self.assertTrue(f.errors)
        self.assertEqual((f.status, f.department), ("", ""))

    def test_department_scoping(self):
        self.hr.departments.set([self.department])
        self.client.force_login(self.hr)
        response = self.client.get(self.url)
        self.assertEqual(response.context["report"]["kpis"]["received"], 1)
        self.assertNotContains(response, "Accountant")
        # Asking for another department's figures returns nothing.
        response = self.client.get(self.url, {"department": self.other_department.id})
        self.assertEqual(response.context["report"]["kpis"]["received"], 0)

    def test_access_is_limited_to_hr_managers(self):
        self.client.force_login(self.user)
        self.assertNotEqual(self.client.get(self.url).status_code, 200)
        self.client.force_login(self.interviewer)
        self.assertNotEqual(self.client.get(self.url).status_code, 200)
        self.assertNotEqual(self.client.get(reverse("hr_reports_export")).status_code, 200)

    def test_csv_export_uses_filters_and_guards_formulas(self):
        self.user.first_name = "=HYPERLINK(1)"
        self.user.save()
        self.client.force_login(self.hr)
        response = self.client.get(reverse("hr_reports_export"), {"department": self.department.id})
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
        body = response.content.decode("utf-8")
        self.assertIn("Recruitment report:", body)
        self.assertIn("Data Analyst", body)
        self.assertNotIn("Accountant", body)
        self.assertIn("'=HYPERLINK", body)

    def test_sidebar_links_to_reports(self):
        self.client.force_login(self.hr)
        response = self.client.get(reverse("hr_dashboard"))
        self.assertContains(response, self.url)


class HelpGuideTests(BaseTestCase):
    """Staff user guide: every topic renders, and each role sees only its topics."""

    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_superuser("admin", "admin@example.com", "x")
        self.interviewer = User.objects.create_user("iv", "iv@example.com", "x", is_staff=True, role="interviewer")

    def test_every_topic_renders_for_an_administrator(self):
        from .help_guide import TOPICS
        self.client.force_login(self.admin)
        index = self.client.get(reverse("hr_help"))
        self.assertEqual(index.status_code, 200)
        for topic in TOPICS:
            response = self.client.get(reverse("hr_help_topic", args=[topic["slug"]]))
            self.assertEqual(response.status_code, 200, topic["slug"])
            self.assertContains(response, topic["title"].replace("&", "&amp;"))
            self.assertContains(index, reverse("hr_help_topic", args=[topic["slug"]]))

    def test_hr_officer_does_not_see_admin_topics(self):
        self.client.force_login(self.hr)
        self.assertNotContains(self.client.get(reverse("hr_help")), "Email templates")
        self.assertEqual(self.client.get(reverse("hr_help_topic", args=["email-templates"])).status_code, 404)
        self.assertEqual(self.client.get(reverse("hr_help_topic", args=["posting-a-job"])).status_code, 200)

    def test_interviewer_sees_only_staff_topics(self):
        self.client.force_login(self.interviewer)
        response = self.client.get(reverse("hr_help"))
        self.assertContains(response, "Giving interview feedback")
        self.assertNotContains(response, "Posting a job")
        self.assertEqual(self.client.get(reverse("hr_help_topic", args=["reports"])).status_code, 404)
        # Topics shared with interviewers must not link to pages they can't open.
        page = self.client.get(reverse("hr_help_topic", args=["how-it-works"]))
        self.assertNotContains(page, reverse("hr_reports"))

    def test_applicants_cannot_open_the_staff_guide(self):
        self.client.force_login(self.user)
        self.assertNotEqual(self.client.get(reverse("hr_help")).status_code, 200)

    def test_unknown_topic_is_404_and_book_button_is_in_top_bar(self):
        self.client.force_login(self.hr)
        self.assertEqual(self.client.get(reverse("hr_help_topic", args=["nope"])).status_code, 404)
        self.assertContains(self.client.get(reverse("hr_dashboard")), 'aria-label="User guide"')
