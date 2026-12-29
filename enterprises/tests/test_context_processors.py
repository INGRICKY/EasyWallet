from django.contrib.auth.models import AnonymousUser
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, TestCase
from django.template.loader import render_to_string
from django.urls import reverse

from accounts.models import User
from admins.context_processors import global_site_context
from enterprises.models import Enterprise, EnterpriseMembership, EnterpriseSettings


class EnterpriseBrandingContextTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def create_user(self, email="member@example.com"):
        return User.objects.create_user(
            email=email,
            password="pass1234",
            first_name="Jean",
            last_name="Member",
            telephone="00000000",
            nif_or_cin=email.split("@")[0].upper(),
        )

    def enterprise(self, slug, site_name, primary_color):
        enterprise = Enterprise.objects.create(
            legal_name=site_name,
            display_name=site_name,
            slug=slug,
        )
        settings_obj = EnterpriseSettings.for_enterprise(enterprise)
        settings_obj.site_name = site_name
        settings_obj.primary_color = primary_color
        settings_obj.help_document = SimpleUploadedFile(
            f"{slug}-guide.pdf", b"guide", content_type="application/pdf"
        )
        settings_obj.save()
        return enterprise

    def request_for(self, enterprise, email):
        request = self.factory.get("/")
        request.user = self.create_user(email)
        request.enterprise = enterprise
        request.enterprise_membership = None
        return request

    def test_each_active_enterprise_gets_its_own_branding_and_documents(self):
        alpha = self.enterprise("alpha", "Alpha Finance", "#112233")
        beta = self.enterprise("beta", "Beta Savings", "#445566")

        alpha_context = global_site_context(self.request_for(alpha, "alpha@example.com"))
        beta_context = global_site_context(self.request_for(beta, "beta@example.com"))

        self.assertEqual(alpha_context["enterprise"], alpha)
        self.assertEqual(alpha_context["site_settings"].site_name, "Alpha Finance")
        self.assertEqual(alpha_context["theme_palette"]["primary_color"], "#d8a933")
        self.assertIn("alpha-guide", alpha_context["topbar_documents_preview"][0]["url"])
        self.assertEqual(beta_context["enterprise"], beta)
        self.assertEqual(beta_context["site_settings"].site_name, "Beta Savings")
        self.assertEqual(beta_context["theme_palette"]["primary_color"], "#d8a933")
        self.assertIn("beta-guide", beta_context["topbar_documents_preview"][0]["url"])

    def test_anonymous_request_without_enterprise_uses_default_branding(self):
        default = Enterprise.get_default()
        default_settings = EnterpriseSettings.for_enterprise(default)
        default_settings.site_name = "EasyWallet Default"
        default_settings.save(update_fields=["site_name"])
        request = self.factory.get("/")
        request.user = AnonymousUser()
        request.enterprise = None

        context = global_site_context(request)

        self.assertEqual(context["enterprise"], default)
        self.assertEqual(context["site_settings"].site_name, "EasyWallet Default")

    def test_authenticated_user_without_active_enterprise_gets_no_enterprise_documents(self):
        default = Enterprise.get_default()
        settings_obj = EnterpriseSettings.for_enterprise(default)
        settings_obj.help_document.name = "enterprises/docs/private-guide.pdf"
        settings_obj.save(update_fields=["help_document"])
        request = self.factory.get("/")
        request.user = self.create_user("no-membership@example.com")
        request.enterprise = None

        context = global_site_context(request)

        self.assertEqual(context["topbar_documents_preview"], [])
        self.assertFalse(context["has_active_enterprise"])

    def test_templates_render_enterprise_logo_and_favicon(self):
        enterprise = Enterprise.objects.create(
            legal_name="Alpha Finance", display_name="Alpha Finance", slug="alpha"
        )
        settings_obj = EnterpriseSettings.for_enterprise(enterprise)
        settings_obj.logo.name = "enterprises/logos/alpha.png"
        settings_obj.favicon.name = "enterprises/favicons/alpha.ico"
        settings_obj.save(update_fields=["logo", "favicon"])
        user = self.create_user("template@example.com")

        header = render_to_string(
            "partials/_header.html",
            {"site_settings": settings_obj, "user": user, "accessible_sections": []},
        )
        base = render_to_string(
            "home/base.html",
            {
                "site_settings": settings_obj,
                "user": user,
                "resolved_appearance_mode": "dark",
            },
        )

        self.assertIn("/media/enterprises/logos/alpha.png", header)
        self.assertIn("/media/enterprises/favicons/alpha.ico", base)

    def test_templates_render_easywallet_fallback_assets_without_uploads(self):
        enterprise = Enterprise.objects.create(
            legal_name="No Uploads", display_name="No Uploads", slug="no-uploads"
        )
        settings_obj = EnterpriseSettings.for_enterprise(enterprise)
        user = self.create_user("fallback@example.com")

        header = render_to_string(
            "partials/_header.html",
            {"site_settings": settings_obj, "user": user, "accessible_sections": []},
        )
        base = render_to_string(
            "home/base.html",
            {
                "site_settings": settings_obj,
                "user": user,
                "resolved_appearance_mode": "dark",
            },
        )

        self.assertIn("/static/assets/images/TF_icon.png", header)
        self.assertIn("/static/assets/images/TF_icon.png", base)

    def test_real_public_pages_render_default_enterprise_logo_and_hero(self):
        default = Enterprise.get_default()
        settings_obj = EnterpriseSettings.for_enterprise(default)
        settings_obj.logo.name = "enterprises/logos/default-logo.png"
        settings_obj.favicon.name = "enterprises/favicons/default.ico"
        settings_obj.hero_image.name = "enterprises/heroes/default-hero.jpg"
        settings_obj.save(update_fields=["logo", "favicon", "hero_image"])

        login_response = self.client.get("/accounts/login/")
        home_response = self.client.get("/")

        self.assertContains(login_response, "/media/enterprises/logos/default-logo.png")
        self.assertContains(login_response, "/media/enterprises/heroes/default-hero.jpg")
        self.assertContains(home_response, "/media/enterprises/logos/default-logo.png")
        self.assertContains(home_response, "/media/enterprises/heroes/default-hero.jpg")

    def test_header_renders_switcher_for_multiple_active_memberships(self):
        user = self.create_user("multi@example.com")
        alpha = Enterprise.objects.create(legal_name="Alpha", display_name="Alpha", slug="alpha")
        beta = Enterprise.objects.create(legal_name="Beta", display_name="Beta", slug="beta")
        for enterprise in (alpha, beta):
            EnterpriseMembership.objects.create(
                enterprise=enterprise,
                user=user,
                role=EnterpriseMembership.Role.CLIENT,
            )
        request = self.factory.get("/")
        request.user = user
        request.enterprise = alpha
        request.enterprise_membership = user.enterprise_memberships.get(enterprise=alpha)
        context = global_site_context(request)
        context.update({"request": request, "user": user})

        header = render_to_string("partials/_header.html", context)

        self.assertIn(reverse("enterprise_switch"), header)
        self.assertIn("Alpha", header)
        self.assertIn("Beta", header)

