from django.db import models
from django.utils.translation import gettext_lazy as _


class HomeBanner(models.Model):
    title = models.CharField(max_length=200)
    subtitle = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to='home_banners/')
    primary_button_label = models.CharField(max_length=80, blank=True)
    primary_button_url = models.CharField(max_length=255, blank=True)
    secondary_button_label = models.CharField(max_length=80, blank=True)
    secondary_button_url = models.CharField(max_length=255, blank=True)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "-created_at"]

    def __str__(self):
        return self.title


class AppearanceMode(models.TextChoices):
    LIGHT = "light", _("Clair")
    DARK = "dark", _("Sombre")


class SiteSettings(models.Model):
    site_name = models.CharField(max_length=120, default="SuCash")
    support_email = models.EmailField(blank=True)
    logo = models.ImageField(upload_to="site/", blank=True, null=True)
    hero_image = models.ImageField(upload_to="site/", blank=True, null=True)
    primary_color = models.CharField(max_length=20, default="#1fb5ac")
    secondary_color = models.CharField(max_length=20, default="#17384f")
    heading_text_color = models.CharField(max_length=20, default="#17384f")
    body_text_color = models.CharField(max_length=20, default="#2f3c4d")
    muted_text_color = models.CharField(max_length=20, default="#5f6b7a")
    sidebar_background_color = models.CharField(max_length=20, default="#17384f")
    sidebar_text_color = models.CharField(max_length=20, default="#e5eefb")
    appearance_mode = models.CharField(
        max_length=10,
        choices=AppearanceMode.choices,
        default=AppearanceMode.LIGHT,
    )
    default_language = models.CharField(max_length=5, default="ht")
    withdrawals_allowed_after_days = models.PositiveIntegerField(default=1)
    help_document = models.FileField(upload_to="site/docs/", blank=True, null=True)
    policy_document = models.FileField(upload_to="site/docs/", blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Parametre du site"
        verbose_name_plural = "Parametres du site"

    def __str__(self):
        return self.site_name

    @classmethod
    def get_solo(cls):
        settings_obj = cls.objects.order_by("pk").first()
        if settings_obj is None:
            settings_obj = cls.objects.create()
        return settings_obj
