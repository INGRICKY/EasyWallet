"""The anonymous cache must not expose inactive or unscheduled banners."""
from unittest.mock import patch

from django.core.cache import cache
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from enterprises.models import Enterprise, EnterpriseSettings
from .models import HomeBanner
from .public_branding import PUBLIC_BRANDING_CACHE_KEY, get_public_branding


@override_settings(PUBLIC_BRANDING_CACHE_SECONDS=15)
class PublicBrandingCacheTests(TransactionTestCase):
    def setUp(self):
        cache.delete(PUBLIC_BRANDING_CACHE_KEY)
        self.enterprise = Enterprise.get_default()
        self.settings_obj = EnterpriseSettings.for_enterprise(self.enterprise)
        self.now = timezone.now()

    def tearDown(self):
        cache.delete(PUBLIC_BRANDING_CACHE_KEY)

    def make_banner(self, title, **kwargs):
        return HomeBanner.objects.create(
            enterprise=self.enterprise, title=title,
            image="home_banners/test.png", **kwargs
        )

    def test_cache_hits_avoid_queries_and_keep_publication_schedule(self):
        live = self.make_banner("Live", order=1,
                                publish_until=self.now + timezone.timedelta(seconds=5))
        future = self.make_banner("Future", order=2,
                                  publish_from=self.now + timezone.timedelta(seconds=5))
        self.make_banner("Inactive", is_active=False)
        self.make_banner("Expired", publish_until=self.now - timezone.timedelta(days=1))
        with patch("admins.public_branding.timezone.now", return_value=self.now):
            _, _, banners = get_public_branding()
            self.assertEqual([b.pk for b in banners], [live.pk])
        with patch("admins.public_branding.timezone.now",
                   return_value=self.now + timezone.timedelta(seconds=6)):
            with self.assertNumQueries(0):
                _, _, banners = get_public_branding()
            self.assertEqual([b.pk for b in banners], [future.pk])

    def test_committed_settings_and_banner_edits_invalidate_cache(self):
        get_public_branding()
        self.settings_obj.site_name = "Updated public brand"
        self.settings_obj.save(update_fields=["site_name"])
        _, settings_obj, _ = get_public_branding()
        self.assertEqual(settings_obj.site_name, "Updated public brand")
        banner = self.make_banner("New")
        _, _, banners = get_public_branding()
        self.assertIn(banner.pk, [b.pk for b in banners])
        banner.delete()
        _, _, banners = get_public_branding()
        self.assertNotIn("New", [b.title for b in banners])
