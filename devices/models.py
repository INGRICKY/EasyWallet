import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q


installation_id_validator = RegexValidator(
    regex=r"^[A-Za-z0-9_-]{16,64}$",
    message="Identifiant de poste invalide.",
)


class DeviceWorkstationPreference(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="device_workstation_preferences",
    )
    installation_id = models.CharField(max_length=64, validators=[installation_id_validator])
    bridge_enabled = models.BooleanField(default=True)
    selected_printer_id = models.CharField(max_length=128, blank=True, default="")
    selected_printer_name = models.CharField(max_length=160, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "installation_id"],
                name="uniq_device_preference_user_installation",
            )
        ]


class DeviceJob(models.Model):
    class JobType(models.TextChoices):
        PASSBOOK_PRINT = "passbook_print", "Impression livret"

    class State(models.TextChoices):
        CREATED = "created", "Cree"
        ACCEPTED = "accepted", "Accepte"
        PRINTING = "printing", "Impression"
        COMPLETED = "completed", "Termine"
        FAILED = "failed", "Echoue"
        UNKNOWN = "unknown", "Inconnu"
        CONFIRMED = "confirmed", "Confirme"

    ALLOWED_TRANSITIONS = {
        State.CREATED: {State.ACCEPTED, State.FAILED, State.UNKNOWN},
        State.ACCEPTED: {State.PRINTING, State.COMPLETED, State.FAILED, State.UNKNOWN},
        State.PRINTING: {State.COMPLETED, State.FAILED, State.UNKNOWN},
        State.COMPLETED: {State.CONFIRMED},
        State.FAILED: set(),
        State.UNKNOWN: set(),
        State.CONFIRMED: set(),
    }

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="device_jobs",
    )
    installation_id = models.CharField(max_length=64, validators=[installation_id_validator])
    job_type = models.CharField(
        max_length=32,
        choices=JobType.choices,
        default=JobType.PASSBOOK_PRINT,
    )
    state = models.CharField(max_length=16, choices=State.choices, default=State.CREATED)
    plan = models.ForeignKey(
        "savings.SavingPlans",
        on_delete=models.CASCADE,
        related_name="device_jobs",
        null=True,
        blank=True,
    )
    row_snapshot = models.JSONField(default=list)
    payload_digest = models.CharField(max_length=64)
    idempotency_key = models.CharField(max_length=64, unique=True, default=uuid.uuid4)
    bridge_job_id = models.CharField(max_length=128, blank=True, default="")
    device_descriptor = models.JSONField(default=dict, blank=True)
    error_code = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    IMMUTABLE_FIELDS = ("row_snapshot", "payload_digest", "idempotency_key")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["created_by", "installation_id", "plan", "payload_digest"],
                condition=Q(state__in=["created", "accepted", "printing", "completed"]),
                name="uniq_active_device_print_snapshot",
            )
        ]

    def save(self, *args, **kwargs):
        if self.pk and not self._state.adding:
            original = type(self).objects.filter(pk=self.pk).values(*self.IMMUTABLE_FIELDS).first()
            if original:
                changed = any(getattr(self, field) != original[field] for field in self.IMMUTABLE_FIELDS)
                if changed:
                    raise ValidationError("Le contenu immuable du travail ne peut pas etre modifie.")
        self.full_clean(exclude=["plan"])
        return super().save(*args, **kwargs)

    def transition_to(self, new_state, *, bridge_job_id="", error_code=""):
        from django.utils import timezone

        allowed = self.ALLOWED_TRANSITIONS.get(self.state, set())
        if new_state not in allowed:
            raise ValidationError(f"Transition invalide: {self.state} -> {new_state}.")
        self.state = new_state
        if bridge_job_id:
            self.bridge_job_id = bridge_job_id
        self.error_code = error_code
        fields = ["state", "bridge_job_id", "error_code", "updated_at"]
        if new_state == self.State.COMPLETED:
            self.completed_at = timezone.now()
            fields.append("completed_at")
        if new_state == self.State.CONFIRMED:
            self.confirmed_at = timezone.now()
            fields.append("confirmed_at")
        self.save(update_fields=fields)

