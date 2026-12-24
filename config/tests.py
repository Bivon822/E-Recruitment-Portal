from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase

from applicants.models import ApplicantProfile

from .database import database_from_url

NEON = ("postgresql://alex:p%40ss%3Aword@ep-cool-sun-123456.eu-central-1.aws.neon.tech/neondb"
        "?sslmode=require&channel_binding=require")


class DatabaseUrlTests(SimpleTestCase):

    def test_neon_url_becomes_django_settings(self):
        db = database_from_url(NEON)
        self.assertEqual(db["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(db["NAME"], "neondb")
        self.assertEqual(db["USER"], "alex")
        self.assertEqual(db["PASSWORD"], "p@ss:word")  # URL-encoded characters are decoded
        self.assertEqual(db["HOST"], "ep-cool-sun-123456.eu-central-1.aws.neon.tech")
        self.assertEqual(db["OPTIONS"], {"sslmode": "require", "channel_binding": "require"})
        self.assertTrue(db["CONN_HEALTH_CHECKS"])
        self.assertNotIn("DISABLE_SERVER_SIDE_CURSORS", db)

    def test_pooled_endpoint_disables_server_side_cursors(self):
        db = database_from_url(NEON.replace("ep-cool-sun-123456", "ep-cool-sun-123456-pooler"))
        self.assertTrue(db["DISABLE_SERVER_SIDE_CURSORS"])

    def test_port_and_connection_age(self):
        db = database_from_url("postgres://u:p@localhost:5433/recruit", conn_max_age=0)
        self.assertEqual((db["PORT"], db["CONN_MAX_AGE"]), ("5433", 0))

    def test_bad_urls_are_rejected_clearly(self):
        for url in ("mysql://u:p@host/db", "postgresql://u:p@host/", "not a url"):
            with self.assertRaises(ImproperlyConfigured):
                database_from_url(url)


class FixtureLoadingTests(TestCase):

    def test_loading_a_user_from_a_fixture_does_not_create_a_second_profile(self):
        User = get_user_model()
        user = User(username="imported", email="imported@example.com", role="applicant")
        # Simulate loaddata: a raw save fires post_save with raw=True.
        from django.db.models.signals import post_save
        user.save_base(raw=True)
        post_save.send(sender=User, instance=user, created=True, raw=True)
        self.assertFalse(ApplicantProfile.objects.filter(user=user).exists())
        # Normal sign-ups still get a profile.
        normal = User.objects.create_user("fresh", "fresh@example.com", "x", role="applicant")
        self.assertTrue(ApplicantProfile.objects.filter(user=normal).exists())
