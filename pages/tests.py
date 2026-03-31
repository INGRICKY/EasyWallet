from django.test import RequestFactory, TestCase
from django.urls import reverse

from config import error_views
from accounts.models import ProfileType, User
from savings.models import Pocket, PocketAdmin


class ErrorViewsTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_error_views_return_expected_status_codes(self):
        request = self.factory.get("/missing-page/")

        self.assertEqual(error_views.bad_request(request).status_code, 400)
        self.assertEqual(error_views.permission_denied(request).status_code, 403)
        self.assertEqual(error_views.page_not_found(request).status_code, 404)
        self.assertEqual(error_views.server_error(request).status_code, 500)
        self.assertEqual(error_views.csrf_failure(request).status_code, 403)


class RoleBasedPageSmokeTests(TestCase):
    def create_user(self, email, profile_type=ProfileType.USER, password="pass1234", **extra_fields):
        defaults = {
            "first_name": "Test",
            "last_name": "User",
            "telephone": "00000000",
            "nif_or_cin": email.split("@")[0].upper(),
        }
        defaults.update(extra_fields)
        user = User.objects.create_user(email=email, password=password, **defaults)
        user.profile.type = profile_type
        user.profile.save(update_fields=["type"])
        return user

    def test_public_pages_render(self):
        self.assertEqual(self.client.get(reverse("welcome_page")).status_code, 200)

    def test_user_pages_render(self):
        user = self.create_user("user-smoke@example.com", profile_type=ProfileType.USER)
        other_user = self.create_user("other-smoke@example.com", profile_type=ProfileType.USER)
        self.client.force_login(user)

        response_map = {
            "home": self.client.get(reverse("home")),
            "profile": self.client.get(reverse("profile")),
            "transactions": self.client.get(reverse("transactions")),
            "notifications": self.client.get(reverse("notifications")),
            "chat": self.client.get(reverse("chat"), {"user": other_user.id}),
            "saving_plans_create": self.client.get(reverse("saving_plans_create")),
            "withdrawal_create": self.client.get(reverse("withdrawal_create")),
            "transfer_create": self.client.get(reverse("transfer_create")),
            "site_documents": self.client.get(reverse("site_documents")),
            "create_agent_info": self.client.get(reverse("create_agent_info")),
        }

        for route_name, response in response_map.items():
            self.assertEqual(response.status_code, 200, msg=f"{route_name} failed with {response.status_code}")

    def test_agent_pages_render(self):
        admin_user = self.create_user("admin-owner@example.com", profile_type=ProfileType.ADMIN)
        agent_user = self.create_user("agent-smoke@example.com", profile_type=ProfileType.AGENT)
        Pocket.objects.create(admin_user=admin_user, agent=agent_user, amount=100)
        self.client.force_login(agent_user)

        response_map = {
            "agent_space": self.client.get(reverse("agent_space")),
            "agent_transactions": self.client.get(reverse("agent_transactions")),
            "agent_notifications": self.client.get(reverse("agent_notifications")),
            "deposit_create": self.client.get(reverse("deposit_create")),
            "agent_info_detail": self.client.get(reverse("agent_info_detail")),
        }

        allowed_statuses = {
            "agent_info_detail": {200, 404},
        }

        for route_name, response in response_map.items():
            if route_name in allowed_statuses:
                self.assertIn(response.status_code, allowed_statuses[route_name], msg=f"{route_name} failed with {response.status_code}")
            else:
                self.assertEqual(response.status_code, 200, msg=f"{route_name} failed with {response.status_code}")

    def test_admin_pages_render(self):
        admin_user = self.create_user("admin-smoke@example.com", profile_type=ProfileType.ADMIN)
        PocketAdmin.objects.create(user=admin_user, amount=0)
        self.client.force_login(admin_user)

        response_map = {
            "admin_space": self.client.get(reverse("admin_space")),
            "user_list": self.client.get(reverse("user_list")),
            "agent_list": self.client.get(reverse("agent_list")),
            "pocket_list": self.client.get(reverse("pocket_list")),
            "transaction_list": self.client.get(reverse("transaction_list")),
            "report_list": self.client.get(reverse("report_list")),
            "fund_pocket": self.client.get(reverse("fund_pocket")),
            "create_pocket": self.client.get(reverse("create_pocket")),
            "site_settings": self.client.get(reverse("site_settings")),
            "manage_plan_configurations": self.client.get(reverse("manage_plan_configurations")),
            "manage_home_banners": self.client.get(reverse("manage_home_banners")),
            "admin_notifications": self.client.get(reverse("admin_notifications")),
        }

        for route_name, response in response_map.items():
            self.assertEqual(response.status_code, 200, msg=f"{route_name} failed with {response.status_code}")
