from django.conf import settings
from django.db import models


class Enterprise(models.Model):
    legal_name = models.CharField(max_length=180)
    display_name = models.CharField(max_length=180)
    slug = models.SlugField(max_length=180, unique=True)
    telephone = models.CharField(max_length=50, blank=True, default="")
    support_email = models.EmailField(blank=True, default="")
    address = models.CharField(max_length=255, blank=True, default="")
    currency = models.CharField(max_length=10, default="HTG")
    is_active = models.BooleanField(default=True)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_name", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_default"],
                condition=models.Q(is_default=True),
                name="single_default_enterprise",
            )
        ]

    def __str__(self):
        return self.display_name

    def save(self, *args, **kwargs):
        creating = self._state.adding
        super().save(*args, **kwargs)
        if creating:
            EnterpriseSettings.objects.get_or_create(
                enterprise=self,
                defaults={"site_name": self.display_name},
            )

    @classmethod
    def get_default(cls):
        enterprise = cls.objects.filter(is_default=True, is_active=True).first()
        if enterprise is None:
            enterprise = cls.objects.filter(is_active=True).order_by("pk").first()
        if enterprise is None:
            enterprise = cls.objects.create(
                legal_name="Colbert Auto Parts",
                display_name="Colbert Auto Parts",
                slug="colbert-auto-parts",
                is_default=True,
            )
        return enterprise


class EnterpriseMembership(models.Model):
    class Role(models.TextChoices):
        CLIENT = "CLIENT", "Client"
        OWNER = "OWNER", "Proprietaire"
        ADMIN = "ADMIN", "Administrateur"
        MANAGER = "MANAGER", "Gestionnaire"
        CASHIER = "CASHIER", "Caissier(ere)"
        ACCOUNTANT = "ACCOUNTANT", "Comptable"
        AGENT = "AGENT", "Agent"

    enterprise = models.ForeignKey(
        Enterprise,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="enterprise_memberships",
    )
    role = models.CharField(max_length=20, choices=Role.choices)
    access_sections = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["enterprise_id", "user_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["enterprise", "user"],
                name="unique_enterprise_membership",
            )
        ]

    def __str__(self):
        return f"{self.user} - {self.enterprise} ({self.role})"


class EnterpriseSettings(models.Model):
    class AppearanceMode(models.TextChoices):
        LIGHT = "light", "Clair"
        DARK = "dark", "Sombre"

    enterprise = models.OneToOneField(
        Enterprise,
        on_delete=models.CASCADE,
        related_name="settings",
    )
    site_name = models.CharField(max_length=120, default="Colbert Auto Parts")
    support_email = models.EmailField(blank=True, default="")
    support_telephone = models.CharField(max_length=50, blank=True, default="")
    logo = models.ImageField(upload_to="enterprises/logos/", blank=True, null=True)
    favicon = models.ImageField(upload_to="enterprises/favicons/", blank=True, null=True)
    hero_image = models.ImageField(upload_to="enterprises/heroes/", blank=True, null=True)
    primary_color = models.CharField(max_length=20, default="#00b8cc")
    secondary_color = models.CharField(max_length=20, default="#11120f")
    heading_text_color = models.CharField(max_length=20, default="#f8fafc")
    body_text_color = models.CharField(max_length=20, default="#e5e7eb")
    muted_text_color = models.CharField(max_length=20, default="#a7adba")
    sidebar_background_color = models.CharField(max_length=20, default="#070806")
    sidebar_text_color = models.CharField(max_length=20, default="#f8fafc")
    appearance_mode = models.CharField(
        max_length=10,
        choices=AppearanceMode.choices,
        default=AppearanceMode.DARK,
    )
    withdrawals_allowed_after_days = models.PositiveIntegerField(default=1)
    help_document = models.FileField(upload_to="enterprises/docs/", blank=True, null=True)
    policy_client_document = models.FileField(
        upload_to="enterprises/docs/policies/clients/", blank=True, null=True
    )
    policy_agent_document = models.FileField(
        upload_to="enterprises/docs/policies/agents/", blank=True, null=True
    )
    policy_admin_document = models.FileField(
        upload_to="enterprises/docs/policies/admins/", blank=True, null=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Parametre antrepriz"
        verbose_name_plural = "Parametres antrepriz"

    def __str__(self):
        return self.site_name

    @classmethod
    def for_enterprise(cls, enterprise):
        settings_obj, _ = cls.objects.get_or_create(
            enterprise=enterprise,
            defaults={"site_name": enterprise.display_name},
        )
        return settings_obj

