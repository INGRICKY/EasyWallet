from django.db import models
from django.conf import settings
from django.utils import timezone
from django.utils.crypto import get_random_string


class HomeBanner(models.Model):
    enterprise = models.ForeignKey(
        "enterprises.Enterprise",
        on_delete=models.CASCADE,
        related_name="home_banners",
    )
    title = models.CharField(max_length=200)
    subtitle = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to='home_banners/')
    mobile_image = models.ImageField(upload_to='home_banners/mobile/', blank=True, null=True)
    image_alt = models.CharField(max_length=180, blank=True)
    primary_button_label = models.CharField(max_length=80, blank=True)
    primary_button_url = models.CharField(max_length=255, blank=True)
    secondary_button_label = models.CharField(max_length=80, blank=True)
    secondary_button_url = models.CharField(max_length=255, blank=True)
    order = models.PositiveIntegerField(default=0)
    publish_from = models.DateTimeField(blank=True, null=True)
    publish_until = models.DateTimeField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "-created_at"]

    @property
    def publication_status(self):
        now = timezone.now()
        if not self.is_active:
            return 'inactive'
        if self.publish_from and now < self.publish_from:
            return 'scheduled'
        if self.publish_until and now > self.publish_until:
            return 'expired'
        return 'live'

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.publish_from and self.publish_until and self.publish_until <= self.publish_from:
            raise ValidationError({'publish_until': 'La fin de publication doit etre posterieure au debut.'})

    def __str__(self):
        return self.title


class AppearanceMode(models.TextChoices):
    LIGHT = "light", "Clair"
    DARK = "dark", "Sombre"


class SiteSettings(models.Model):
    site_name = models.CharField(max_length=120, default="EasyWallet")
    support_email = models.EmailField(blank=True)
    logo = models.ImageField(upload_to="site/", blank=True, null=True)
    hero_image = models.ImageField(upload_to="site/", blank=True, null=True)
    primary_color = models.CharField(max_length=20, default="#d8a933")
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
    help_document = models.FileField(upload_to="site/docs/", blank=True, null=True)
    policy_document = models.FileField(upload_to="site/docs/", blank=True, null=True)
    policy_client_document = models.FileField(upload_to="site/docs/policies/clients/", blank=True, null=True)
    policy_agent_document = models.FileField(upload_to="site/docs/policies/agents/", blank=True, null=True)
    policy_admin_document = models.FileField(upload_to="site/docs/policies/admins/", blank=True, null=True)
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

class NotificationCategory(models.TextChoices):
    TRANSACTION = "transaction", "Transaction"
    SECURITY = "security", "Securite"
    KYC = "kyc", "KYC"
    PAYROLL = "payroll", "Payroll"
    SYSTEM = "system", "Systeme"
    INCIDENT = "incident", "Incident"
    MAINTENANCE = "maintenance", "Maintenance"
    INFORMATION = "information", "Information"


class NotificationSeverity(models.TextChoices):
    INFO = "info", "Info"
    SUCCESS = "success", "Succes"
    WARNING = "warning", "Attention"
    CRITICAL = "critical", "Critique"


class SystemNotification(models.Model):
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="easywallet_notifications")
    category = models.CharField(max_length=24, choices=NotificationCategory.choices, default=NotificationCategory.INFORMATION)
    severity = models.CharField(max_length=16, choices=NotificationSeverity.choices, default=NotificationSeverity.INFO)
    title = models.CharField(max_length=180)
    message = models.TextField()
    source = models.CharField(max_length=120, blank=True)
    action_url = models.CharField(max_length=300, blank=True)
    is_read = models.BooleanField(default=False)
    is_archived = models.BooleanField(default=False)
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["recipient", "is_read", "created_at"])]

    def __str__(self):
        return self.title


class IncidentPriority(models.TextChoices):
    LOW = "low", "Faible"
    MEDIUM = "medium", "Moyenne"
    HIGH = "high", "Haute"
    CRITICAL = "critical", "Critique"


class IncidentStatus(models.TextChoices):
    OPEN = "open", "Ouvert"
    IN_PROGRESS = "in_progress", "En cours"
    RESOLVED = "resolved", "Resolu"
    CLOSED = "closed", "Ferme"


class Incident(models.Model):
    reference = models.CharField(max_length=24, unique=True, editable=False)
    title = models.CharField(max_length=180)
    category = models.CharField(max_length=80, default="Systeme")
    description = models.TextField()
    priority = models.CharField(max_length=16, choices=IncidentPriority.choices, default=IncidentPriority.MEDIUM)
    status = models.CharField(max_length=20, choices=IncidentStatus.choices, default=IncidentStatus.OPEN)
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="reported_incidents")
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_incidents")
    resolution_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def save(self, *args, **kwargs):
        if not self.reference:
            self.reference = "INC-" + timezone.now().strftime("%Y%m%d") + "-" + get_random_string(5).upper()
        if self.status in {IncidentStatus.RESOLVED, IncidentStatus.CLOSED} and not self.resolved_at:
            self.resolved_at = timezone.now()
        elif self.status not in {IncidentStatus.RESOLVED, IncidentStatus.CLOSED}:
            self.resolved_at = None
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.reference} - {self.title}"
