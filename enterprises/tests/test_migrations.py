from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class EnterpriseCompatibilityMigrationTests(TransactionTestCase):
    reset_sequences = True

    migrate_from = [
        ("admins", "0012_rename_admins_syst_recipie_2ca7d5_idx_admins_syst_recipie_286005_idx"),
        ("enterprises", None),
    ]
    migrate_to = [("admins", "0013_homebanner_enterprise")]
    old_state_targets = [
        ("accounts", "0017_profile_blacklist_reason_profile_internal_notes_and_more"),
        ("admins", "0012_rename_admins_syst_recipie_2ca7d5_idx_admins_syst_recipie_286005_idx"),
    ]

    def test_legacy_settings_memberships_and_banners_are_backfilled(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        old_apps = executor.loader.project_state(self.old_state_targets).apps
        User = old_apps.get_model("accounts", "User")
        Profile = old_apps.get_model("accounts", "Profile")
        SiteSettings = old_apps.get_model("admins", "SiteSettings")
        HomeBanner = old_apps.get_model("admins", "HomeBanner")

        user = User.objects.create(
            email="legacy-admin@example.com",
            telephone="00000000",
            nif_or_cin="LEGACY",
            password="unused",
        )
        Profile.objects.update_or_create(
            user_id=user.pk,
            defaults={"type": "ADMIN", "access_sections": ["admin_settings"]},
        )
        SiteSettings.objects.create(
            site_name="Legacy Wallet",
            support_email="legacy@example.com",
            primary_color="#123456",
        )
        banner = HomeBanner.objects.create(
            title="Legacy banner",
            image="home_banners/legacy.png",
        )

        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_to)
        new_apps = executor.loader.project_state(self.migrate_to).apps
        Enterprise = new_apps.get_model("enterprises", "Enterprise")
        EnterpriseMembership = new_apps.get_model("enterprises", "EnterpriseMembership")
        EnterpriseSettings = new_apps.get_model("enterprises", "EnterpriseSettings")
        MigratedBanner = new_apps.get_model("admins", "HomeBanner")

        enterprise = Enterprise.objects.get(is_default=True)
        settings_obj = EnterpriseSettings.objects.get(enterprise=enterprise)
        membership = EnterpriseMembership.objects.get(enterprise=enterprise, user_id=user.pk)
        migrated_banner = MigratedBanner.objects.get(pk=banner.pk)

        self.assertEqual(settings_obj.site_name, "Legacy Wallet")
        self.assertEqual(settings_obj.primary_color, "#123456")
        self.assertEqual(membership.role, "ADMIN")
        self.assertEqual(membership.access_sections, ["admin_settings"])
        self.assertEqual(migrated_banner.enterprise_id, enterprise.pk)

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

