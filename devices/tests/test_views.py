from django.test import TestCase
from django.urls import reverse

from accounts.models import ProfileType, User


class DeviceDashboardTests(TestCase):
    def create_user(self, email, profile_type):
        user = User.objects.create_user(
            email=email,
            password="pass1234",
            first_name="Device",
            last_name="User",
            telephone="00000000",
            nif_or_cin=email.split("@")[0].upper(),
        )
        user.profile.type = profile_type
        user.profile.save(update_fields=["type"])
        return user

    def test_anonymous_is_redirected_to_login(self):
        response = self.client.get(reverse("device_dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])

    def test_client_is_denied_and_has_no_devices_navigation(self):
        user = self.create_user("device-client@example.com", ProfileType.USER)
        self.client.force_login(user)
        response = self.client.get(reverse("device_dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("home"))

        home = self.client.get(reverse("home"))
        self.assertNotContains(home, reverse("device_dashboard"))

    def test_agent_and_admin_can_render_six_device_cards(self):
        for email, profile_type in (
            ("device-agent@example.com", ProfileType.AGENT),
            ("device-admin@example.com", ProfileType.ADMIN),
        ):
            with self.subTest(profile_type=profile_type):
                user = self.create_user(email, profile_type)
                self.client.force_login(user)
                response = self.client.get(reverse("device_dashboard"))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.content.count(b'data-device-card="'), 6)
                self.assertContains(response, 'id="device-bridge-config"')
                self.assertContains(response, "https://127.0.0.1:8766")
                self.assertContains(response, reverse("device_dashboard"))
                self.client.logout()

    def test_configuration_is_json_script_not_executable_interpolation(self):
        user = self.create_user("device-json@example.com", ProfileType.ADMIN)
        self.client.force_login(user)
        response = self.client.get(reverse("device_dashboard"))
        self.assertContains(response, 'type="application/json"')
        self.assertContains(response, '"health_timeout_ms": 2000')
        self.assertContains(response, '"submit_timeout_ms": 15000')
        self.assertContains(response, '"max_rows": 40')
        self.assertContains(response, '"max_payload_bytes": 262144')
