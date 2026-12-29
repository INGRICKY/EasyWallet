from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from accounts.models import User
from admins.models import HomeBanner
from enterprises.models import Enterprise, EnterpriseMembership


class EnterpriseBannerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="owner@example.com",
            password="pass1234",
            first_name="Marie",
            last_name="Owner",
            telephone="00000000",
            nif_or_cin="OWNER",
        )
        self.own = Enterprise.objects.create(
            legal_name="Alpha", display_name="Alpha", slug="alpha"
        )
        self.foreign = Enterprise.objects.create(
            legal_name="Beta", display_name="Beta", slug="beta"
        )
        EnterpriseMembership.objects.create(
            enterprise=self.own,
            user=self.user,
            role=EnterpriseMembership.Role.OWNER,
        )
        self.client.force_login(self.user)

    def image(self, name="banner.png"):
        output = BytesIO()
        Image.new("RGB", (32, 16), "gold").save(output, format="PNG")
        return SimpleUploadedFile(name, output.getvalue(), content_type="image/png")

    def create_banner(self, enterprise, title, order=0, is_active=True):
        return HomeBanner.objects.create(
            enterprise=enterprise,
            title=title,
            image=self.image(f"{title}.png"),
            order=order,
            is_active=is_active,
        )

    def test_list_and_statistics_include_only_active_enterprise(self):
        own_banner = self.create_banner(self.own, "Own")
        self.create_banner(self.foreign, "Foreign")

        response = self.client.get(reverse("manage_home_banners"))

        self.assertEqual(list(response.context["banners"]), [own_banner])
        self.assertEqual(response.context["banner_stats"]["total"], 1)
        self.assertContains(response, "Own")
        self.assertNotContains(response, "Foreign")

    def test_create_assigns_enterprise_server_side(self):
        response = self.client.post(
            reverse("manage_home_banners"),
            {
                "action": "save",
                "enterprise": self.foreign.pk,
                "title": "New banner",
                "order": 3,
                "is_active": "on",
                "image": self.image(),
            },
        )

        self.assertRedirects(response, reverse("manage_home_banners"))
        banner = HomeBanner.objects.get(title="New banner")
        self.assertEqual(banner.enterprise, self.own)

    def test_edit_and_toggle_are_scoped_to_active_enterprise(self):
        own_banner = self.create_banner(self.own, "Own")
        foreign_banner = self.create_banner(self.foreign, "Foreign")

        edit_response = self.client.post(
            reverse("manage_home_banners"),
            {
                "action": "save",
                "banner_id": own_banner.pk,
                "title": "Own updated",
                "order": 0,
                "is_active": "on",
            },
        )
        toggle_response = self.client.post(
            reverse("manage_home_banners"),
            {"action": "toggle", "action_banner_id": own_banner.pk},
        )
        foreign_response = self.client.get(
            reverse("manage_home_banners"), {"edit": foreign_banner.pk}
        )

        self.assertRedirects(edit_response, reverse("manage_home_banners"))
        self.assertRedirects(toggle_response, reverse("manage_home_banners"))
        own_banner.refresh_from_db()
        self.assertEqual(own_banner.title, "Own updated")
        self.assertFalse(own_banner.is_active)
        self.assertEqual(foreign_response.status_code, 404)

    def test_duplicate_stays_in_enterprise_and_uses_enterprise_order(self):
        source = self.create_banner(self.own, "Own", order=4)
        self.create_banner(self.foreign, "Foreign", order=40)

        response = self.client.post(
            reverse("manage_home_banners"),
            {"action": "duplicate", "action_banner_id": source.pk},
        )

        self.assertRedirects(response, reverse("manage_home_banners"))
        duplicate = HomeBanner.objects.get(enterprise=self.own, title="Own - Copie")
        self.assertEqual(duplicate.order, 2)
        self.assertFalse(duplicate.is_active)

    def test_cross_tenant_toggle_and_delete_return_404_without_changes(self):
        foreign_banner = self.create_banner(self.foreign, "Foreign")

        toggle_response = self.client.post(
            reverse("manage_home_banners"),
            {"action": "toggle", "action_banner_id": foreign_banner.pk},
        )
        delete_response = self.client.post(
            reverse("delete_home_banner", args=[foreign_banner.pk])
        )

        self.assertEqual(toggle_response.status_code, 404)
        self.assertEqual(delete_response.status_code, 404)
        foreign_banner.refresh_from_db()
        self.assertTrue(foreign_banner.is_active)

