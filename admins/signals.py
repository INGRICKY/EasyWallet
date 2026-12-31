"""Invalidate the local anonymous branding cache after committed edits."""
from django.core.cache import cache
from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from enterprises.models import Enterprise, EnterpriseSettings
from .models import HomeBanner
from .public_branding import PUBLIC_BRANDING_CACHE_KEY


@receiver(post_save, sender=Enterprise)
@receiver(post_save, sender=EnterpriseSettings)
@receiver(post_save, sender=HomeBanner)
@receiver(post_delete, sender=Enterprise)
@receiver(post_delete, sender=EnterpriseSettings)
@receiver(post_delete, sender=HomeBanner)
def invalidate_public_branding(sender, using, **kwargs):
    transaction.on_commit(
        lambda: cache.delete(PUBLIC_BRANDING_CACHE_KEY), using=using
    )
