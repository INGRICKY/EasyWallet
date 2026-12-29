from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from enterprises.middleware import ACTIVE_ENTERPRISE_SESSION_KEY
from enterprises.models import Enterprise, EnterpriseMembership


class EnterpriseSwitchViewTests(TestCase):
    def create_user(self, email="member@example.com"):
        return User.objects.create_user(
            email=email,
            password="pass1234",
            first_name="Jean",
            last_name="Member",
            telephone="00000000",
            nif_or_cin=email.split("@")[0].upper(),
        )

    def make_enterprise(self, slug, **extra):
        values = {"legal_name": slug.title(), "display_name": slug.title(), "slug": slug}
        values.update(extra)
        return Enterprise.objects.create(**values)

    def setUp(self):
        self.user = self.create_user()
        self.first = self.make_enterprise("alpha")
        self.second = self.make_enterprise("beta")
        for enterprise in (self.first, self.second):
            EnterpriseMembership.objects.create(
                enterprise=enterprise,
                user=self.user,
                role=EnterpriseMembership.Role.CLIENT,
            )
        self.client.force_login(self.user)

    def test_member_can_switch_to_active_enterprise(self):
        response = self.client.post(
            reverse("enterprise_switch"),
            {"enterprise_id": self.second.pk, "next": "/accounts/profile/"},
        )

        self.assertRedirects(response, "/accounts/profile/", fetch_redirect_response=False)
        self.assertEqual(
            self.client.session[ACTIVE_ENTERPRISE_SESSION_KEY], self.second.pk
        )

    def test_superadmin_switch_survives_followup_request_without_membership(self):
        root = self.create_user("root@example.com")
        root.is_staff = True
        root.is_superuser = True
        root.save(update_fields=["is_staff", "is_superuser"])
        self.client.force_login(root)

        response = self.client.post(
            reverse("enterprise_switch"), {"enterprise_id": self.second.pk}
        )
        self.client.get("/")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.session[ACTIVE_ENTERPRISE_SESSION_KEY], self.second.pk)

    def test_external_next_url_is_not_used(self):
        response = self.client.post(
            reverse("enterprise_switch"),
            {"enterprise_id": self.second.pk, "next": "https://evil.example/steal"},
        )

        self.assertRedirects(response, "/", fetch_redirect_response=False)

    def test_foreign_enterprise_is_rejected_without_changing_session(self):
        foreign = self.make_enterprise("foreign")
        session = self.client.session
        session[ACTIVE_ENTERPRISE_SESSION_KEY] = self.first.pk
        session.save()

        response = self.client.post(
            reverse("enterprise_switch"), {"enterprise_id": foreign.pk}
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.session[ACTIVE_ENTERPRISE_SESSION_KEY], self.first.pk)

    def test_inactive_enterprise_is_rejected_without_changing_session(self):
        self.second.is_active = False
        self.second.save(update_fields=["is_active"])
        session = self.client.session
        session[ACTIVE_ENTERPRISE_SESSION_KEY] = self.first.pk
        session.save()

        response = self.client.post(
            reverse("enterprise_switch"), {"enterprise_id": self.second.pk}
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.session[ACTIVE_ENTERPRISE_SESSION_KEY], self.first.pk)

