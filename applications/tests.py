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

from .models import Application, Notification, OfferLetter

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

