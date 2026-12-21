from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from applicants.models import ApplicantProfile

User = get_user_model()


class RegistrationTests(TestCase):

    def _post(self, **overrides):
        data = {
            "first_name": "Jane",
            "last_name": "Doe",
            "email": "Jane@Example.com",
            "phone_number": "0700000000",
            "password1": "Sturdy-Passw0rd!",
            "password2": "Sturdy-Passw0rd!",
        }
        data.update(overrides)
        return self.client.post(reverse("register"), data)

    def test_register_creates_applicant_with_profile(self):
        response = self._post()
        self.assertRedirects(response, reverse("login"))

        user = User.objects.get(email="jane@example.com")  # stored lower-case
        self.assertEqual(user.username, "jane@example.com")  # generated, never typed
        self.assertEqual(user.role, "applicant")
        self.assertFalse(user.is_staff)
        self.assertEqual(user.first_name, "Jane")
        self.assertTrue(ApplicantProfile.objects.filter(user=user).exists())

    def test_generated_username_avoids_clashes(self):
        User.objects.create_user("jane@example.com", "someone-else@example.com", "x")
        self._post()
        user = User.objects.get(email="jane@example.com")
        self.assertEqual(user.username, "jane@example.com-1")

    def test_weak_password_is_rejected(self):
        response = self._post(password1="123456", password2="123456")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email="jane@example.com").exists())

    def test_password_similar_to_email_is_rejected(self):
        response = self._post(email="sturdypassword@example.com",
                              password1="sturdypassword", password2="sturdypassword")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email="sturdypassword@example.com").exists())

    def test_duplicate_email_is_rejected(self):
        User.objects.create_user("other", "jane@example.com", "x")
        response = self._post(email="JANE@example.com")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.filter(email__iexact="jane@example.com").count(), 1)


class EmailUniquenessTests(TestCase):

    def test_database_rejects_same_email_in_different_case(self):
        User.objects.create_user("a", "same@example.com", "x")
        with self.assertRaises(IntegrityError), transaction.atomic():
            # Bypass save() normalisation to prove the DB constraint itself holds.
            User.objects.bulk_create([User(username="b", email="SAME@example.com")])


class LoginLogoutTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user("bob", "bob@example.com", "Sturdy-Passw0rd!", role="applicant")

    def _login(self, email, password="Sturdy-Passw0rd!", **extra):
        return self.client.post(reverse("login"), {"email": email, "password": password, **extra})

    def test_login_with_email_any_case(self):
        response = self._login("  BOB@Example.com ")
        self.assertRedirects(response, reverse("applicant_dashboard"), fetch_redirect_response=False)

    def test_username_no_longer_works_on_login_page(self):
        response = self.client.post(reverse("login"), {"username": "bob", "password": "Sturdy-Passw0rd!"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_wrong_password_keeps_email_and_shows_error(self):
        response = self._login("bob@example.com", "wrong")
        self.assertContains(response, "Invalid email or password.")
        self.assertContains(response, 'value="bob@example.com"')
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_inactive_user_cannot_login(self):
        self.user.is_active = False
        self.user.save()
        response = self._login("bob@example.com")
        self.assertContains(response, "Invalid email or password.")

    def test_admin_site_still_accepts_username(self):
        User.objects.create_superuser("root", "root@example.com", "Sturdy-Passw0rd!")
        response = self.client.post(
            "/admin/login/?next=/admin/",
            {"username": "root", "password": "Sturdy-Passw0rd!", "next": "/admin/"},
        )
        self.assertRedirects(response, "/admin/", fetch_redirect_response=False)

    def test_logout_requires_post(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("login"))

    def test_login_ignores_external_next_url(self):
        response = self._login("bob@example.com", next="https://evil.example.com/")
        self.assertRedirects(response, reverse("applicant_dashboard"), fetch_redirect_response=False)


class CreateHRUserTests(TestCase):

    def test_only_superusers_can_create_hr_users(self):
        hr = User.objects.create_user("hr", "hr@example.com", "x", is_staff=True, role="hr")
        self.client.force_login(hr)
        self.assertEqual(self.client.get(reverse("create_hr_user")).status_code, 403)

        admin = User.objects.create_superuser("admin", "admin@example.com", "x")
        self.client.force_login(admin)
        self.assertEqual(self.client.get(reverse("create_hr_user")).status_code, 200)
        response = self.client.post(reverse("create_hr_user"), {
            "first_name": "Nia",
            "last_name": "Otieno",
            "email": "NewHR@example.com",
            "password": "Sturdy-Passw0rd!",
            "role": "hr",
        })
        self.assertRedirects(response, reverse("hr_team"))
        new_hr = User.objects.get(email="newhr@example.com")
        self.assertTrue(new_hr.is_staff)
        self.assertEqual(new_hr.role, "hr")

        # The new HR user can sign in with their email.
        self.client.logout()
        response = self.client.post(reverse("login"), {"email": "newhr@example.com", "password": "Sturdy-Passw0rd!"})
        self.assertRedirects(response, reverse("hr_dashboard"), fetch_redirect_response=False)
