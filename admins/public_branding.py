"""Short-lived cache for anonymous default-enterprise branding only."""
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from enterprises.models import Enterprise, EnterpriseSettings
from .models import HomeBanner


PUBLIC_BRANDING_CACHE_KEY = "easywallet:public-branding:v1"


def _load_public_branding():
    enterprise = Enterprise.get_default()
    site_settings = EnterpriseSettings.for_enterprise(enterprise)
    # Keep future candidates so their publication starts/ends on schedule,
    # even when the process-local cache has not yet expired.
    candidates = list(
        HomeBanner.objects.filter(enterprise=enterprise, is_active=True)
        .order_by("order", "-created_at")
    )
    return enterprise, site_settings, candidates


def get_public_branding():
    timeout = getattr(settings, "PUBLIC_BRANDING_CACHE_SECONDS", 15)
    if timeout > 0 and not transaction.get_connection().in_atomic_block:
        bundle = cache.get_or_set(
            PUBLIC_BRANDING_CACHE_KEY, _load_public_branding, timeout=timeout
        )
    else:
        # Never share state read inside a transaction that could roll back.
        bundle = _load_public_branding()
    enterprise, site_settings, candidates = bundle
    now = timezone.now()
    banners = [
        banner for banner in candidates
        if (banner.publish_from is None or banner.publish_from <= now)
        and (banner.publish_until is None or banner.publish_until >= now)
    ][:8]
    return enterprise, site_settings, banners
