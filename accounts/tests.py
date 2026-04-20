from django.test import RequestFactory, TestCase
from django.urls import reverse

from accounts.adapters import CustomAccountAdapter
from accounts.models import ProfileType, User


class LoginRedirectAdapterTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.adapter = CustomAccountAdapter()

    def _create_user(self, email, profile_type=ProfileType.USER):
        user = User.objects.create_user(
            email=email,
            password="pass1234",
            first_name="Test",
            last_name="User",
            telephone="00000000",
            nif_or_cin="ABC123",
        )
        user.profile.type = profile_type
        user.profile.save(update_fields=["type"])
        return user

    def test_next_parameter_has_priority(self):
        user = self._create_user("next@example.com")
        request = self.factory.get("/accounts/login/", {"next": reverse("notifications")})
        request.user = user
        request.session = self.client.session

        redirect_url = self.adapter.get_login_redirect_url(request)

        self.assertEqual(redirect_url, reverse("notifications"))

    def test_agent_redirects_to_agent_space_without_next(self):
        user = self._create_user("agent@example.com", profile_type=ProfileType.AGENT)
        request = self.factory.get("/accounts/login/")
        request.user = user
        request.session = self.client.session

        redirect_url = self.adapter.get_login_redirect_url(request)

        self.assertEqual(redirect_url, reverse("agent_space"))

    def test_admin_redirects_to_admin_space_without_next(self):
        user = self._create_user("admin@example.com", profile_type=ProfileType.ADMIN)
        request = self.factory.get("/accounts/login/")
        request.user = user
        request.session = self.client.session

        redirect_url = self.adapter.get_login_redirect_url(request)

        self.assertEqual(redirect_url, reverse("admin_space"))
