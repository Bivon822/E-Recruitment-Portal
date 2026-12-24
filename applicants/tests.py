import datetime
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from django.urls import reverse

from .models import ApplicantProfile, Document, Education

User = get_user_model()

PDF_BYTES = b"%PDF-1.4\n%test\n"
MEDIA_ROOT = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA_ROOT)
class ApplicantRecordTests(TestCase):

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_ROOT, ignore_errors=True)

    def setUp(self):
        self.user = User.objects.create_user("alice", "alice@example.com", "x", role="applicant")
        self.profile = ApplicantProfile.objects.get(user=self.user)
        self.other = User.objects.create_user("mallory", "m@example.com", "x", role="applicant")
        self.hr = User.objects.create_user("hr", "hr@example.com", "x", is_staff=True)

    def test_pages_render(self):
        self.client.force_login(self.user)
        for name in [
            "applicant_dashboard", "profile_detail", "edit_profile", "education_list",
            "experience_list", "document_list", "referee_list", "certification_list",
            "my_offer_letter", "job_list",
        ]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_delete_requires_post_and_ownership(self):
        edu = Education.objects.create(applicant=self.profile, institution="UoN", course="CS",
                                       qualification="BSc", start_year=2013, end_year=2017)
        url = reverse("delete_education", args=[edu.id])

        self.client.force_login(self.user)
        self.assertEqual(self.client.get(url).status_code, 405)

        self.client.force_login(self.other)
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertTrue(Education.objects.filter(id=edu.id).exists())

        self.client.force_login(self.user)
        self.client.post(url)
        self.assertFalse(Education.objects.filter(id=edu.id).exists())

    def test_upload_rejects_disguised_file(self):
        self.client.force_login(self.user)
        fake = SimpleUploadedFile("cv.pdf", b"<html><script>alert(1)</script></html>")
        response = self.client.post(reverse("upload_document"), {"document_type": "cv", "file": fake})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Document.objects.exists())

        exe = SimpleUploadedFile("cv.exe", b"MZ\x90\x00")
        self.client.post(reverse("upload_document"), {"document_type": "cv", "file": exe})
        self.assertFalse(Document.objects.exists())

    def test_upload_and_protected_download(self):
        self.client.force_login(self.user)
        real = SimpleUploadedFile("My CV.pdf", PDF_BYTES)
        self.client.post(reverse("upload_document"), {"document_type": "cv", "file": real})
        doc = Document.objects.get()

        # Stored under a random name, not the original filename.
        self.assertNotIn("My CV", doc.file.name)

        url = reverse("serve_document", args=[doc.id])

        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        response.close()

        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 403)

        self.client.force_login(self.hr)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        response.close()

        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_dashboard_percentage_matches_profile_status(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("applicant_dashboard"))
        self.assertEqual(response.context["profile_percentage"], 0)

        Education.objects.create(applicant=self.profile, institution="UoN", course="CS",
                                 qualification="BSc", start_year=2013, end_year=2017)
        response = self.client.get(reverse("applicant_dashboard"))
        self.assertEqual(response.context["profile_percentage"], 17)  # 1 of 6 sections, rounded


class ChatbotTests(TestCase):

    def test_rejects_get_and_bad_json(self):
        self.assertEqual(self.client.get(reverse("chatbot")).status_code, 405)
        response = self.client.post(reverse("chatbot"), "not json", content_type="application/json")
        self.assertEqual(response.status_code, 400)

    def test_replies(self):
        response = self.client.post(reverse("chatbot"), {"message": "how to apply"},
                                    content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Complete your profile", response.json()["reply"])


class PublicPageTests(TestCase):

    def test_public_pages_render(self):
        for name in ["home", "job_list", "login", "register", "password_reset"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_media_is_not_publicly_served(self):
        self.assertEqual(self.client.get("/media/documents/anything.pdf").status_code, 404)


class AuthPageTests(TestCase):
    """The redesigned sign-in and password reset pages render and keep working."""

    def test_auth_pages_use_split_layout(self):
        for url in ["/accounts/login/", "/accounts/register/", "/password-reset/",
                    "/password-reset/done/", "/password-reset-complete/"]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
            self.assertContains(response, "auth-illustration.svg")

        # One-screen pages lock the page height; register scrolls normally.
        self.assertContains(self.client.get("/accounts/login/"), 'class="auth-fit-page"')
        self.assertNotContains(self.client.get("/accounts/register/"), 'class="auth-fit-page"')

    def test_invalid_reset_link_shows_expired_message(self):
        response = self.client.get("/password-reset-confirm/MQ/bad-token/")
        self.assertContains(response, "This link has expired")

    def test_password_reset_email_is_sent(self):
        from django.core import mail
        User.objects.create_user("zed", "zed@example.com", "Old-Passw0rd!x")
        response = self.client.post("/password-reset/", {"email": "ZED@example.com"})
        self.assertRedirects(response, "/password-reset/done/")
        self.assertEqual(len(mail.outbox), 1)


class DateOfBirthTests(SimpleTestCase):
    """Applicants must be 18 or older."""

    def form(self, dob):
        from .forms import ApplicantProfileForm
        return ApplicantProfileForm(data={
            "id_number": "12345678", "date_of_birth": dob.isoformat(), "gender": "",
            "county": "Nairobi", "address": "Box 1",
        })

    def errors(self, dob):
        form = self.form(dob)
        form.is_valid()
        return form.errors.get("date_of_birth", [])

    def test_age_rules(self):
        from .forms import years_before
        today = timezone.localdate()
        eighteenth = years_before(today, 18)
        self.assertEqual(self.errors(eighteenth), [])  # 18 today: allowed
        self.assertEqual(self.errors(datetime.date(1995, 1, 1)), [])
        self.assertIn("at least 18", self.errors(eighteenth + datetime.timedelta(days=1))[0])
        self.assertIn("future", self.errors(today + datetime.timedelta(days=1))[0])
        self.assertIn("valid date", self.errors(datetime.date(1905, 1, 1))[0])

    def test_age_calculation_and_leap_day(self):
        from .forms import age_on, years_before
        self.assertEqual(age_on(datetime.date(2000, 6, 15), datetime.date(2018, 6, 14)), 17)
        self.assertEqual(age_on(datetime.date(2000, 6, 15), datetime.date(2018, 6, 15)), 18)
        self.assertEqual(years_before(datetime.date(2024, 2, 29), 18), datetime.date(2006, 2, 28))

    def test_date_picker_is_limited(self):
        from .forms import ApplicantProfileForm, years_before
        attrs = ApplicantProfileForm().fields["date_of_birth"].widget.attrs
        self.assertEqual(attrs["max"], years_before(timezone.localdate(), 18).isoformat())
