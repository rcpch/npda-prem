from importlib import import_module

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from .models import Submission, SubmissionPeriod


QUESTION_URL_KWARGS = {
    "lang": "en",
    "role": "cyp",
    "section": "demographics",
    "question": "q4_gender",
}


class MissingClinicTests(TestCase):
    """Regression tests for https://github.com/rcpch/npda-prem/issues/32"""

    def setUp(self):
        SubmissionPeriod.objects.create(year=2026, is_open=True)

    def set_session(self, **values):
        # Sessions are stored in signed cookies, which the test client's
        # session helper can't write to, so build the cookie ourselves.
        store = import_module(settings.SESSION_ENGINE).SessionStore()
        store.update(values)
        store.save()
        self.client.cookies[settings.SESSION_COOKIE_NAME] = store.session_key

    def test_choosing_region_without_clinic_shows_error(self):
        url = reverse("clinic_in_region", kwargs={"lang": "en", "region": "wales"})
        response = self.client.post(url, {})

        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "nhsuk-error-message", status_code=400)
        self.assertNotIn("pz_code", self.client.session)

    def test_choosing_unknown_clinic_shows_error(self):
        url = reverse("clinic_in_region", kwargs={"lang": "en", "region": "wales"})
        response = self.client.post(url, {"pz_code": "NOT-A-CLINIC"})

        self.assertEqual(response.status_code, 400)
        self.assertNotIn("pz_code", self.client.session)

    def test_choosing_clinic_in_region_continues(self):
        url = reverse("clinic_in_region", kwargs={"lang": "en", "region": "wales"})
        response = self.client.post(url, {"pz_code": "PZ001"})

        self.assertRedirects(response, reverse("role_form", kwargs={"lang": "en"}))
        self.assertEqual(self.client.session["pz_code"], "PZ001")

    def test_role_form_without_clinic_shows_reset_page(self):
        response = self.client.get(reverse("role_form", kwargs={"lang": "en"}))

        self.assertTemplateUsed(response, "submissions/missing_clinic.html")
        self.assertEqual(response.status_code, 400)

    def test_question_deep_link_without_clinic_shows_reset_page(self):
        response = self.client.get(reverse("question", kwargs=QUESTION_URL_KWARGS))

        self.assertTemplateUsed(response, "submissions/missing_clinic.html")
        self.assertContains(response, reverse("landing"), status_code=400)

    def test_answering_question_without_clinic_creates_no_submission(self):
        self.set_session(not_a_bot=True)

        response = self.client.post(
            reverse("question", kwargs=QUESTION_URL_KWARGS), {"q4_gender": "male"}
        )

        self.assertTemplateUsed(response, "submissions/missing_clinic.html")
        self.assertFalse(Submission.objects.exists())

    def test_reset_page_detaches_submission_so_landing_does_not_loop(self):
        submission = Submission.objects.create(role="cyp", language="en", pz_code="")
        self.set_session(submission_id=submission.pk)

        self.client.get(reverse("question", kwargs=QUESTION_URL_KWARGS))
        self.assertNotIn("submission_id", self.client.session)

        response = self.client.get(reverse("landing"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "submissions/landing.html")

    def test_answering_question_with_clinic_records_pz_code(self):
        self.set_session(pz_code="PZ001", not_a_bot=True)

        self.client.post(
            reverse("question", kwargs=QUESTION_URL_KWARGS), {"q4_gender": "male"}
        )

        self.assertEqual(Submission.objects.get().pz_code, "PZ001")
