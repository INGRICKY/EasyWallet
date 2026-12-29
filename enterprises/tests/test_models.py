from django.db import IntegrityError, transaction
from django.test import TestCase

from accounts.models import User
from enterprises.models import Enterprise, EnterpriseMembership, EnterpriseSettings


class EnterpriseModelTests(TestCase):
    def create_user(self, email="owner@example.com"):
        return User.objects.create_user(
            email=email,
            password="pass1234",
            first_name="Marie",
            last_name="Owner",
            telephone="00000000",
            nif_or_cin=email.split("@")[0].upper(),
        )

    def test_enterprise_slug_is_unique(self):
        Enterprise.objects.create(legal_name="Alpha SA", display_name="Alpha", slug="alpha")

        with self.assertRaises(IntegrityError), transaction.atomic():
            Enterprise.objects.create(legal_name="Other Alpha", display_name="Other", slug="alpha")

    def test_user_has_only_one_membership_per_enterprise(self):
        user = self.create_user()
        enterprise = Enterprise.objects.create(
            legal_name="Alpha SA", display_name="Alpha", slug="alpha"
        )
        EnterpriseMembership.objects.create(
            enterprise=enterprise,
            user=user,
            role=EnterpriseMembership.Role.OWNER,
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            EnterpriseMembership.objects.create(
                enterprise=enterprise,
                user=user,
                role=EnterpriseMembership.Role.ADMIN,
            )

    def test_creating_enterprise_automatically_creates_default_settings(self):
        enterprise = Enterprise.objects.create(
            legal_name="Alpha SA", display_name="Alpha", slug="alpha"
        )

        settings_obj = EnterpriseSettings.objects.get(enterprise=enterprise)
        self.assertEqual(settings_obj.site_name, "Alpha")
        self.assertEqual(settings_obj.primary_color, "#d8a933")
        self.assertEqual(settings_obj.appearance_mode, "dark")
        self.assertEqual(settings_obj.withdrawals_allowed_after_days, 1)

    def test_for_enterprise_returns_settings_and_repairs_missing_row(self):
        enterprise = Enterprise.objects.create(
            legal_name="Alpha SA", display_name="Alpha", slug="alpha"
        )
        EnterpriseSettings.objects.filter(enterprise=enterprise).delete()

        settings_obj = EnterpriseSettings.for_enterprise(enterprise)

        self.assertEqual(settings_obj.enterprise, enterprise)
        self.assertEqual(settings_obj.site_name, "Alpha")

    def test_enterprise_cannot_have_duplicate_settings(self):
        enterprise = Enterprise.objects.create(
            legal_name="Alpha SA", display_name="Alpha", slug="alpha"
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            EnterpriseSettings.objects.create(enterprise=enterprise, site_name="Duplicate")

    def test_get_default_returns_marked_enterprise(self):
        Enterprise.objects.create(
            legal_name="Alpha SA", display_name="Alpha", slug="alpha"
        )
        default = Enterprise.objects.get(is_default=True)

        self.assertEqual(Enterprise.get_default(), default)

