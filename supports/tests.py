from django.test import TestCase
from rest_framework.test import APIClient


class PublicLegalPagesTests(TestCase):
    def test_terms_and_privacy_are_public(self):
        client = APIClient()
        for path in ("/api/v1/terms/", "/api/v1/privacy/"):
            response = client.get(path)
            self.assertEqual(response.status_code, 200, (path, response.content))

    def test_terms_and_privacy_ignore_stale_tokens(self):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Bearer expired-or-invalid-token")
        for path in ("/api/v1/terms/", "/api/v1/privacy/"):
            response = client.get(path)
            self.assertEqual(response.status_code, 200, (path, response.content))
