import json

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.models import ProfileType
from savings.models import PassbookPrintedEntry, SavingPlans, Transaction
from savings.views import _can_access_plan

from .models import DeviceJob, DeviceWorkstationPreference
from .services import build_passbook_payload, normalize_installation_id, transition_device_job


BRIDGE_CONFIG = {
    "bridge_origin": "https://127.0.0.1:8766",
    "api_version_range": "1.x",
    "health_timeout_ms": 2000,
    "submit_timeout_ms": 15000,
    "max_rows": 40,
    "max_payload_bytes": 262144,
}


@login_required
def device_dashboard(request):
    profile = request.user.profile
    base_template = (
        "admins/base.html"
        if profile.type in {ProfileType.ADMIN, ProfileType.SUPERADMIN}
        else "agent/base.html"
    )
    return render(
        request,
        "devices/dashboard.html",
        {"base_template": base_template, "bridge_config": BRIDGE_CONFIG},
    )


def _json_body(request):
    if request.content_type != "application/json":
        raise ValidationError("JSON requis.")
    try:
        data = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ValidationError("JSON invalide.")
    if not isinstance(data, dict):
        raise ValidationError("Objet JSON requis.")
    return data


def _error(message, status=400, code="invalid_payload"):
    return JsonResponse({"ok": False, "error_code": code, "message": str(message)}, status=status)


@login_required
@require_POST
def save_workstation_preference(request):
    try:
        data = _json_body(request)
        installation_id = normalize_installation_id(data.get("installation_id"))
        preference, _ = DeviceWorkstationPreference.objects.update_or_create(
            user=request.user,
            installation_id=installation_id,
            defaults={
                "bridge_enabled": bool(data.get("bridge_enabled", True)),
                "selected_printer_id": str(data.get("selected_printer_id") or "")[:128],
                "selected_printer_name": str(data.get("selected_printer_name") or "")[:160],
            },
        )
        return JsonResponse({"ok": True, "installation_id": preference.installation_id})
    except ValidationError as exc:
        return _error(exc.messages[0])


@login_required
@require_POST
def create_passbook_job(request, plan_id):
    try:
        data = _json_body(request)
        installation_id = normalize_installation_id(data.get("installation_id"))
        plan = get_object_or_404(SavingPlans, pk=plan_id)
        if not _can_access_plan(request.user, plan):
            return _error("Acces refuse.", status=403, code="permission_denied")
        payload, snapshot, digest = build_passbook_payload(plan, request.user, installation_id)
        active_states = [
            DeviceJob.State.CREATED, DeviceJob.State.ACCEPTED,
            DeviceJob.State.PRINTING, DeviceJob.State.COMPLETED,
        ]
        job = DeviceJob.objects.filter(
            created_by=request.user,
            installation_id=installation_id,
            plan=plan,
            payload_digest=digest,
            state__in=active_states,
        ).first()
        created = job is None
        if created:
            try:
                with transaction.atomic():
                    job = DeviceJob.objects.create(
                        created_by=request.user, installation_id=installation_id,
                        plan=plan, row_snapshot=snapshot, payload_digest=digest,
                    )
            except IntegrityError:
                job = DeviceJob.objects.get(
                    created_by=request.user, installation_id=installation_id,
                    plan=plan, payload_digest=digest, state__in=active_states,
                )
                created = False
        payload.update({"django_job_id": str(job.pk), "idempotency_key": job.idempotency_key})
        return JsonResponse(
            {
                "ok": True,
                "django_job_id": str(job.pk),
                "idempotency_key": job.idempotency_key,
                "bridge_payload": payload,
                "update_url": reverse("device_job_update", args=[job.pk]),
                "confirm_url": reverse("device_passbook_job_confirm", args=[job.pk]),
                "state": job.state,
                "bridge_job_id": job.bridge_job_id,
            },
            status=201 if created else 200,
        )
    except ValidationError as exc:
        return _error(exc.messages[0])


@login_required
@require_POST
def update_device_job(request, job_id):
    # Do not disclose whether another operator's job exists.
    get_object_or_404(DeviceJob, pk=job_id, created_by=request.user)
    try:
        data = _json_body(request)
        state = data.get("state")
        error_code = str(data.get("error_code") or "")
        allowed_errors = {
            "", "unauthorized", "unsupported_version", "invalid_payload", "device_unavailable",
            "device_busy", "permission_denied", "print_failed", "timeout",
        }
        if error_code not in allowed_errors:
            raise ValidationError("Etat ou code d'erreur invalide.")
        descriptor = data.get("device_descriptor") or {}
        if not isinstance(descriptor, dict):
            raise ValidationError("Description appareil invalide.")
        job = transition_device_job(
            job_id, request.user, data.get("installation_id"), state,
            bridge_job_id=str(data.get("bridge_job_id") or "")[:128],
            error_code=error_code,
            descriptor=descriptor,
        )
        return JsonResponse({"ok": True, "state": job.state})
    except DeviceJob.DoesNotExist:
        return _error("Travail introuvable.", status=404, code="device_unavailable")
    except PermissionDenied as exc:
        return _error(str(exc), status=403, code="permission_denied")
    except ValidationError as exc:
        return _error(exc.messages[0])


@login_required
@require_POST
def confirm_passbook_device_job(request, job_id):
    with transaction.atomic():
        job = get_object_or_404(DeviceJob.objects.select_for_update(), pk=job_id, created_by=request.user)
        try:
            installation_id = normalize_installation_id(request.POST.get("installation_id"))
        except ValidationError as exc:
            return _error(exc.messages[0])
        if installation_id != job.installation_id:
            return _error("Ce travail appartient a un autre poste.", status=403, code="permission_denied")
        if job.state == DeviceJob.State.CONFIRMED:
            return redirect("saving_plan_passbook", pk=job.plan_id)
        if job.state != DeviceJob.State.COMPLETED or not job.plan_id:
            return _error("Le travail n'est pas termine.", status=409, code="device_unavailable")
        for row in job.row_snapshot:
            transaction_id = row.get("transaction_id")
            entry_index = row.get("entry_index")
            transaction_obj = Transaction.objects.filter(pk=transaction_id).first()
            if transaction_obj is None or not isinstance(entry_index, int) or entry_index < 0:
                continue
            PassbookPrintedEntry.objects.get_or_create(
                plan_id=job.plan_id,
                transaction=transaction_obj,
                entry_index=entry_index,
                defaults={"printed_by": request.user},
            )
        job.transition_to(DeviceJob.State.CONFIRMED)
    return redirect("saving_plan_passbook", pk=job.plan_id)

