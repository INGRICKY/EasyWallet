from django.test import TestCase
from django.urls import reverse

from accounts.models import ProfileType, User


class DeviceDiagnosticRenderingTests(TestCase):
    def test_dashboard_contains_no_pairing_secret_or_biometric_material(self):
        user = User.objects.create_user(
            email="diagnostics@example.com",
            password="pass1234",
            first_name="Diag",
            last_name="Admin",
            telephone="00000000",
            nif_or_cin="DIAG",
        )
        user.profile.type = ProfileType.ADMIN
        user.profile.save(update_fields=["type"])
        self.client.force_login(user)
        response = self.client.get(reverse("device_dashboard"))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode().lower()
        self.assertNotIn("pairing_token", content)
        self.assertNotIn("fingerprint_template", content)
        self.assertNotIn("raw_fingerprint", content)
        self.assertContains(response, "WebAuthn")
        self.assertContains(response, "Mode clavier HID")
