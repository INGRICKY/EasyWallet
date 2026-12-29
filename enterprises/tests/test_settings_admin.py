from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from enterprises.middleware import ACTIVE_ENTERPRISE_SESSION_KEY
from enterprises.models import Enterprise, EnterpriseMembership, EnterpriseSettings


class EnterpriseSettingsAdminTests(TestCase):
    def create_user(self, email, **extra):
        values = {
            "password": "pass1234",
            "first_name": "Marie",
            "last_name": "Admin",
            "telephone": "00000000",
            "nif_or_cin": email.split("@")[0].upper(),
        }
        values.update(extra)
        return User.objects.create_user(email=email, **values)

    def make_enterprise(self, slug):
        return Enterprise.objects.create(
            legal_name=slug.title(), display_name=slug.title(), slug=slug
        )

    def login_member(self, role):
        user = self.create_user(f"{role.lower()}@example.com")
        enterprise = self.make_enterprise(f"company-{role.lower()}")
        EnterpriseMembership.objects.create(
            enterprise=enterprise, user=user, role=role
        )
        self.client.force_login(user)
        return user, enterprise

    def test_owner_can_open_and_update_own_enterprise_identity(self):
        _user, enterprise = self.login_member(EnterpriseMembership.Role.OWNER)

        get_response = self.client.get(reverse("site_settings"))
        post_response = self.client.post(
            reverse("site_settings"),
            {
                "action": "identity_settings",
                "legal_name": "Alpha Finance SA",
                "display_name": "Alpha Finance",
                "slug": enterprise.slug,
                "telephone": "509 2222-3333",
                "support_email": "support@alpha.test",
                "address": "Port-au-Prince",
                "currency": "HTG",
            },
        )

        self.assertEqual(get_response.status_code, 200)
        self.assertRedirects(post_response, reverse("site_settings"))
        enterprise.refresh_from_db()
        self.assertEqual(enterprise.display_name, "Alpha Finance")
        self.assertEqual(enterprise.support_email, "support@alpha.test")

    def test_enterprise_admin_branding_update_does_not_change_original_palette(self):
        _user, enterprise = self.login_member(EnterpriseMembership.Role.ADMIN)

        response = self.client.post(
            reverse("site_settings"),
            {
                "action": "branding_settings",
                "site_name": "Alpha Branded",
                "appearance_mode": "dark",
                "primary_color": "#123ABC",
                "secondary_color": "#101010",
                "heading_text_color": "#FFFFFF",
                "body_text_color": "#EEEEEE",
                "muted_text_color": "#AAAAAA",
                "sidebar_background_color": "#090909",
                "sidebar_text_color": "#FAFAFA",
            },
        )

        self.assertRedirects(response, reverse("site_settings"))
        settings_obj = EnterpriseSettings.for_enterprise(enterprise)
        self.assertEqual(settings_obj.site_name, "Alpha Branded")
        self.assertEqual(settings_obj.primary_color, "#d8a933")

    def test_cashier_cannot_manage_enterprise_settings(self):
        self.login_member(EnterpriseMembership.Role.CASHIER)

        response = self.client.get(reverse("site_settings"))

        self.assertEqual(response.status_code, 302)
        self.assertNotEqual(response.url, reverse("site_settings"))

    def test_global_admin_with_client_membership_cannot_manage_tenant_settings(self):
        user, enterprise = self.login_member(EnterpriseMembership.Role.CLIENT)
        user.profile.type = "ADMIN"
        user.profile.save(update_fields=["type"])

        response = self.client.get(reverse("site_settings"))

        self.assertEqual(response.status_code, 302)
        self.assertNotEqual(response.url, reverse("site_settings"))

    def test_global_admin_with_inactive_membership_cannot_manage_tenant_settings(self):
        user, enterprise = self.login_member(EnterpriseMembership.Role.ADMIN)
        EnterpriseMembership.objects.filter(user=user, enterprise=enterprise).update(is_active=False)

        response = self.client.get(reverse("site_settings"))

        self.assertEqual(response.status_code, 302)
        self.assertNotEqual(response.url, reverse("site_settings"))

    def test_platform_superadmin_can_manage_default_enterprise(self):
        user = self.create_user("root@example.com", is_staff=True, is_superuser=True)
        self.client.force_login(user)

        response = self.client.get(reverse("site_settings"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["enterprise"], Enterprise.get_default())

    def test_posted_foreign_enterprise_id_does_not_change_other_enterprise(self):
        user, own = self.login_member(EnterpriseMembership.Role.OWNER)
        foreign = self.make_enterprise("foreign-company")
        EnterpriseMembership.objects.create(
            enterprise=foreign, user=user, role=EnterpriseMembership.Role.OWNER
        )
        session = self.client.session
        session[ACTIVE_ENTERPRISE_SESSION_KEY] = own.pk
        session.save()

        response = self.client.post(
            reverse("site_settings"),
            {
                "action": "identity_settings",
                "enterprise_id": foreign.pk,
                "legal_name": "Own Updated SA",
                "display_name": "Own Updated",
                "slug": own.slug,
                "telephone": "",
                "support_email": "",
                "address": "",
                "currency": "HTG",
            },
        )

        self.assertRedirects(response, reverse("site_settings"))
        own.refresh_from_db()
        foreign.refresh_from_db()
        self.assertEqual(own.display_name, "Own Updated")
        self.assertEqual(foreign.display_name, "Foreign-Company")

