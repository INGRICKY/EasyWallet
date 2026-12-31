from decimal import Decimal
from functools import wraps
from datetime import datetime, timedelta
from PIL import Image, ImageStat
import json
import csv

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
import base64
from django.db import transaction as db_transaction
from django.db.models import Count, Prefetch, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import resolve
from django.utils import timezone
from django.utils.crypto import get_random_string
from django.http import JsonResponse, HttpResponse
from django.views.decorators.http import require_POST

from agent.models import AgentInfo, Status as AgentStatus
User = get_user_model()
from savings.models import (
    Deposit,
    Pocket,
    PocketAdmin,
    SavingAccount,
    SavingPlans,
    Status,
    Transaction,
    Transfer,
    TansactionType,
    PlanConfiguration,
    UserFee,
    Withdrawal,
    AgentPayroll,
    PayrollEntry,
    PayrollEventType,
    PayrollRole,
    PayrollStatus,
    PassbookPrintedEntry,
    PassbookPrinterSettings,
    SAVINGS_TYPE_CHOICES,
    credit_agent_pocket,
)
from savings.forms import PocketForm, PlanConfigurationForm
from savings.views import (
    get_next_payable_days,
    get_plan_day_statuses,
    get_withdrawable_paid_days,
    normalize_withdrawal_mode,
    sync_plan_balance,
    _build_passbook_entries,
    _passbook_print_pages,
    WITHDRAWAL_MODE_DIRECT,
    WITHDRAWAL_MODE_LABELS,
)
from .forms import AccessControlForm, HomeBannerForm, RoleAssignmentForm, SiteSettingsForm
from .models import HomeBanner, SiteSettings, SystemNotification, Incident, IncidentPriority, IncidentStatus, NotificationSeverity
from enterprises.forms import EnterpriseBrandingForm, EnterpriseIdentityForm, EnterpriseOperationsForm
from enterprises.models import EnterpriseMembership, EnterpriseSettings

from accounts.models import EmployeeStatus, ProfileType, Profile, AccountSignatory, BiometricCredential, UserCode
from accounts.views import _webauthn_server, _webauthn_creation_options_json, _webauthn_json_value, _store_biometric_credential
from fido2 import cbor
from fido2.cose import CoseKey
from fido2.webauthn import AttestedCredentialData


ADMIN_PANEL_ROLES = {ProfileType.ADMIN, ProfileType.SUPERADMIN}
ADMIN_ROUTE_SECTIONS = {
    "admin_space": "admin_space",
    "user_list": "admin_users",
    "client_list": "admin_clients",
    "client_create": "admin_clients",
    "admin_user_detail": "admin_users",
    "employee_create": "admin_agents",
    "agent_list": "admin_agents",
    "employee_payroll": "employee_payroll",
    "transaction_list": "admin_transactions",
    "transaction_print": "admin_transactions",
    "report_list": "admin_reports",
    "pocket_list": "admin_pockets",
    "create_pocket": "admin_pockets",
    "fund_pocket": "admin_transactions",
    "manage_plan_configurations": "admin_plans",
    "manage_home_banners": "admin_settings",
    "delete_home_banner": "admin_settings",
    "site_settings": "admin_settings",
    "admin_notifications": "notifications",
}


def _client_webauthn_credentials(client):
    credentials = []
    for credential in client.biometric_credentials.all():
        credentials.append(
            AttestedCredentialData.create(
                b"\x00" * 16,
                bytes(credential.credential_id),
                CoseKey.parse(cbor.decode(bytes(credential.public_key))),
            )
        )
    return credentials


def _webauthn_request_options_json(options):
    data = options if isinstance(options, dict) else dict(options)
    public_key = data.get("publicKey") or data.get("public_key") or data
    public_key = {str(key): value for key, value in public_key.items()}
    for old, new in {
        "allow_credentials": "allowCredentials",
        "user_verification": "userVerification",
        "rp_id": "rpId",
    }.items():
        if old in public_key and new not in public_key:
            public_key[new] = public_key.pop(old)
    return {"publicKey": _webauthn_json_value(public_key)}


def _validate_client_withdrawal_authorization(request, selected_user):
    if request.POST.get("operation") != "debit":
        return

    biometric_token = request.POST.get("client_biometric_token")
    session_key = f"client_withdrawal_bio_verified_{selected_user.pk}"
    if biometric_token and request.session.get(session_key) == biometric_token:
        request.session.pop(session_key, None)
        return

    if request.POST.get("photo_verified") == "1" and selected_user.identity_photo:
        return

    secret_code = (request.POST.get("secret_code") or "").strip()
    if secret_code:
        user_code = getattr(selected_user, "user_code", None)
        if user_code is not None and user_code.check_secret_code(secret_code):
            return

    raise ValidationError("Pou retrait, kliyan an dwe mete code sekre li oubyen mete dwet li sou biometric lan.")


def _credit_payroll_to_agent(payroll, actor_user=None):
    if payroll is None or payroll.credited_to_agent or float(payroll.amount or 0) <= 0:
        return payroll

    payroll.credited_to_agent = True
    payroll.save(update_fields=["credited_to_agent", "updated_at"])
    return payroll


def _can_manage_employee_payroll(user):
    profile = getattr(user, "profile", None)
    profile_type = getattr(profile, "type", None)
    return profile_type in {ProfileType.ADMIN, ProfileType.SUPERADMIN} or (
        profile_type == ProfileType.AGENT
        and getattr(profile, "employee_status", None) == EmployeeStatus.ACCOUNTANT
    )


def admin_panel_required(view_func):
    """Reserve les ecrans d'administration aux profils admin et superadmin."""

    @wraps(view_func)
    @login_required
    def _wrapped_view(request, *args, **kwargs):
        profile_type = getattr(getattr(request.user, "profile", None), "type", None)
        profile = getattr(request.user, "profile", None)
        route_name = getattr(getattr(request, "resolver_match", None), "url_name", None)
        if route_name is None:
            route_name = resolve(request.path_info).url_name
        required_section = ADMIN_ROUTE_SECTIONS.get(route_name)
        has_section_access = (
            profile_type == ProfileType.AGENT
            and required_section
            and required_section in getattr(profile, "effective_access_sections", [])
        )
        enterprise_role = getattr(getattr(request, "enterprise_membership", None), "role", None)
        is_enterprise_branding_route = route_name in {
            "site_settings", "manage_home_banners", "delete_home_banner"
        }
        has_enterprise_branding_access = (
            request.user.is_superuser
            or enterprise_role in {EnterpriseMembership.Role.OWNER, EnterpriseMembership.Role.ADMIN}
        )
        if is_enterprise_branding_route and not has_enterprise_branding_access:
            messages.error(request, "Vous n'avez pas l'autorisation d'acceder a cet espace.")
            return redirect("home")
        if not is_enterprise_branding_route and profile_type not in ADMIN_PANEL_ROLES and not has_section_access:
            messages.error(request, "Vous n'avez pas l'autorisation d'acceder a cet espace.")
            return redirect("home")
        return view_func(request, *args, **kwargs)

    return _wrapped_view


def _parse_report_date(value):
    """Convertit une date provenant des filtres GET en objet date."""
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _parse_report_time(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%H:%M").time()
    except ValueError:
        return None


def _get_effective_deposit_amount(deposit):
    """Retourne le montant financier reel d'un depot selon le type de plan."""
    if deposit.plan.savings_type == "irregular":
        return float(deposit.amount or 0)
    return float((deposit.amount or 0) * (deposit.payment_times or 0))


def _extract_transaction_decimal(transaction_obj):
    """Extrait un montant monetaire en Decimal, sans calcul flottant."""
    meta_data = transaction_obj.meta_data or {}
    for payload_key in ("deposit_dict", "withdrawal_dict", "transfer_dict", "payroll_dict"):
        payload = meta_data.get(payload_key, {}) or {}
        amount = payload.get("batch_total_amount") if payload_key == "deposit_dict" else None
        if amount in (None, ""):
            amount = payload.get("amount")
        if amount not in (None, ""):
            try:
                return Decimal(str(amount)).quantize(Decimal("0.01"))
            except Exception:
                continue
    return Decimal("0.00")


def _extract_transaction_amount(transaction_obj):
    """Extrait un montant exploitable depuis les metadonnees d'une transaction."""
    meta_data = transaction_obj.meta_data or {}
    payload_keys = ("deposit_dict", "withdrawal_dict", "transfer_dict", "payroll_dict")
    for payload_key in payload_keys:
        payload = meta_data.get(payload_key, {}) or {}
        amount = payload.get("amount")
        if amount not in (None, ""):
            try:
                return float(amount)
            except (TypeError, ValueError):
                continue
    return 0.0


def _plan_from_transaction(transaction_obj):
    meta_data = transaction_obj.meta_data or {}
    for payload_key in ("deposit_dict", "withdrawal_dict", "transfer_dict", "payroll_dict"):
        payload = meta_data.get(payload_key, {}) or {}
        plan_id = payload.get("plan") or payload.get("payroll_plan_id")
        if plan_id:
            return SavingPlans.objects.filter(pk=plan_id).first()
    return None


def _get_report_net_balance(transactions):
    total = 0.0
    for transaction_obj in transactions:
        amount = _extract_transaction_amount(transaction_obj)
        if transaction_obj.type == TansactionType.DEPOSIT:
            if ((transaction_obj.meta_data or {}).get("deposit_dict", {}) or {}).get("payroll_deposit"):
                continue
            total += amount
        elif transaction_obj.type in {TansactionType.WITHDRAWAL, TansactionType.PAYROLL}:
            total -= amount
    return round(total, 2)


def _get_report_withdrawal_volume(transactions):
    return round(
        sum(_extract_transaction_amount(item) for item in transactions if item.type == TansactionType.WITHDRAWAL),
        2,
    )


def _parse_positive_amount(value):
    try:
        amount = float(value)
    except (TypeError, ValueError):
        raise ValidationError("Veuillez saisir un montant valide.")

    if amount <= 0:
        raise ValidationError("Le montant doit etre superieur a zero.")
    return round(amount, 2)


def _parse_non_negative_amount(value, field_label="Le montant"):
    if value in (None, ""):
        return 0
    try:
        amount = float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{field_label} doit etre valide.")
    if amount < 0:
        raise ValidationError(f"{field_label} ne peut pas etre negatif.")
    return round(amount, 2)


def _parse_non_negative_int(value, field_label):
    if value in (None, ""):
        return 0
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{field_label} doit etre un nombre valide.")
    if number < 0:
        raise ValidationError(f"{field_label} ne peut pas etre negatif.")
    return number


def _admin_apply_client_account_transaction(request, selected_user):
    operation = request.POST.get("operation")
    amount = _parse_positive_amount(request.POST.get("amount"))
    note = (request.POST.get("note") or "").strip()

    if operation not in {"credit", "debit"}:
        raise ValidationError("Type d'operation invalide.")

    if operation == "credit" and not SavingPlans.objects.filter(user=selected_user).exists():
        raise ValidationError("Impossible d'ajouter de l'argent: ce client n'a encore aucun carnet. Ajoutez d'abord un carnet epay ou un carnet plan.")

    _validate_client_withdrawal_authorization(request, selected_user)

    with db_transaction.atomic():
        account, _ = SavingAccount.objects.select_for_update().get_or_create(
            user=selected_user,
            defaults={"amount": 0},
        )

        before_amount = float(account.amount or 0)
        if operation == "debit" and before_amount < amount:
            raise ValidationError(
                f"Solde insuffisant. Solde actuel: {before_amount:.2f} HTG."
            )

        if operation == "credit":
            account.amount = before_amount + amount
            transaction_type = TansactionType.DEPOSIT
            payload_key = "deposit_dict"
            label = "Credit admin sur compte client"
            sender = request.user
            recipient = selected_user
        else:
            account.amount = before_amount - amount
            transaction_type = TansactionType.WITHDRAWAL
            payload_key = "withdrawal_dict"
            label = "Retrait direct admin sur compte client"
            sender = selected_user
            recipient = request.user

        account.save(update_fields=["amount", "updated_at"])

        payload = {
            "admin_direct": True,
            "operation": operation,
            "amount": amount,
            "before_amount": before_amount,
            "after_amount": float(account.amount or 0),
            "user": selected_user.pk,
            "user_label": selected_user.get_full_name() or selected_user.email,
            "admin_user": request.user.pk,
            "admin_label": request.user.get_full_name() or request.user.email,
            "note": note,
        }
        if operation == "debit":
            payload["withdrawal_mode"] = WITHDRAWAL_MODE_DIRECT
            payload["withdrawal_mode_label"] = WITHDRAWAL_MODE_LABELS[WITHDRAWAL_MODE_DIRECT]

        transaction_obj = Transaction.objects.create(
            user=selected_user,
            sender=sender,
            recipient=recipient,
            type=transaction_type,
            status=Status.COMPLETE,
            meta_data={payload_key: payload},
        )
        transaction_obj.append_history(
            label,
            actor=request.user,
            details=note or f"{amount:.2f} HTG applique sur le compte client.",
            status=Status.COMPLETE,
        )
    return account, transaction_obj


def _admin_apply_client_plan_transaction(request, selected_user):
    operation = request.POST.get("operation")
    plan_id = request.POST.get("plan_id")
    if operation not in {"credit", "debit"}:
        raise ValidationError("Type d'operation invalide.")

    plan = get_object_or_404(SavingPlans, pk=plan_id, user=selected_user)
    note = (request.POST.get("note") or "").strip()
    withdrawal_mode = normalize_withdrawal_mode(request.POST.get("withdrawal_mode"))
    _validate_client_withdrawal_authorization(request, selected_user)

    if operation == "debit":
        amount = _parse_positive_amount(request.POST.get("amount"))
        days_count = 0
        target_days = []
        if float(plan.balance or 0) < amount:
            raise ValidationError(
                f"Solde du carnet insuffisant. Solde actuel: {float(plan.balance or 0):.2f} HTG."
            )
    elif plan.savings_type == "irregular":
        amount = _parse_positive_amount(request.POST.get("amount"))
        days_count = 0
        target_days = []
    else:
        try:
            days_count = int(request.POST.get("days_count") or 0)
        except (TypeError, ValueError):
            raise ValidationError("Veuillez saisir un nombre de jours valide.")

        if days_count <= 0:
            raise ValidationError("Le nombre de jours doit etre superieur a zero.")
        if operation == "credit":
            available_days = get_next_payable_days(plan)
            if not available_days:
                raise ValidationError("Aucun jour disponible a crediter sur ce carnet.")
            selected_days = available_days[:days_count]
            if len(selected_days) < days_count:
                raise ValidationError("Le carnet ne contient pas assez de jours disponibles a crediter.")
        else:
            available_days = get_withdrawable_paid_days(plan)
            if not available_days:
                raise ValidationError("Aucun jour paye disponible a debiter sur ce carnet.")
            selected_days = available_days[:days_count]
            if len(selected_days) < days_count:
                raise ValidationError("Le carnet ne contient pas assez de jours payes a debiter.")

        target_days = [item["day"] for item in selected_days]
        amount = round(sum(float(item.get("expected_amount", item.get("amount", 0)) or 0) for item in selected_days), 2)
        if amount <= 0:
            raise ValidationError("Montant calcule invalide pour cette operation.")

    with db_transaction.atomic():
        account, _ = SavingAccount.objects.select_for_update().get_or_create(
            user=selected_user,
            defaults={"amount": 0},
        )
        before_amount = float(account.amount or 0)

        if operation == "debit" and before_amount < amount:
            raise ValidationError(
                f"Solde portefeuille insuffisant. Solde actuel: {before_amount:.2f} HTG."
            )

        if operation == "credit":
            account.amount = before_amount + amount
            transaction_type = TansactionType.DEPOSIT
            payload_key = "deposit_dict"
            label = "Credit admin sur carnet client"
            sender = request.user
            recipient = selected_user
            payload = {
                "admin_direct": True,
                "operation": operation,
                "plan": plan.pk,
                "plan_label": plan.plan_type or plan.get_savings_type_display(),
                "savings_type": plan.savings_type,
                "user": selected_user.pk,
                "amount": amount,
                "batch_total_amount": amount,
                "payment_times": len(target_days),
                "target_days": target_days,
                "free_amount": plan.savings_type == "irregular",
                "note": note,
            }
            if target_days:
                payload["start_day"] = min(target_days)
                payload["end_day"] = max(target_days)
        else:
            account.amount = before_amount - amount
            transaction_type = TansactionType.WITHDRAWAL
            payload_key = "withdrawal_dict"
            label = "Debit admin sur carnet client"
            sender = selected_user
            recipient = request.user
            payload = {
                "admin_direct": True,
                "operation": operation,
                "plan": plan.pk,
                "plan_label": plan.plan_type or plan.get_savings_type_display(),
                "savings_type": plan.savings_type,
                "user": selected_user.pk,
                "amount": amount,
                "selected_days": target_days,
                "free_amount": True,
                "withdrawal_mode": withdrawal_mode,
                "withdrawal_mode_label": WITHDRAWAL_MODE_LABELS[withdrawal_mode],
                "note": note,
            }

        account.save(update_fields=["amount", "updated_at"])

        transaction_obj = Transaction.objects.create(
            user=selected_user,
            sender=sender,
            recipient=recipient,
            type=transaction_type,
            status=Status.COMPLETE,
            meta_data={payload_key: payload},
        )
        transaction_obj.append_history(
            label,
            actor=request.user,
            details=note or (
                f"{WITHDRAWAL_MODE_LABELS[withdrawal_mode]}: {amount:.2f} HTG, carnet #{plan.pk}."
                if operation == "debit"
                else (
                    f"Credit: {amount:.2f} HTG, carnet epargne #{plan.pk}."
                    if plan.savings_type == "irregular"
                    else f"Credit: {len(target_days)} jour(s), {amount:.2f} HTG, carnet #{plan.pk}."
                )
            ),
            status=Status.COMPLETE,
        )

    sync_plan_balance(plan)
    return plan, account, amount, len(target_days), transaction_obj


def _select_payroll_days(plan, amount):
    payable_days = get_next_payable_days(plan)
    selected_days = []
    running_total = 0.0

    for day_state in payable_days:
        day_amount = float(day_state.get("expected_amount", day_state.get("amount", 0)) or 0)
        if running_total + day_amount > amount:
            break
        selected_days.append(day_state)
        running_total = round(running_total + day_amount, 2)
        if running_total == amount:
            break

    if not selected_days or round(running_total, 2) != round(float(amount or 0), 2):
        raise ValidationError(
            "Le payroll ne correspond pas aux jours disponibles du carnet choisi."
        )
    return selected_days


def _deposit_employee_payroll_to_plan(agent, plan, amount, payroll, actor_user):
    if plan.user_id != agent.id:
        raise ValidationError("Le carnet choisi n'appartient pas a cet employe.")

    sync_plan_balance(plan)
    selected_days = _select_payroll_days(plan, amount)
    target_days = [item["day"] for item in selected_days]
    deposit_amount = round(sum(float(item.get("expected_amount", item.get("amount", 0)) or 0) for item in selected_days), 2)

    with db_transaction.atomic():
        account, _ = SavingAccount.objects.select_for_update().get_or_create(
            user=agent,
            defaults={"amount": 0},
        )
        account.amount = float(account.amount or 0) + deposit_amount
        account.save(update_fields=["amount", "updated_at"])

        deposit_dict = {
            "payroll_deposit": True,
            "payroll_id": payroll.pk,
            "plan": plan.pk,
            "plan_label": plan.plan_type or plan.get_savings_type_display(),
            "user": agent.pk,
            "amount": deposit_amount,
            "batch_total_amount": deposit_amount,
            "payment_times": len(target_days),
            "start_day": min(target_days),
            "end_day": max(target_days),
            "target_days": target_days,
            "payment_mode": "payroll",
            "payment_mode_label": "Payroll employe",
        }
        transaction_obj = Transaction.objects.create(
            user=agent,
            sender=actor_user,
            recipient=agent,
            type=TansactionType.DEPOSIT,
            status=Status.COMPLETE,
            meta_data={"deposit_dict": deposit_dict},
        )
        transaction_obj.append_history(
            "Payroll depose sur carnet",
            actor=actor_user,
            details=f"Payroll #{payroll.pk} depose sur le carnet #{plan.pk}.",
            status=Status.COMPLETE,
        )

    sync_plan_balance(plan)
    return transaction_obj


def _get_pending_employee_payroll_entries(employee):
    return PayrollEntry.objects.filter(
        user=employee,
        role=PayrollRole.AGENT,
        payroll__isnull=True,
    ).select_related("plan", "transaction").order_by("created_at", "pk")


def _get_employee_payroll_amount(employee, override_amount=None):
    if override_amount not in (None, ""):
        return _parse_positive_amount(override_amount)

    pending_entries = _get_pending_employee_payroll_entries(employee)
    entries_count = pending_entries.count()
    profile_payroll_amount = Decimal(str(getattr(getattr(employee, "profile", None), "employee_payroll_amount", 0) or 0))
    total_amount = sum((entry.payroll_amount for entry in pending_entries), Decimal("0.00")) if entries_count else profile_payroll_amount
    return total_amount.quantize(Decimal("0.01"))


def _find_employee_payroll_plan(employee, amount):
    plans = SavingPlans.objects.filter(user=employee, is_active=True).prefetch_related("deposits").order_by("-created_at", "-pk")
    for plan in plans:
        sync_plan_balance(plan)
        try:
            _select_payroll_days(plan, amount)
        except ValidationError:
            continue
        return plan
    return None


def _generate_employee_payroll(employee, actor_user, plan=None, amount=None, custom_label=""):
    pending_entries = _get_pending_employee_payroll_entries(employee)
    entries_count = pending_entries.count()
    profile_payroll_amount = Decimal(str(getattr(getattr(employee, "profile", None), "employee_payroll_amount", 0) or 0))
    total_amount = _get_employee_payroll_amount(employee, amount)

    if total_amount <= 0:
        raise ValidationError("Aucun montant payroll a generer pour cet employe.")

    if plan is None:
        plan = _find_employee_payroll_plan(employee, total_amount)
    if plan is None or plan.user_id != employee.id:
        raise ValidationError("Veuillez choisir un carnet employe valide pour encaisser ce payroll.")

    with db_transaction.atomic():
        payroll = AgentPayroll.objects.create(
            agent=employee,
            admin_user=actor_user,
            activation_count=entries_count,
            amount=total_amount,
            source_meta={
                "payroll_entry_ids": list(pending_entries.values_list("id", flat=True)),
                "generated_at": timezone.localtime().isoformat(),
                "base_employee_payroll": str(profile_payroll_amount),
                "payroll_plan_id": plan.pk,
                "custom_amount": amount not in (None, ""),
                "custom_label": custom_label,
            },
        )
        _deposit_employee_payroll_to_plan(employee, plan, total_amount, payroll, actor_user)
        if entries_count:
            pending_entries.update(payroll=payroll)
        _credit_payroll_to_agent(payroll, actor_user=actor_user)
        transaction_obj = Transaction.objects.create(
            user=employee,
            sender=actor_user,
            recipient=employee,
            type=TansactionType.PAYROLL,
            status=Status.COMPLETE,
            meta_data={
                "payroll_dict": {
                    "payroll_id": payroll.pk,
                    "entries_count": payroll.activation_count,
                    "amount": str(payroll.amount),
                    "base_employee_payroll": str(profile_payroll_amount),
                    "payroll_plan_id": plan.pk,
                    "admin_user": actor_user.pk,
                    "custom_label": custom_label,
                }
            },
        )
        transaction_obj.append_history(
            "Payroll employe genere",
            actor=actor_user,
            details=f"Payroll de {payroll.amount} HTG depose sur le carnet #{plan.pk}.",
        )
    return payroll


def _attach_employee_payroll_data(employees):
    today = timezone.localdate()
    month_start = today.replace(day=1)
    for employee in employees:
        Profile.objects.get_or_create(
            user=employee,
            defaults={"type": ProfileType.USER},
        )
        employee.admin_saving_plans = list(employee.savings_plans.all())
        for plan in employee.admin_saving_plans:
            sync_plan_balance(plan)

        pending_entries = [entry for entry in employee.payroll_entries.all() if entry.payroll_id is None]
        event_totals = {}
        for event_value, event_label in PayrollEventType.choices:
            event_entries = [entry for entry in pending_entries if entry.event_type == event_value]
            event_totals[event_value] = {
                "label": event_label,
                "count": len(event_entries),
                "amount": round(sum(entry.payroll_amount for entry in event_entries), 2),
            }
        employee.pending_payroll_entries_count = len(pending_entries)
        employee.pending_payroll_total_amount = sum((entry.payroll_amount for entry in pending_entries), Decimal("0.00")).quantize(Decimal("0.01"))
        employee.pending_payroll_base_total = sum((entry.base_amount for entry in pending_entries), Decimal("0.00")).quantize(Decimal("0.01"))
        employee.employee_payroll_amount = Decimal(str(getattr(employee.profile, "employee_payroll_amount", 0) or 0)).quantize(Decimal("0.01"))
        employee.payroll_available_amount = employee.pending_payroll_total_amount or employee.employee_payroll_amount
        employee.pending_payroll_event_stats = [event_totals[event_value] for event_value, _ in PayrollEventType.choices]
        deposits = Deposit.objects.filter(pocket__agent=employee)
        withdrawals = Withdrawal.objects.filter(agent=employee)
        books = UserFee.objects.filter(agent=employee)
        employee.deposit_amount_today = deposits.filter(created_at__date=today).aggregate(total=Sum("amount"))["total"] or 0
        employee.deposit_amount_month = deposits.filter(created_at__date__gte=month_start).aggregate(total=Sum("amount"))["total"] or 0
        employee.withdrawal_amount_today = withdrawals.filter(created_at__date=today).aggregate(total=Sum("amount"))["total"] or 0
        employee.withdrawal_amount_month = withdrawals.filter(created_at__date__gte=month_start).aggregate(total=Sum("amount"))["total"] or 0
        employee.books_today = books.filter(created_at__date=today).count()
        employee.books_month = books.filter(created_at__date__gte=month_start).count()
        employee.payrolls_month = [payroll for payroll in employee.payrolls.all() if payroll.created_at.date() >= month_start]
    return employees


def _employee_payroll_queryset():
    return User.objects.filter(
        profile__type=ProfileType.AGENT,
    ).select_related("profile", "agent_info").prefetch_related(
        Prefetch(
            "payrolls",
            queryset=AgentPayroll.objects.order_by("-created_at"),
        ),
        Prefetch(
            "payroll_entries",
            queryset=PayrollEntry.objects.filter(role=PayrollRole.AGENT).select_related("plan", "transaction").order_by("-created_at"),
        ),
        Prefetch(
            "savings_plans",
            queryset=SavingPlans.objects.filter(is_active=True).prefetch_related("deposits").order_by("-created_at"),
        ),
    ).order_by("first_name", "last_name", "email")


def _create_plan_for_client(client_user, plan_configuration):
    plan = SavingPlans.objects.create(
        user=client_user,
        plan_configuration=plan_configuration,
        plan_type=plan_configuration.plan_type,
        savings_type=plan_configuration.savings_type,
        period=plan_configuration.duration_days,
        amount=plan_configuration.amount,
        book_price=plan_configuration.book_price,
        agent_gain_percentage=plan_configuration.agent_gain_percentage,
        admin_gain_percentage=plan_configuration.admin_gain_percentage,
        agent_activation_payroll_percentage=plan_configuration.agent_activation_payroll_percentage,
        agent_deposit_payroll_percentage=plan_configuration.agent_deposit_payroll_percentage,
        agent_withdrawal_payroll_percentage=plan_configuration.agent_withdrawal_payroll_percentage,
        agent_transfer_payroll_percentage=plan_configuration.agent_transfer_payroll_percentage,
        admin_activation_payroll_percentage=plan_configuration.admin_activation_payroll_percentage,
        admin_deposit_payroll_percentage=plan_configuration.admin_deposit_payroll_percentage,
        admin_withdrawal_payroll_percentage=plan_configuration.admin_withdrawal_payroll_percentage,
        admin_transfer_payroll_percentage=plan_configuration.admin_transfer_payroll_percentage,
        easywallet_to_gourde_rate=plan_configuration.easywallet_to_gourde_rate,
    )
    SavingAccount.objects.get_or_create(user=client_user)
    return plan



def _camera_photo_from_data_url(data_url, prefix="camera"):
    """Convertit une photo webcam (data URL) en fichier Django."""
    if not data_url or not data_url.startswith("data:image/"):
        return None
    try:
        header, encoded = data_url.split(",", 1)
        ext = header.split("/")[1].split(";")[0].lower()
        if ext not in {"jpeg", "jpg", "png", "webp"}:
            raise ValidationError("Format de photo webcam non supporte.")
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > 5 * 1024 * 1024:
            raise ValidationError("La photo webcam depasse 5 Mo.")
        return ContentFile(raw, name=f"{prefix}.{('jpg' if ext == 'jpeg' else ext)}")
    except (ValueError, TypeError, base64.binascii.Error):
        raise ValidationError("Photo webcam invalide.")


def _parse_kyc_date(value, label):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise ValidationError(f"{label}: date invalide.")


def _document_image_quality(uploaded):
    """Heuristiques locales: resolution, contraste et nettete approximative."""
    if not uploaded:
        return 0, ["image absente"]
    try:
        uploaded.seek(0)
        img = Image.open(uploaded).convert("L")
        w, h = img.size
        notes, score = [], 100
        if min(w, h) < 500:
            score -= 35; notes.append("resolution insuffisante")
        stat = ImageStat.Stat(img)
        if stat.stddev[0] < 22:
            score -= 25; notes.append("contraste faible ou image trop uniforme")
        # Difference avec une version reduite/agrandie: indicateur simple de details.
        small = img.resize((max(1,w//4), max(1,h//4))).resize((w,h))
        import PIL.ImageChops
        detail = ImageStat.Stat(PIL.ImageChops.difference(img, small)).mean[0]
        if detail < 5:
            score -= 30; notes.append("image possiblement floue")
        uploaded.seek(0)
        return max(0, score), notes
    except Exception:
        try: uploaded.seek(0)
        except Exception: pass
        return 0, ["fichier image illisible"]


def _evaluate_kyc_document(data, recto, verso):
    today = timezone.localdate()
    expiry = _parse_kyc_date(data.get("id_document_expiry_date"), "Expiration")
    issue = _parse_kyc_date(data.get("id_document_issue_date"), "Emission")
    if expiry and expiry < today:
        raise ValidationError("Piece expiree: le compte ne peut pas etre valide automatiquement.")
    if issue and issue > today:
        raise ValidationError("La date d'emission de la piece est dans le futur.")
    if issue and expiry and expiry <= issue:
        raise ValidationError("La date d'expiration doit etre posterieure a la date d'emission.")
    if not recto or not verso:
        raise ValidationError("Le recto et le verso de la piece sont obligatoires pour le controle KYC.")
    rs, rn = _document_image_quality(recto); vs, vn = _document_image_quality(verso)
    score = round((rs + vs) / 2)
    notes = rn + vn
    status = "VALIDATED" if score >= 75 and expiry else "MANUAL_REVIEW"
    if not expiry: notes.append("date d'expiration non renseignee")
    return status, score, "; ".join(dict.fromkeys(notes)), issue, expiry

def _create_client_account(data, files=None):
    files = files or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or get_random_string(10)
    first_name = (data.get("first_name") or "").strip()
    last_name = (data.get("last_name") or "").strip()
    telephone = (data.get("telephone") or "").strip()
    nif_or_cin = (data.get("nif_or_cin") or "").strip()

    if not email or not first_name or not last_name or not telephone or not nif_or_cin:
        raise ValidationError("Veuillez remplir les informations obligatoires du client.")
    if User.objects.filter(email=email).exists():
        raise ValidationError("Un compte existe deja avec cet email.")

    # Enrolement d'identite strict : la piece doit etre capturee en direct, recto puis verso.
    # Les fichiers importes ne remplacent pas un scan live pour l'ouverture d'un nouveau compte.
    live_recto = data.get("id_document_live_recto") == "1"
    live_verso = data.get("id_document_live_verso") == "1"
    recto = _camera_photo_from_data_url(data.get("id_document_camera_photo"), "client_id_document_recto")
    verso = _camera_photo_from_data_url(data.get("id_document_back_camera_photo"), "client_id_document_verso")
    if not live_recto or not recto:
        raise ValidationError("Verification identite obligatoire : scannez le recto de la piece en direct.")
    if not live_verso or not verso:
        raise ValidationError("Verification identite obligatoire : scannez le verso de la piece en direct apres le recto.")
    kyc_status, kyc_score, kyc_notes, issue_date, expiry_date = _evaluate_kyc_document(data, recto, verso)

    # OCR execute dans le navigateur: aide a la saisie, jamais preuve d'authenticite.
    ocr_number = (data.get("ocr_document_number") or "").strip()
    ocr_name = (data.get("ocr_full_name") or "").strip()
    ocr_birth = (data.get("ocr_birth_date") or "").strip()
    ocr_expiry = (data.get("ocr_expiry_date") or "").strip()
    try:
        ocr_confidence = max(0, min(100, int(float(data.get("ocr_confidence") or 0))))
    except (ValueError, TypeError):
        ocr_confidence = 0
    expected_number = (data.get("id_document_number") or nif_or_cin).strip()
    expected_name = f"{first_name} {last_name}".strip()
    expected_birth = (data.get("date_of_birth") or "").strip()
    expected_expiry = expiry_date.isoformat() if expiry_date else ""
    def _ocr_norm(v): return "".join(ch for ch in (v or "").upper() if ch.isalnum())
    mismatches = []
    if ocr_number and expected_number and _ocr_norm(ocr_number) != _ocr_norm(expected_number): mismatches.append("numero de piece")
    if ocr_expiry and expected_expiry and ocr_expiry != expected_expiry: mismatches.append("date d'expiration")
    if ocr_birth and expected_birth and ocr_birth != expected_birth: mismatches.append("date de naissance")
    if ocr_name and expected_name:
        entered_tokens=set(_ocr_norm(expected_name).split()) if False else {_ocr_norm(first_name), _ocr_norm(last_name)}
        ocrn=_ocr_norm(ocr_name)
        if any(t and t not in ocrn for t in entered_tokens): mismatches.append("nom")
    ocr_match_status = "NOT_RUN" if not any([ocr_number,ocr_name,ocr_birth,ocr_expiry]) else ("MISMATCH" if mismatches else "MATCH")
    if ocr_confidence and ocr_confidence < 55:
        ocr_match_status = "LOW_CONFIDENCE"
        kyc_status = "MANUAL_REVIEW"
        kyc_notes = (kyc_notes + "; OCR faible confiance").strip("; ")
    if mismatches:
        kyc_status = "MANUAL_REVIEW"
        kyc_notes = (kyc_notes + "; incoherence OCR: " + ", ".join(mismatches)).strip("; ")
    ocr_extracted = {"document_number": ocr_number, "full_name": ocr_name, "birth_date": ocr_birth, "expiry_date": ocr_expiry}

    # En mode strict, aucun compte ne poursuit l'enrolement si la piece n'est pas validee.
    if kyc_status != "VALIDATED":
        details = kyc_notes or "qualite de scan insuffisante"
        raise ValidationError(
            "La piece n'a pas passe le controle KYC strict. "
            f"Corrigez le scan ou les informations avant de continuer ({details})."
        )

    client = User.objects.create_user(
        email=email,
        password=password,
        first_name=first_name,
        last_name=last_name,
        telephone=telephone,
        nif_or_cin=nif_or_cin,
        identity_photo=files.get("identity_photo") or _camera_photo_from_data_url(data.get("camera_photo"), "client_camera"),
        id_document_photo=recto,
        id_document_back_photo=verso,
        id_document_type=(data.get("id_document_type") or "").strip(),
        id_document_number=(data.get("id_document_number") or nif_or_cin).strip(),
        id_document_issue_date=issue_date,
        id_document_expiry_date=expiry_date,
        kyc_document_status=kyc_status,
        kyc_document_score=kyc_score,
        kyc_document_notes=kyc_notes,
        kyc_document_checked_at=timezone.now(),
        kyc_ocr_confidence=ocr_confidence,
        kyc_ocr_match_status=ocr_match_status,
        kyc_ocr_extracted=ocr_extracted,
        date_of_birth=data.get("date_of_birth") or None,
        gender=(data.get("gender") or "").strip(),
        marital_status=(data.get("marital_status") or "").strip(),
        occupation=(data.get("occupation") or "").strip(),
        address=(data.get("address") or "").strip(),
        father_name=(data.get("father_name") or "").strip(),
        mother_name=(data.get("mother_name") or "").strip(),
        spouse_name=(data.get("spouse_name") or "").strip(),
        spouse_phone=(data.get("spouse_phone") or "").strip(),
        marriage_date=data.get("marriage_date") or None,
        children_count=_parse_non_negative_int(data.get("children_count"), "Le nombre de pitit"),
        children_names=(data.get("children_names") or "").strip(),
        dependents_count=_parse_non_negative_int(data.get("dependents_count"), "Le nombre de personnes a charge"),
        education_level=(data.get("education_level") or "").strip(),
        housing_status=(data.get("housing_status") or "").strip(),
        emergency_contact_name=(data.get("emergency_contact_name") or "").strip(),
        emergency_contact_phone=(data.get("emergency_contact_phone") or "").strip(),
        emergency_contact_relationship=(data.get("emergency_contact_relationship") or "").strip(),
        # Le dossier reste inactif tant que l'enrolement WebAuthn obligatoire n'est pas termine.
        is_active=False,
    )
    Profile.objects.update_or_create(
        user=client,
        defaults={"type": ProfileType.USER},
    )
    SavingAccount.objects.get_or_create(user=client)

    # Droit de signature secondaire: personne autorisee apres le titulaire.
    signatory_name = (data.get("signatory_full_name") or "").strip()
    if signatory_name:
        AccountSignatory.objects.create(
            account_owner=client,
            full_name=signatory_name,
            relationship=(data.get("signatory_relationship") or "").strip(),
            identification_number=(data.get("signatory_identification_number") or "").strip(),
            photo=files.get("signatory_photo") or _camera_photo_from_data_url(data.get("signatory_photo_camera"), "signatory_photo"),
            signature_specimen=files.get("signatory_signature") or _camera_photo_from_data_url(data.get("signatory_signature_camera"), "signatory_signature"),
            can_deposit=False,
            can_withdraw=True,
            can_transfer=False,
            requires_joint_signature=False,
            is_active=True,
        )
    return client


def _create_employee_account(data, admin_user, files=None):
    files = files or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or get_random_string(10)
    first_name = (data.get("first_name") or "").strip()
    last_name = (data.get("last_name") or "").strip()
    telephone = (data.get("telephone") or "").strip()
    nif_or_cin = (data.get("nif_or_cin") or "").strip()
    employee_status = data.get("employee_status") or EmployeeStatus.CASHIER
    employee_payroll_amount = _parse_non_negative_amount(data.get("employee_payroll_amount"), "Le payroll")

    if not email or not first_name or not last_name or not telephone or not nif_or_cin:
        raise ValidationError("Veuillez remplir les informations obligatoires de l'employe.")
    if User.objects.filter(email=email).exists():
        raise ValidationError("Un compte existe deja avec cet email.")
    if employee_status not in EmployeeStatus.values:
        raise ValidationError("Veuillez choisir un statut employe valide.")

    with db_transaction.atomic():
        employee = User.objects.create_user(
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
            telephone=telephone,
            nif_or_cin=nif_or_cin,
            identity_photo=files.get("identity_photo"),
            id_document_photo=files.get("id_document_photo"),
        )
        Profile.objects.update_or_create(
            user=employee,
            defaults={
                "type": ProfileType.AGENT,
                "employee_status": employee_status,
                "employee_payroll_amount": employee_payroll_amount,
                "uses_custom_access": False,
                "access_sections": [],
            },
        )
        AgentInfo.objects.update_or_create(
            user=employee,
            defaults={"status": AgentStatus.COMPLETE},
        )
    return employee


def _update_user_account(request, selected_user):
    email = (request.POST.get("email") or "").strip().lower()
    first_name = (request.POST.get("first_name") or "").strip()
    last_name = (request.POST.get("last_name") or "").strip()
    telephone = (request.POST.get("telephone") or "").strip()
    nif_or_cin = (request.POST.get("nif_or_cin") or "").strip()

    if not email or not first_name or not last_name or not telephone or not nif_or_cin:
        raise ValidationError("Veuillez remplir les informations obligatoires.")
    if User.objects.filter(email=email).exclude(pk=selected_user.pk).exists():
        raise ValidationError("Un autre compte utilise deja cet email.")

    selected_user.email = email
    selected_user.first_name = first_name
    selected_user.last_name = last_name
    selected_user.telephone = telephone
    selected_user.nif_or_cin = nif_or_cin
    selected_user.id_document_type = (request.POST.get("id_document_type") or "").strip()
    selected_user.id_document_number = (request.POST.get("id_document_number") or "").strip()
    selected_user.id_document_issue_date = request.POST.get("id_document_issue_date") or None
    selected_user.id_document_expiry_date = request.POST.get("id_document_expiry_date") or None
    selected_user.date_of_birth = request.POST.get("date_of_birth") or None
    selected_user.gender = (request.POST.get("gender") or "").strip()
    selected_user.marital_status = (request.POST.get("marital_status") or "").strip()
    selected_user.occupation = (request.POST.get("occupation") or "").strip()
    selected_user.address = (request.POST.get("address") or "").strip()
    selected_user.father_name = (request.POST.get("father_name") or "").strip()
    selected_user.mother_name = (request.POST.get("mother_name") or "").strip()
    selected_user.spouse_name = (request.POST.get("spouse_name") or "").strip()
    selected_user.spouse_phone = (request.POST.get("spouse_phone") or "").strip()
    selected_user.marriage_date = request.POST.get("marriage_date") or None
    selected_user.children_count = _parse_non_negative_int(request.POST.get("children_count"), "Le nombre de pitit")
    selected_user.children_names = (request.POST.get("children_names") or "").strip()
    selected_user.dependents_count = _parse_non_negative_int(request.POST.get("dependents_count"), "Le nombre de personnes a charge")
    selected_user.education_level = (request.POST.get("education_level") or "").strip()
    selected_user.housing_status = (request.POST.get("housing_status") or "").strip()
    selected_user.emergency_contact_name = (request.POST.get("emergency_contact_name") or "").strip()
    selected_user.emergency_contact_phone = (request.POST.get("emergency_contact_phone") or "").strip()
    selected_user.emergency_contact_relationship = (request.POST.get("emergency_contact_relationship") or "").strip()

    if request.FILES.get("identity_photo"):
        selected_user.identity_photo = request.FILES["identity_photo"]
    elif request.POST.get("camera_photo"):
        selected_user.identity_photo = _camera_photo_from_data_url(request.POST.get("camera_photo"), f"client_{selected_user.pk}_camera")
    if request.FILES.get("id_document_photo"):
        selected_user.id_document_photo = request.FILES["id_document_photo"]
    elif request.POST.get("id_document_camera_photo"):
        selected_user.id_document_photo = _camera_photo_from_data_url(request.POST.get("id_document_camera_photo"), f"client_{selected_user.pk}_id_document_recto")
    if request.FILES.get("id_document_back_photo"):
        selected_user.id_document_back_photo = request.FILES["id_document_back_photo"]
    elif request.POST.get("id_document_back_camera_photo"):
        selected_user.id_document_back_photo = _camera_photo_from_data_url(request.POST.get("id_document_back_camera_photo"), f"client_{selected_user.pk}_id_document_verso")

    signature = request.FILES.get("account_signature") or _camera_photo_from_data_url(
        request.POST.get("account_signature_camera"), f"client_{selected_user.pk}_signature"
    )
    if signature:
        signatory, _ = AccountSignatory.objects.get_or_create(
            account_owner=selected_user,
            full_name=(selected_user.get_full_name() or selected_user.email)[:180],
            defaults={"can_deposit": True, "can_withdraw": True, "can_transfer": True},
        )
        signatory.signature_specimen = signature
        signatory.save(update_fields=["signature_specimen", "updated_at"])

    selected_user.save(update_fields=[
        "email",
        "first_name",
        "last_name",
        "telephone",
        "nif_or_cin",
        "id_document_type",
        "id_document_number",
        "id_document_issue_date",
        "id_document_expiry_date",
        "date_of_birth",
        "gender",
        "marital_status",
        "occupation",
        "address",
        "father_name",
        "mother_name",
        "spouse_name",
        "spouse_phone",
        "marriage_date",
        "children_count",
        "children_names",
        "dependents_count",
        "education_level",
        "housing_status",
        "emergency_contact_name",
        "emergency_contact_phone",
        "emergency_contact_relationship",
        "identity_photo",
        "id_document_photo",
        "id_document_back_photo",
    ])
    return selected_user


def _sync_role_permissions(user, profile_type):
    """Synchronise les drapeaux Django avec le role metier selectionne."""
    user.is_staff = profile_type in {ProfileType.ADMIN, ProfileType.SUPERADMIN}
    user.is_superuser = profile_type == ProfileType.SUPERADMIN
    user.save(update_fields=["is_staff", "is_superuser"])

    if profile_type in {ProfileType.ADMIN, ProfileType.SUPERADMIN}:
        PocketAdmin.objects.get_or_create(user=user, defaults={"amount": 0})

    if profile_type == ProfileType.AGENT:
        profile = getattr(user, "profile", None)
        if profile is not None and not profile.employee_status:
            profile.employee_status = EmployeeStatus.CASHIER
            profile.save(update_fields=["employee_status"])
        agent_info, _ = AgentInfo.objects.get_or_create(user=user)
        if agent_info.status != AgentStatus.COMPLETE:
            agent_info.status = AgentStatus.COMPLETE
            agent_info.save(update_fields=["status"])
    else:
        profile = getattr(user, "profile", None)
        if profile is not None and profile.employee_status:
            profile.employee_status = ""
            profile.save(update_fields=["employee_status"])


@admin_panel_required
def pocket_list(request):
    plans = SavingPlans.objects.select_related("user", "user__profile", "plan_configuration").filter(
        user__profile__type=ProfileType.USER
    )
    search = (request.GET.get("search") or "").strip()
    savings_type = (request.GET.get("savings_type") or "").strip()
    status = (request.GET.get("status") or "").strip()
    min_balance = (request.GET.get("min_balance") or "").strip()
    max_balance = (request.GET.get("max_balance") or "").strip()
    start_date = _parse_report_date(request.GET.get("start_date"))
    end_date = _parse_report_date(request.GET.get("end_date"))

    if search:
        plans = plans.filter(
            Q(user__first_name__icontains=search)
            | Q(user__last_name__icontains=search)
            | Q(user__email__icontains=search)
            | Q(user__telephone__icontains=search)
            | Q(user__nif_or_cin__icontains=search)
            | Q(plan_type__icontains=search)
            | Q(plan_configuration__plan_type__icontains=search)
        )
    savings_type_aliases = {
        "regular": "regular",
        "irregular": "irregular",
        "kane_plan": "regular",
        "kane_epay": "irregular",
    }
    if savings_type in savings_type_aliases:
        plans = plans.filter(savings_type=savings_type_aliases[savings_type])
    if status == "active":
        plans = plans.filter(is_active=True, is_end=False)
    elif status == "inactive":
        plans = plans.filter(is_active=False, is_end=False)
    elif status == "ended":
        plans = plans.filter(is_end=True)
    try:
        if min_balance:
            plans = plans.filter(balance__gte=float(min_balance))
        if max_balance:
            plans = plans.filter(balance__lte=float(max_balance))
    except ValueError:
        pass
    if start_date:
        plans = plans.filter(created_at__date__gte=start_date)
    if end_date:
        plans = plans.filter(created_at__date__lte=end_date)

    filtered_plans = list(plans.order_by("-created_at", "-pk"))
    for plan in filtered_plans:
        plan.display_start_at = timezone.localtime(plan.start_at or plan.created_at).date()
        plan.display_end_at = timezone.localtime(plan.end_at).date() if plan.end_at else None
        if plan.savings_type == "regular":
            day_statuses = get_plan_day_statuses(plan)
            for item in day_statuses:
                if item.get("is_paid"):
                    item["state_label"] = "Paye"
                    item["state_class"] = "paid"
                elif item.get("is_due"):
                    item["state_label"] = "Dwe"
                    item["state_class"] = "due"
                else:
                    item["state_label"] = "Poko peye"
                    item["state_class"] = "pending"
            plan.carnet_days = day_statuses
        else:
            plan.carnet_days = []
    summary = plans.aggregate(total_balance=Sum("balance"))
    return render(
        request,
        "admins/list_pocket.html",
        {
            "plans": filtered_plans,
            "savings_type_choices": SAVINGS_TYPE_CHOICES,
            "total_plans": plans.count(),
            "active_plans": plans.filter(is_active=True, is_end=False).count(),
            "regular_plans": plans.filter(savings_type="regular").count(),
            "irregular_plans": plans.filter(savings_type="irregular").count(),
            "total_balance": summary["total_balance"] or 0,
        },
    )


@admin_panel_required
def agent_list(request):
    if request.method == "POST":
        agent_id = request.POST.get("agent_id")
        payroll_agent_id = request.POST.get("payroll_agent_id")
        mark_paid_payroll_id = request.POST.get("mark_paid_payroll_id")
        update_payroll_agent_id = request.POST.get("update_payroll_agent_id")
        if agent_id:
            try:
                user = User.objects.get(pk=agent_id)
                if hasattr(user, "agent_info") and user.agent_info.status != AgentStatus.COMPLETE:
                    user.agent_info.status = AgentStatus.COMPLETE
                    user.agent_info.save()
                    profile, _ = Profile.objects.get_or_create(
                        user=user,
                        defaults={"type": ProfileType.USER},
                    )
                    profile.type = ProfileType.AGENT
                    if not profile.employee_status:
                        profile.employee_status = EmployeeStatus.CASHIER
                    profile.save(update_fields=["type", "employee_status"])
                    _sync_role_permissions(user, profile.type)
            except User.DoesNotExist:
                pass
        elif update_payroll_agent_id:
            if not _can_manage_employee_payroll(request.user):
                messages.error(request, "Vous n'avez pas le privilege de modifier le payroll.")
                return redirect("agent_list")
            agent = User.objects.filter(pk=update_payroll_agent_id, profile__type=ProfileType.AGENT).first()
            if agent is not None:
                try:
                    amount = _parse_non_negative_amount(request.POST.get("employee_payroll_amount"), "Le payroll")
                    agent.profile.employee_payroll_amount = amount
                    agent.profile.save(update_fields=["employee_payroll_amount"])
                    messages.success(request, "Payroll employe mis a jour.")
                except ValidationError as exc:
                    messages.error(request, " ".join(exc.messages))
            return redirect("agent_list")
        elif payroll_agent_id:
            if not _can_manage_employee_payroll(request.user):
                messages.error(request, "Vous n'avez pas le privilege de generer le payroll.")
                return redirect("agent_list")
            agent = User.objects.filter(pk=payroll_agent_id).first()
            if agent is not None:
                payroll_plan_id = request.POST.get("payroll_plan_id")
                plan = SavingPlans.objects.filter(pk=payroll_plan_id, user=agent).first()
                try:
                    _generate_employee_payroll(agent, request.user, plan=plan)
                    messages.success(request, f"Payroll depose sur le carnet de {agent.get_full_name() or agent.email}.")
                except ValidationError as exc:
                    messages.error(request, " ".join(exc.messages))
            return redirect("agent_list")
        elif mark_paid_payroll_id:
            if not _can_manage_employee_payroll(request.user):
                messages.error(request, "Vous n'avez pas le privilege de marquer le payroll comme paye.")
                return redirect("agent_list")
            payroll = AgentPayroll.objects.filter(pk=mark_paid_payroll_id).first()
            if payroll is not None and payroll.status != PayrollStatus.PAID:
                _credit_payroll_to_agent(payroll, actor_user=request.user)
                payroll.status = PayrollStatus.PAID
                payroll.paid_at = timezone.now()
                payroll.admin_user = request.user
                payroll.save(update_fields=["status", "paid_at", "admin_user", "updated_at"])
                messages.success(request, "Payroll marque comme paye.")
            return redirect("agent_list")

    agents = User.objects.filter(
        profile__type=ProfileType.AGENT,
    ).select_related("profile", "agent_info").prefetch_related(
        Prefetch(
            "agent_fee",
            queryset=UserFee.objects.select_related("plan").order_by("-created_at"),
        ),
        Prefetch(
            "payrolls",
            queryset=AgentPayroll.objects.order_by("-created_at"),
        ),
        Prefetch(
            "payroll_entries",
            queryset=PayrollEntry.objects.filter(role=PayrollRole.AGENT).select_related("plan", "transaction").order_by("-created_at"),
        ),
        Prefetch(
            "savings_plans",
            queryset=SavingPlans.objects.prefetch_related("deposits").order_by("-created_at"),
        ),
    ).annotate(
        activated_books_count=Count("agent_fee", distinct=True)
    ).distinct()
    for agent in agents:
        Profile.objects.get_or_create(
            user=agent,
            defaults={"type": ProfileType.USER},
        )
        agent.admin_saving_plans = list(agent.savings_plans.all())
        for plan in agent.admin_saving_plans:
            sync_plan_balance(plan)

        pending_entries = [entry for entry in agent.payroll_entries.all() if entry.payroll_id is None]
        event_totals = {}
        for event_value, event_label in PayrollEventType.choices:
            event_entries = [entry for entry in pending_entries if entry.event_type == event_value]
            event_totals[event_value] = {
                "label": event_label,
                "count": len(event_entries),
                "amount": round(sum(entry.payroll_amount for entry in event_entries), 2),
            }
        agent.pending_payroll_entries_count = len(pending_entries)
        agent.pending_payroll_total_amount = round(sum(entry.payroll_amount for entry in pending_entries), 2)
        agent.pending_payroll_base_total = round(sum(entry.base_amount for entry in pending_entries), 2)
        agent.employee_payroll_amount = float(getattr(agent.profile, "employee_payroll_amount", 0) or 0)
        agent.payroll_available_amount = agent.pending_payroll_total_amount or agent.employee_payroll_amount
        agent.pending_payroll_event_stats = [event_totals[event_value] for event_value, _ in PayrollEventType.choices]

    search = (request.GET.get("search") or "").strip().lower()
    agent_status = request.GET.get("agent_status")
    payroll_state = request.GET.get("payroll_state")
    start_date = _parse_report_date(request.GET.get("start_date"))
    end_date = _parse_report_date(request.GET.get("end_date"))

    filtered_agents = []
    for agent in agents:
        status_value = "inactive"
        if getattr(agent, "agent_info", None) and agent.agent_info.status == AgentStatus.COMPLETE and getattr(agent.profile, "type", None) == ProfileType.AGENT:
            status_value = "active"
        elif getattr(agent, "agent_info", None):
            status_value = "pending"

        payroll_value = "pending" if getattr(agent, "pending_payroll_entries_count", 0) else "clear"

        searchable_values = " ".join([
            str(agent.id),
            agent.first_name or "",
            agent.last_name or "",
            agent.email or "",
            agent.telephone or "",
            agent.nif_or_cin or "",
        ]).lower()

        if search and search not in searchable_values:
            continue
        if agent_status and agent_status != status_value:
            continue
        if payroll_state and payroll_state != payroll_value:
            continue
        if start_date and agent.date_joined.date() < start_date:
            continue
        if end_date and agent.date_joined.date() > end_date:
            continue

        agent.admin_status_value = status_value
        agent.payroll_state_value = payroll_value
        filtered_agents.append(agent)

    return render(
        request,
        "admins/list_agent.html",
        {
            "agents": filtered_agents,
            "can_manage_employee_payroll": _can_manage_employee_payroll(request.user),
        },
    )


@admin_panel_required
def payroll_center(request):
    if not _can_manage_employee_payroll(request.user):
        messages.error(request, "Vous n'avez pas le privilege de gerer le payroll employe.")
        return redirect("agent_list")

    if request.method == "POST":
        action = request.POST.get("action")
        redirect_target = "employee_payroll"

        if action == "update_employee_payroll":
            employee = User.objects.filter(pk=request.POST.get("employee_id"), profile__type=ProfileType.AGENT).first()
            if employee is not None:
                try:
                    amount = _parse_non_negative_amount(request.POST.get("employee_payroll_amount"), "Le payroll")
                    employee.profile.employee_payroll_amount = amount
                    employee.profile.save(update_fields=["employee_payroll_amount"])
                    messages.success(request, "Payroll fixe mis a jour.")
                except ValidationError as exc:
                    messages.error(request, " ".join(exc.messages))

        elif action == "generate_personal_payroll":
            employee = User.objects.filter(pk=request.POST.get("employee_id"), profile__type=ProfileType.AGENT).first()
            if employee is not None:
                plan = SavingPlans.objects.filter(
                    pk=request.POST.get("payroll_plan_id"),
                    user=employee,
                    is_active=True,
                ).first()
                try:
                    _generate_employee_payroll(
                        employee,
                        request.user,
                        plan=plan,
                        amount=request.POST.get("custom_amount"),
                        custom_label=(request.POST.get("note") or "").strip(),
                    )
                    messages.success(request, f"Payroll personnalise genere pour {employee.get_full_name() or employee.email}.")
                except ValidationError as exc:
                    messages.error(request, " ".join(exc.messages))

        elif action == "generate_bulk_payroll":
            selected_mode = request.POST.get("selected_mode")
            employee_ids = request.POST.getlist("employee_ids")
            employees = User.objects.filter(profile__type=ProfileType.AGENT)
            if selected_mode != "all":
                employees = employees.filter(pk__in=employee_ids)

            success_count = 0
            skipped = []
            for employee in employees.select_related("profile").order_by("first_name", "last_name", "email"):
                try:
                    _generate_employee_payroll(employee, request.user)
                    success_count += 1
                except ValidationError as exc:
                    skipped.append(f"{employee.get_full_name() or employee.email}: {' '.join(exc.messages)}")

            if success_count:
                messages.success(request, f"Payroll global genere pour {success_count} employe(s).")
            if skipped:
                messages.warning(request, "Employes non traites: " + " | ".join(skipped[:6]))
            if not success_count and not skipped:
                messages.info(request, "Aucun employe selectionne pour le payroll global.")

        elif action == "mark_payroll_paid":
            payroll = AgentPayroll.objects.filter(pk=request.POST.get("payroll_id")).first()
            if payroll is not None and payroll.status != PayrollStatus.PAID:
                _credit_payroll_to_agent(payroll, actor_user=request.user)
                payroll.status = PayrollStatus.PAID
                payroll.paid_at = timezone.now()
                payroll.admin_user = request.user
                payroll.save(update_fields=["status", "paid_at", "admin_user", "updated_at"])
                messages.success(request, "Payroll marque comme paye.")

        return redirect(redirect_target)

    employees = list(_employee_payroll_queryset())
    _attach_employee_payroll_data(employees)

    search = (request.GET.get("search") or "").strip().lower()
    start_date = _parse_report_date(request.GET.get("start_date"))
    end_date = _parse_report_date(request.GET.get("end_date"))
    poste = request.GET.get("poste")
    payroll_status = (request.GET.get("status") or "").strip()

    filtered_employees = []
    for employee in employees:
        searchable_values = " ".join([
            str(employee.id),
            employee.first_name or "",
            employee.last_name or "",
            employee.email or "",
            employee.telephone or "",
            getattr(employee.profile, "employee_status", "") or "",
            employee.profile.get_employee_status_display() if getattr(employee, "profile", None) else "",
        ]).lower()
        if search and search not in searchable_values:
            continue
        if poste and getattr(employee.profile, "employee_status", "") != poste:
            continue
        filtered_employees.append(employee)

    payroll_report = AgentPayroll.objects.select_related("agent", "agent__profile", "admin_user").order_by("-created_at")
    if start_date:
        payroll_report = payroll_report.filter(created_at__date__gte=start_date)
    if end_date:
        payroll_report = payroll_report.filter(created_at__date__lte=end_date)
    if poste:
        payroll_report = payroll_report.filter(agent__profile__employee_status=poste)
    if payroll_status in {PayrollStatus.GENERATED, PayrollStatus.PAID}:
        payroll_report = payroll_report.filter(status=payroll_status)

    payroll_rows = list(payroll_report[:250])
    for payroll in payroll_rows:
        source_meta = payroll.source_meta or {}
        payroll.payroll_plan_id = source_meta.get("payroll_plan_id")
        payroll.custom_label = source_meta.get("custom_label", "")
        payroll.employee_poste_label = payroll.agent.profile.get_employee_status_display() if getattr(payroll.agent, "profile", None) else ""

    report_total_amount = sum((payroll.amount or Decimal('0.00')) for payroll in payroll_rows)
    report_paid_amount = sum((payroll.amount or Decimal('0.00')) for payroll in payroll_rows if payroll.status == PayrollStatus.PAID)
    report_generated_count = len(payroll_rows)
    report_paid_count = sum(1 for payroll in payroll_rows if payroll.status == PayrollStatus.PAID)

    pending_total = sum((Decimal(str(employee.payroll_available_amount or 0)) for employee in filtered_employees), Decimal('0.00'))
    report_pending_amount = report_total_amount - report_paid_amount

    return render(
        request,
        "admins/payroll_center.html",
        {
            "employees": filtered_employees,
            "employee_status_choices": EmployeeStatus.choices,
            "payroll_status_choices": PayrollStatus.choices,
            "payroll_rows": payroll_rows,
            "report_total_amount": report_total_amount,
            "report_paid_amount": report_paid_amount,
            "report_generated_count": report_generated_count,
            "report_paid_count": report_paid_count,
            "pending_total": pending_total,
            "report_pending_amount": report_pending_amount,
            "generated_at": timezone.localtime(),
        },
    )


@admin_panel_required
def user_list(request):
    users = User.objects.select_related("profile").all()
    search = (request.GET.get("search") or "").strip()
    profile_type = request.GET.get("profile_type")
    status = request.GET.get("status")
    start_date = _parse_report_date(request.GET.get("start_date"))
    end_date = _parse_report_date(request.GET.get("end_date"))

    if search:
        users = users.filter(
            Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(email__icontains=search)
            | Q(telephone__icontains=search)
            | Q(nif_or_cin__icontains=search)
        )
    if profile_type:
        users = users.filter(profile__type=profile_type)
    if status == "active":
        users = users.filter(profile__is_blocked=False)
    elif status == "blocked":
        users = users.filter(profile__is_blocked=True)
    if start_date:
        users = users.filter(date_joined__date__gte=start_date)
    if end_date:
        users = users.filter(date_joined__date__lte=end_date)

    users = users.order_by("first_name", "last_name", "email")
    return render(
        request,
        "admins/list_user.html",
        {
            "users": users,
            "list_title": "Utilisateurs",
            "list_subtitle": "Tous les comptes: clients, employes, admins et superadmins.",
            "count_label": "comptes",
            "empty_label": "Aucun utilisateur trouve.",
            "show_user_filters": True,
            "profile_types": ProfileType.choices,
        },
    )


@admin_panel_required
def client_list(request):
    clients = User.objects.select_related("profile", "account").filter(
        profile__type=ProfileType.USER,
    )
    search = (request.GET.get("search") or "").strip()
    status = (request.GET.get("status") or "").strip()
    balance_state = (request.GET.get("balance_state") or "").strip()
    start_date = _parse_report_date(request.GET.get("start_date"))
    end_date = _parse_report_date(request.GET.get("end_date"))

    if search:
        clients = clients.filter(
            Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(email__icontains=search)
            | Q(telephone__icontains=search)
            | Q(nif_or_cin__icontains=search)
        )
    if status == "active":
        clients = clients.filter(profile__is_blocked=False)
    elif status == "blocked":
        clients = clients.filter(profile__is_blocked=True)
    if balance_state == "positive":
        clients = clients.filter(account__amount__gt=0)
    elif balance_state == "zero":
        clients = clients.filter(Q(account__amount=0) | Q(account__isnull=True))
    if start_date:
        clients = clients.filter(date_joined__date__gte=start_date)
    if end_date:
        clients = clients.filter(date_joined__date__lte=end_date)

    clients = clients.order_by("first_name", "last_name", "email")
    return render(
        request,
        "admins/list_user.html",
        {
            "users": clients,
            "list_title": "Clients",
            "list_subtitle": "Tous les comptes client simples.",
            "count_label": "clients",
            "empty_label": "Aucun client trouve.",
            "show_create_client": True,
            "show_client_filters": True,
        },
    )


@admin_panel_required
def client_create(request):
    plan_configurations = PlanConfiguration.objects.filter(is_active=True).order_by("plan_type")
    form_data = {}
    if request.method == "POST":
        form_data = request.POST
        plan_configuration_ids = request.POST.getlist("initial_carnets") or ([request.POST.get("plan_configuration")] if request.POST.get("plan_configuration") else [])

        try:
            with db_transaction.atomic():
                client = _create_client_account(request.POST, files=request.FILES)
                for plan_configuration_id in plan_configuration_ids:
                    if plan_configuration_id and plan_configuration_id != "bank":
                        plan_configuration = PlanConfiguration.objects.filter(pk=plan_configuration_id, is_active=True).first()
                        if plan_configuration is not None:
                            _create_plan_for_client(client, plan_configuration)
            messages.success(request, f"Dossier client cree: {client.email}. Enrolement biometrique obligatoire avant activation.")
            return render(request, "admins/create_client.html", {
                "plan_configurations": plan_configurations,
                "form_data": {},
                "created_client": client,
                "biometric_enrollment_mode": True,
            })
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))

    return render(
        request,
        "admins/create_client.html",
        {
            "plan_configurations": plan_configurations,
            "form_data": form_data,
        },
    )


@admin_panel_required
def employee_create(request):
    form_data = {}
    if request.method == "POST":
        form_data = request.POST
        try:
            employee = _create_employee_account(request.POST, request.user, files=request.FILES)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            messages.success(request, f"Employe cree: {employee.email}.")
            return redirect("agent_list")

    return render(
        request,
        "admins/create_employee.html",
        {
            "form_data": form_data,
            "employee_status_choices": EmployeeStatus.choices,
            "payroll_status_choices": PayrollStatus.choices,
            "default_employee_status": EmployeeStatus.CASHIER,
        },
    )


@admin_panel_required
def user_detail(request, user_id):
    """Affiche le profil complet d'un utilisateur et ses statistiques globales."""
    selected_user = get_object_or_404(
        User.objects.select_related("profile", "account", "agent_info"),
        pk=user_id,
    )

    if request.method == "POST" and request.POST.get("action") == "update_user_account":
        try:
            _update_user_account(request, selected_user)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            messages.success(request, "Compte utilisateur mis a jour.")
        return redirect("admin_user_detail", user_id=selected_user.pk)

    if request.method == "POST" and request.POST.get("action") == "add_signatory":
        full_name = (request.POST.get("signatory_full_name") or "").strip()
        if not full_name:
            messages.error(request, "Le nom du signataire est obligatoire.")
        else:
            limit_raw = (request.POST.get("transaction_limit") or "").strip()
            try:
                limit = None if not limit_raw else _parse_non_negative_amount(limit_raw, "La limite de transaction")
                AccountSignatory.objects.create(
                    account_owner=selected_user, full_name=full_name,
                    relationship=(request.POST.get("relationship") or "").strip(),
                    identification_number=(request.POST.get("identification_number") or "").strip(),
                    photo=request.FILES.get("signatory_photo") or _camera_photo_from_data_url(request.POST.get("signatory_photo_camera"), "signatory_photo"),
                    signature_specimen=request.FILES.get("signature_specimen") or _camera_photo_from_data_url(request.POST.get("signature_specimen_camera"), "signature_specimen"),
                    can_deposit=request.POST.get("can_deposit") == "on",
                    can_withdraw=request.POST.get("can_withdraw") == "on",
                    can_transfer=request.POST.get("can_transfer") == "on",
                    requires_joint_signature=request.POST.get("requires_joint_signature") == "on",
                    transaction_limit=limit,
                )
                messages.success(request, "Droit de signature ajoute au compte.")
            except ValidationError as exc:
                messages.error(request, " ".join(exc.messages))
        return redirect("admin_user_detail", user_id=selected_user.pk)

    if request.method == "POST" and request.POST.get("action") == "delete_signatory":
        AccountSignatory.objects.filter(pk=request.POST.get("signatory_id"), account_owner=selected_user).delete()
        messages.success(request, "Droit de signature retire.")
        return redirect("admin_user_detail", user_id=selected_user.pk)

    if request.method == "POST" and request.POST.get("action") == "delete_user_account":
        if selected_user.pk == request.user.pk:
            messages.error(request, "Vous ne pouvez pas supprimer votre propre compte.")
            return redirect("admin_user_detail", user_id=selected_user.pk)
        selected_user.delete()
        messages.success(request, "Compte utilisateur supprime.")
        return redirect("user_list")

    if request.method == "POST" and request.POST.get("action") == "client_account_transaction":
        try:
            account, transaction_obj = _admin_apply_client_account_transaction(request, selected_user)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            messages.success(
                request,
                f"Transaction appliquee. Nouveau solde client: {account.amount:.2f} HTG.",
            )
        return redirect("admin_user_detail", user_id=selected_user.pk)

    if request.method == "POST" and request.POST.get("action") == "client_plan_transaction":
        try:
            plan, account, amount, days_count, transaction_obj = _admin_apply_client_plan_transaction(request, selected_user)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            operation_details = (
                f"{amount:.2f} HTG"
                if plan.savings_type == "irregular" or request.POST.get("operation") == "debit"
                else f"{days_count} jour(s), {amount:.2f} HTG"
            )
            messages.success(
                request,
                f"Transaction carnet appliquee: {operation_details}, carnet #{plan.pk}. Nouveau solde portefeuille: {account.amount:.2f} HTG.",
            )
        return redirect("admin_user_detail", user_id=selected_user.pk)

    if request.method == "POST" and request.POST.get("action") == "assign_client_plan":
        plan_configuration = PlanConfiguration.objects.filter(
            pk=request.POST.get("plan_configuration"),
            is_active=True,
        ).first()
        if plan_configuration is None:
            messages.error(request, "Veuillez choisir un plan valide.")
        else:
            plan = _create_plan_for_client(selected_user, plan_configuration)
            messages.success(request, f"Plan {plan.plan_type or plan.pk} ajoute au client.")
        return redirect("admin_user_detail", user_id=selected_user.pk)

    plans = list(SavingPlans.objects.filter(user=selected_user).order_by("-created_at"))
    plan_carnets = [p for p in plans if getattr(p, "savings_type", "") == "regular"]
    saving_carnets = [p for p in plans if getattr(p, "savings_type", "") != "regular"]
    for plan in plans:
        sync_plan_balance(plan)
        plan.realtime_target_amount = float(plan.total_target_amount or 0)
        plan.realtime_balance = float(plan.balance or 0)
        plan.realtime_progress_percent = (
            round((plan.realtime_balance / plan.realtime_target_amount) * 100, 1)
            if plan.realtime_target_amount
            else 0
        )
        plan.realtime_deposits_count = plan.deposits.count()

    deposits = Deposit.objects.filter(plan__user=selected_user).select_related("plan").order_by("-created_at")
    withdrawals = Transaction.objects.filter(
        type=TansactionType.WITHDRAWAL,
        meta_data__withdrawal_dict__user=selected_user.pk,
    ).order_by("-created_at")
    transfers = Transaction.objects.filter(
        Q(type=TansactionType.TRANSFER, meta_data__transfer_dict__send_user=selected_user.pk)
        | Q(type=TansactionType.TRANSFER, meta_data__transfer_dict__receive_user=selected_user.pk)
    ).order_by("-created_at")
    related_transactions = Transaction.objects.filter(
        Q(user=selected_user)
        | Q(meta_data__withdrawal_dict__user=selected_user.pk)
        | Q(meta_data__transfer_dict__send_user=selected_user.pk)
        | Q(meta_data__transfer_dict__receive_user=selected_user.pk)
    ).select_related("user").order_by("-created_at", "-pk")
    total_related_transactions = related_transactions.count()

    tx_search = (request.GET.get("tx_search") or "").strip()
    tx_plan = (request.GET.get("tx_plan") or "").strip()
    tx_type = (request.GET.get("tx_type") or "").strip()
    tx_status = (request.GET.get("tx_status") or "").strip()
    tx_start_date = _parse_report_date(request.GET.get("tx_start_date"))
    tx_end_date = _parse_report_date(request.GET.get("tx_end_date"))
    if tx_search:
        related_transactions = related_transactions.filter(
            Q(transaction_code__icontains=tx_search)
            | Q(order_id__icontains=tx_search)
            | Q(sender__email__icontains=tx_search)
            | Q(recipient__email__icontains=tx_search)
        )
    if tx_plan:
        try:
            tx_plan_id = int(tx_plan)
        except (TypeError, ValueError):
            tx_plan_id = None
        if tx_plan_id:
            related_transactions = related_transactions.filter(
                Q(meta_data__deposit_dict__plan=tx_plan_id)
                | Q(meta_data__withdrawal_dict__plan=tx_plan_id)
                | Q(meta_data__payroll_dict__payroll_plan_id=tx_plan_id)
            )
    if tx_type:
        related_transactions = related_transactions.filter(type=tx_type)
    if tx_status:
        related_transactions = related_transactions.filter(status=tx_status)
    if tx_start_date:
        related_transactions = related_transactions.filter(created_at__date__gte=tx_start_date)
    if tx_end_date:
        related_transactions = related_transactions.filter(created_at__date__lte=tx_end_date)

    filtered_transactions_count = related_transactions.count()
    recent_transactions = list(related_transactions[:50])
    for transaction_obj in recent_transactions:
        transaction_obj.display_amount = _extract_transaction_amount(transaction_obj)
        transaction_obj.display_plan = _plan_from_transaction(transaction_obj)

    stats = {
        "plans_count": len(plans),
        "active_plans_count": len([plan for plan in plans if plan.is_active]),
        "completed_plans_count": len([plan for plan in plans if plan.is_end]),
        "savings_balance": sum(float(plan.balance or 0) for plan in plans),
        "account_balance": getattr(getattr(selected_user, "account", None), "amount", 0) or 0,
        "total_deposit_amount": round(sum(_get_effective_deposit_amount(item) for item in deposits), 2),
        "total_withdrawal_amount": round(sum(_extract_transaction_amount(item) for item in withdrawals), 2),
        "total_transfer_amount": round(sum(_extract_transaction_amount(item) for item in transfers), 2),
        "transaction_count": total_related_transactions,
    }

    return render(
        request,
        "admins/user_detail.html",
        {
            "selected_user": selected_user,
            "plans": plans,
            "saving_carnets": saving_carnets,
            "plan_carnets": plan_carnets,
            "recent_transactions": recent_transactions,
            "recent_transactions_count": filtered_transactions_count,
            "transaction_type_choices": TansactionType.choices,
            "transaction_status_choices": Status.choices,
            "stats": stats,
            "agent_pocket": Pocket.objects.filter(agent=selected_user).first(),
            "admin_pocket": PocketAdmin.objects.filter(user=selected_user).first(),
            "plan_configurations": PlanConfiguration.objects.filter(is_active=True).order_by("plan_type"),
            "signatories": selected_user.account_signatories.all(),
        },
    )


# Pocket Views
@admin_panel_required
def transaction_list(request):
    transactions = Transaction.objects.select_related(
        "user",
        "user__profile",
        "sender",
        "sender__profile",
        "recipient",
        "recipient__profile",
    ).order_by("-created_at")

    # Get filter parameters
    transaction_type = request.GET.get("transaction_type")
    status = request.GET.get("status")
    profile_type = request.GET.get("profile_type")
    savings_type = request.GET.get("savings_type")
    start_date = request.GET.get("start_date")
    end_date = request.GET.get("end_date")
    search = (request.GET.get("search") or "").strip()

    # Apply filters
    if transaction_type:
        transactions = transactions.filter(type=transaction_type)

    if status:
        transactions = transactions.filter(status=status)

    if profile_type:
        transactions = transactions.filter(user__profile__type=profile_type)

    if savings_type:
        plan_ids = list(SavingPlans.objects.filter(savings_type=savings_type).values_list("pk", flat=True))
        transactions = transactions.filter(
            Q(meta_data__deposit_dict__savings_type=savings_type)
            | Q(meta_data__withdrawal_dict__savings_type=savings_type)
            | Q(meta_data__payroll_dict__savings_type=savings_type)
            | Q(meta_data__deposit_dict__plan__in=plan_ids)
            | Q(meta_data__withdrawal_dict__plan__in=plan_ids)
            | Q(meta_data__payroll_dict__payroll_plan_id__in=plan_ids)
        )

    if start_date:
        try:
            start_date = datetime.strptime(start_date, "%Y-%m-%d").date()
            transactions = transactions.filter(created_at__date__gte=start_date)
        except ValueError:
            pass

    if end_date:
        try:
            end_date = datetime.strptime(end_date, "%Y-%m-%d").date()
            transactions = transactions.filter(created_at__date__lte=end_date)
        except ValueError:
            pass

    if search:
        transactions = transactions.filter(
            Q(transaction_code__icontains=search)
            | Q(order_id__icontains=search)
            | Q(user__first_name__icontains=search)
            | Q(user__last_name__icontains=search)
            | Q(user__email__icontains=search)
            | Q(user__telephone__icontains=search)
            | Q(user__nif_or_cin__icontains=search)
            | Q(sender__first_name__icontains=search)
            | Q(sender__last_name__icontains=search)
            | Q(sender__email__icontains=search)
            | Q(sender__telephone__icontains=search)
            | Q(sender__nif_or_cin__icontains=search)
            | Q(recipient__first_name__icontains=search)
            | Q(recipient__last_name__icontains=search)
            | Q(recipient__email__icontains=search)
            | Q(recipient__telephone__icontains=search)
            | Q(recipient__nif_or_cin__icontains=search)
        )

    context = {
        "transactions": transactions,
        "transaction_types": TansactionType.choices,
        "statuses": Status.choices,
        "profile_types": ProfileType.choices,
        "savings_type_choices": SAVINGS_TYPE_CHOICES,
    }

    return render(request, "admins/list_transaction.html", context)

@admin_panel_required
def report_list(request):
    transactions = Transaction.objects.select_related(
        "user",
        "user__profile",
        "sender",
        "sender__profile",
        "recipient",
        "recipient__profile",
    ).order_by("-created_at", "-pk")
    transaction_type = request.GET.get("transaction_type")
    status = request.GET.get("status")
    profile_type = request.GET.get("profile_type")
    user_id = request.GET.get("user_id")
    sender_id = request.GET.get("sender_id")
    recipient_id = request.GET.get("recipient_id")
    start_date = _parse_report_date(request.GET.get("start_date"))
    end_date = _parse_report_date(request.GET.get("end_date"))
    start_time = _parse_report_time(request.GET.get("start_time"))
    end_time = _parse_report_time(request.GET.get("end_time"))
    search = (request.GET.get("search") or "").strip()

    if transaction_type:
        transactions = transactions.filter(type=transaction_type)
    if status:
        transactions = transactions.filter(status=status)
    if profile_type:
        transactions = transactions.filter(user__profile__type=profile_type)
    if user_id:
        transactions = transactions.filter(user_id=user_id)
    if sender_id:
        transactions = transactions.filter(sender_id=sender_id)
    if recipient_id:
        transactions = transactions.filter(recipient_id=recipient_id)
    if start_date:
        transactions = transactions.filter(created_at__date__gte=start_date)
    if end_date:
        transactions = transactions.filter(created_at__date__lte=end_date)
    if start_time:
        transactions = transactions.filter(created_at__time__gte=start_time)
    if end_time:
        transactions = transactions.filter(created_at__time__lte=end_time)
    if search:
        transactions = transactions.filter(
            Q(transaction_code__icontains=search)
            | Q(order_id__icontains=search)
            | Q(user__first_name__icontains=search)
            | Q(user__last_name__icontains=search)
            | Q(user__email__icontains=search)
            | Q(sender__first_name__icontains=search)
            | Q(sender__last_name__icontains=search)
            | Q(sender__email__icontains=search)
            | Q(recipient__first_name__icontains=search)
            | Q(recipient__last_name__icontains=search)
            | Q(recipient__email__icontains=search)
        )

    completed_transactions = list(transactions.filter(status=Status.COMPLETE))
    deposit_transactions = [
        item for item in completed_transactions
        if item.type == TansactionType.DEPOSIT
        and not ((item.meta_data or {}).get("deposit_dict", {}) or {}).get("payroll_deposit")
    ]
    withdrawal_transactions = [item for item in completed_transactions if item.type == TansactionType.WITHDRAWAL]
    transfer_transactions = [item for item in completed_transactions if item.type == TansactionType.TRANSFER]
    payroll_transactions = [item for item in completed_transactions if item.type == TansactionType.PAYROLL]

    # Ledger financier: montants Decimal et indicateurs de periode.
    deposit_total = sum((_extract_transaction_decimal(item) for item in deposit_transactions), Decimal("0.00"))
    withdrawal_total = sum((_extract_transaction_decimal(item) for item in withdrawal_transactions), Decimal("0.00"))
    transfer_total = sum((_extract_transaction_decimal(item) for item in transfer_transactions), Decimal("0.00"))
    payroll_total = sum((_extract_transaction_decimal(item) for item in payroll_transactions), Decimal("0.00"))
    net_cashflow = deposit_total - withdrawal_total - payroll_total

    completed_count = len(completed_transactions)
    pending_count = transactions.filter(status=Status.PENDING).count()
    validation_count = transactions.filter(status=Status.WAITING_VALIDATION).count()
    cancelled_count = transactions.filter(status=Status.CANCEL).count()

    # Comparaison avec la periode precedente de meme duree lorsque debut/fin sont fournis.
    previous_period = None
    if start_date and end_date and end_date >= start_date:
        period_days = (end_date - start_date).days + 1
        previous_end = start_date - timedelta(days=1)
        previous_start = previous_end - timedelta(days=period_days - 1)
        previous_qs = Transaction.objects.filter(
            status=Status.COMPLETE,
            created_at__date__gte=previous_start,
            created_at__date__lte=previous_end,
        ).order_by("created_at", "pk")
        previous_items = list(previous_qs)
        previous_net = Decimal("0.00")
        for item in previous_items:
            amount = _extract_transaction_decimal(item)
            if item.type == TansactionType.DEPOSIT and not (((item.meta_data or {}).get("deposit_dict", {}) or {}).get("payroll_deposit")):
                previous_net += amount
            elif item.type in {TansactionType.WITHDRAWAL, TansactionType.PAYROLL}:
                previous_net -= amount
        change_pct = None
        if previous_net != 0:
            change_pct = ((net_cashflow - previous_net) / abs(previous_net) * Decimal("100")).quantize(Decimal("0.1"))
        previous_period = {
            "start": previous_start, "end": previous_end, "net": previous_net,
            "change_pct": change_pct, "count": len(previous_items),
        }

    # Donnees journalieres compactes pour lecture comptable.
    daily_map = {}
    for item in sorted(completed_transactions, key=lambda obj: (obj.created_at, obj.pk)):
        day = timezone.localtime(item.created_at).date()
        row = daily_map.setdefault(day, {"date": day, "deposits": Decimal("0.00"), "withdrawals": Decimal("0.00"), "payroll": Decimal("0.00"), "count": 0})
        amount = _extract_transaction_decimal(item)
        row["count"] += 1
        if item.type == TansactionType.DEPOSIT and not (((item.meta_data or {}).get("deposit_dict", {}) or {}).get("payroll_deposit")):
            row["deposits"] += amount
        elif item.type == TansactionType.WITHDRAWAL:
            row["withdrawals"] += amount
        elif item.type == TansactionType.PAYROLL:
            row["payroll"] += amount
    daily_summary = []
    running = Decimal("0.00")
    for day in sorted(daily_map):
        row = daily_map[day]
        row["net"] = row["deposits"] - row["withdrawals"] - row["payroll"]
        running += row["net"]
        row["running"] = running
        daily_summary.append(row)

    plan_balance = SavingPlans.objects.aggregate(total=Sum("balance"))["total"] or 0
    employee_account_balance = SavingAccount.objects.filter(
        user__profile__type=ProfileType.AGENT,
    ).aggregate(total=Sum("amount"))["total"] or 0
    employee_pocket_balance = Pocket.objects.aggregate(total=Sum("amount"))["total"] or 0
    employee_balance = float(employee_account_balance or 0) + float(employee_pocket_balance or 0)
    admin_balance = PocketAdmin.objects.aggregate(total=Sum("amount"))["total"] or 0
    company_total_balance = float(plan_balance or 0) + employee_balance + float(admin_balance or 0)
    today = timezone.localdate()
    month_start = today.replace(day=1)
    semester_start_month = 1 if today.month <= 6 else 7
    semester_start = today.replace(month=semester_start_month, day=1)
    unfiltered_completed_transactions = list(Transaction.objects.filter(status=Status.COMPLETE).order_by("-created_at", "-pk"))
    daily_balance = _get_report_net_balance(
        item for item in unfiltered_completed_transactions
        if timezone.localtime(item.created_at).date() == today
    )
    monthly_balance = _get_report_net_balance(
        item for item in unfiltered_completed_transactions
        if timezone.localtime(item.created_at).date() >= month_start
    )
    semester_balance = _get_report_net_balance(
        item for item in unfiltered_completed_transactions
        if timezone.localtime(item.created_at).date() >= semester_start
    )
    custom_balance = _get_report_net_balance(completed_transactions)
    daily_withdrawal = _get_report_withdrawal_volume(
        item for item in unfiltered_completed_transactions
        if timezone.localtime(item.created_at).date() == today
    )
    monthly_withdrawal = _get_report_withdrawal_volume(
        item for item in unfiltered_completed_transactions
        if timezone.localtime(item.created_at).date() >= month_start
    )
    semester_withdrawal = _get_report_withdrawal_volume(
        item for item in unfiltered_completed_transactions
        if timezone.localtime(item.created_at).date() >= semester_start
    )
    custom_withdrawal = _get_report_withdrawal_volume(completed_transactions)

    summaries = {
        "plan_balance": plan_balance,
        "employee_balance": round(employee_balance, 2),
        "employee_account_balance": employee_account_balance,
        "employee_pocket_balance": employee_pocket_balance,
        "admin_balance": admin_balance,
        "company_total_balance": round(company_total_balance, 2),
        "deposit_volume": deposit_total,
        "withdrawal_volume": withdrawal_total,
        "transfer_volume": transfer_total,
        "payroll_generated": payroll_total,
        "net_cashflow": net_cashflow,
        "completed_count": completed_count,
        "pending_count": pending_count,
        "validation_count": validation_count,
        "cancelled_count": cancelled_count,
        "daily_balance": daily_balance,
        "monthly_balance": monthly_balance,
        "semester_balance": semester_balance,
        "custom_balance": custom_balance,
        "daily_withdrawal": daily_withdrawal,
        "monthly_withdrawal": monthly_withdrawal,
        "semester_withdrawal": semester_withdrawal,
        "custom_withdrawal": custom_withdrawal,
        "filtered_transactions_count": transactions.count(),
        "filtered_transactions_amount": round(sum(_extract_transaction_amount(item) for item in transactions), 2),
    }
    users = User.objects.select_related("profile").all().order_by("first_name", "last_name", "email")
    active_filters = []
    selected_user = next((item for item in users if str(item.id) == str(user_id)), None) if user_id else None
    selected_sender = next((item for item in users if str(item.id) == str(sender_id)), None) if sender_id else None
    selected_recipient = next((item for item in users if str(item.id) == str(recipient_id)), None) if recipient_id else None
    filter_labels = [
        ("Recherche", search),
        ("Type", dict(TansactionType.choices).get(transaction_type, transaction_type)),
        ("Statut", dict(Status.choices).get(status, status)),
        ("Role", dict(ProfileType.choices).get(profile_type, profile_type)),
        ("Utilisateur", selected_user.get_full_name() or selected_user.email if selected_user else ""),
        ("Expediteur", selected_sender.get_full_name() or selected_sender.email if selected_sender else ""),
        ("Recepteur", selected_recipient.get_full_name() or selected_recipient.email if selected_recipient else ""),
        ("Debut", request.GET.get("start_date")),
        ("Fin", request.GET.get("end_date")),
        ("Heure debut", request.GET.get("start_time")),
        ("Heure fin", request.GET.get("end_time")),
    ]
    for label, value in filter_labels:
        if value:
            active_filters.append({"label": label, "value": value})

    if request.GET.get("export") == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="easywallet_rapport_{timezone.localdate().isoformat()}.csv"'
        response.write("\ufeff")
        writer = csv.writer(response)
        writer.writerow(["Code", "Utilisateur", "Role", "Type", "Montant HTG", "Statut", "Date/heure"])
        for item in transactions.iterator():
            local_dt = timezone.localtime(item.created_at)
            writer.writerow([
                item.transaction_code or item.order_id,
                item.user.get_full_name() or item.user.email,
                getattr(getattr(item.user, "profile", None), "type", "USER"),
                item.get_type_display(),
                str(_extract_transaction_decimal(item)),
                item.get_status_display(),
                local_dt.strftime("%Y-%m-%d %H:%M:%S"),
            ])
        return response

    return render(
        request,
        "admins/report_list.html",
        {
            "reports": transactions[:200],
            "summaries": summaries,
            "transaction_types": TansactionType.choices,
            "statuses": Status.choices,
            "profile_types": ProfileType.choices,
            "users": users,
            "active_filters": active_filters,
            "generated_at": timezone.localtime(),
            "report_period_start": start_date,
            "report_period_end": end_date,
            "previous_period": previous_period,
            "daily_summary": daily_summary[-31:],
        },
    )

@admin_panel_required
def create_pocket(request):
    if request.method == "POST":
        agent_id = request.POST.get("agent")
        amount = request.POST.get("amount")

        if agent_id and amount:

            try:
                agent_profile = Profile.objects.get(
                    user__id=agent_id, type=ProfileType.AGENT
                )
                Pocket.objects.create(
                    admin_user=request.user, agent=agent_profile.user, amount=amount
                )
                return redirect("pocket_list")
            except Profile.DoesNotExist:
                agents = Profile.objects.filter(type=ProfileType.AGENT)
                return render(request, "admins/create_pocket.html", {"agents": agents})

    agents=Profile.objects.filter(type=ProfileType.AGENT).exclude(
        user__user_pocket__isnull=False
    ).select_related("user")

    return render(request, "admins/create_pocket.html", {"agents": agents})

@admin_panel_required
def fund_pocket(request):
    selected_client_id = (request.GET.get("client_id") or "").strip()
    selected_plan_id = (request.GET.get("plan_id") or "").strip()
    last_print_transaction_id = request.session.pop("fund_pocket_last_transaction_id", None)
    clients = User.objects.select_related("profile", "account").filter(
        profile__type=ProfileType.USER
    ).order_by("first_name", "last_name", "email")
    client_plans = SavingPlans.objects.select_related("user").filter(
        user__profile__type=ProfileType.USER,
        is_end=False,
    ).order_by("user__first_name", "user__last_name", "-created_at", "-pk")
    for plan in client_plans:
        day_statuses = [] if plan.savings_type == "irregular" else get_plan_day_statuses(plan)
        plan_start = timezone.localtime(plan.start_at or plan.created_at).date()
        plan_end = timezone.localtime(plan.end_at).date() if plan.end_at else plan_start + timedelta(days=max((plan.period or 1) - 1, 0))
        paid_days = [item for item in day_statuses if item.get("is_paid")]
        due_days = [item for item in day_statuses if item.get("is_due")]
        plan.start_date_label = plan_start.isoformat()
        plan.end_date_label = plan_end.isoformat()
        plan.paid_day_labels = "||".join(item.get("label") or f"Jour {item.get('day')}" for item in paid_days)
        plan.paid_day_numbers = ",".join(str(item.get("day")) for item in paid_days if item.get("day"))
        plan.due_day_numbers = ",".join(str(item.get("day")) for item in due_days if item.get("day"))
        plan.paid_days_count = len(paid_days)
    recent_transactions = Transaction.objects.filter(
        type__in=[TansactionType.DEPOSIT, TansactionType.WITHDRAWAL],
    ).filter(
        Q(meta_data__deposit_dict__admin_direct=True)
        | Q(meta_data__withdrawal_dict__admin_direct=True)
    ).select_related("user", "sender", "recipient").order_by("-created_at", "-pk")[:200]
    for transaction_obj in recent_transactions:
        transaction_obj.passbook_has_pending_lines = False
        plan = _plan_from_transaction(transaction_obj)
        if plan is None:
            continue
        entries, _ = _build_passbook_entries(plan)
        printed = set(PassbookPrintedEntry.objects.filter(plan=plan).values_list("transaction_id", "entry_index"))
        transaction_obj.passbook_has_pending_lines = any(
            entry["transaction_id"] == transaction_obj.pk
            and (entry["transaction_id"], entry["entry_index"]) not in printed
            for entry in entries
        )

    if request.method == "POST":
        client_id = request.POST.get("client_id")
        if not client_id and request.POST.get("agent_pocket"):
            agent_id = request.POST.get("agent_pocket")
            try:
                amount = _parse_positive_amount(request.POST.get("amount"))
                agent_profile = Profile.objects.get(user__id=agent_id, type=ProfileType.AGENT)
                credit_agent_pocket(agent_profile.user, amount, admin_user=request.user)
                messages.success(request, f"Pocket employe kredite: {amount:.2f} HTG.")
                return redirect("fund_pocket")
            except Profile.DoesNotExist:
                messages.error(request, "Chwazi yon employe valid.")
            except ValidationError as exc:
                messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))
            return redirect("fund_pocket")

        plan_id = (request.POST.get("plan_id") or "").strip()
        selected_client_id = client_id or ""
        selected_plan_id = plan_id
        try:
            selected_user = User.objects.select_related("profile").get(
                pk=client_id,
                profile__type=ProfileType.USER,
            )
            if plan_id:
                plan, account, amount, days_count, transaction_obj = _admin_apply_client_plan_transaction(request, selected_user)
                operation_label = "Depo" if request.POST.get("operation") == "credit" else "Retrait"
                request.session["fund_pocket_last_transaction_id"] = transaction_obj.pk
                operation_details = (
                    f"{amount:.2f} HTG"
                    if plan.savings_type == "irregular" or request.POST.get("operation") == "debit"
                    else f"{days_count} jou, {amount:.2f} HTG"
                )
                messages.success(
                    request,
                    f"{operation_label} sou kanè #{plan.pk} an anrejistre ({operation_details}). Nouvo balans: {float(account.amount or 0):.2f} HTG.",
                )
                return redirect("fund_pocket")
            account, transaction_obj = _admin_apply_client_account_transaction(request, selected_user)
            operation_label = "Depo" if request.POST.get("operation") == "credit" else "Retrait"
            request.session["fund_pocket_last_transaction_id"] = transaction_obj.pk
            messages.success(
                request,
                f"{operation_label} kliyan an anrejistre. Nouvo balans: {float(account.amount or 0):.2f} HTG.",
            )
            return redirect("fund_pocket")
        except User.DoesNotExist:
            messages.error(request, "Chwazi yon kliyan valid.")
        except ValidationError as exc:
            messages.error(request, exc.messages[0] if hasattr(exc, "messages") else str(exc))

    return render(
        request,
        "admins/fund_pocket.html",
        {
            "clients": clients,
            "client_plans": client_plans,
            "recent_transactions": recent_transactions,
            "selected_client_id": selected_client_id,
            "selected_plan_id": selected_plan_id,
            "last_print_transaction_id": last_print_transaction_id,
        },
    )

@admin_panel_required
def notifications_view(request):
    if request.method == "POST":
        action = (request.POST.get("action") or "").strip()
        if action == "create_incident":
            title = (request.POST.get("title") or "").strip()
            description = (request.POST.get("description") or "").strip()
            if not title or not description:
                messages.error(request, "Titre ak description incident lan obligatwa.")
            else:
                priority = request.POST.get("priority") or IncidentPriority.MEDIUM
                if priority not in IncidentPriority.values:
                    priority = IncidentPriority.MEDIUM
                incident = Incident.objects.create(
                    title=title, description=description,
                    category=(request.POST.get("category") or "Systeme").strip()[:80],
                    priority=priority, reported_by=request.user,
                )
                SystemNotification.objects.create(
                    category="incident",
                    severity=NotificationSeverity.CRITICAL if priority == IncidentPriority.CRITICAL else NotificationSeverity.WARNING,
                    title=f"Nouvel incident {incident.reference}",
                    message=incident.title, source="Centre d'incidents",
                    action_url=f"?tab=incidents&incident={incident.pk}",
                )
                messages.success(request, f"Incident {incident.reference} anrejistre.")
            return redirect("admin_notifications")
        if action == "incident_status":
            incident = get_object_or_404(Incident, pk=request.POST.get("incident_id"))
            status = request.POST.get("status")
            if status in IncidentStatus.values:
                incident.status = status
                incident.resolution_notes = (request.POST.get("resolution_notes") or incident.resolution_notes).strip()
                incident.assigned_to = request.user
                incident.save()
                messages.success(request, f"{incident.reference}: statut mete ajou.")
            return redirect("admin_notifications")
        if action == "mark_read":
            SystemNotification.objects.filter(pk=request.POST.get("notification_id")).update(is_read=True)
            return redirect("admin_notifications")
        if action == "mark_all_read":
            SystemNotification.objects.filter(Q(recipient=request.user) | Q(recipient__isnull=True), is_read=False).update(is_read=True)
            return redirect("admin_notifications")
        if action == "approve_agent" and request.user.profile.type == "SUPERADMIN":
            try:
                transaction = Transaction.objects.get(pk=request.POST.get("transaction_id"))
                user = User.objects.get(pk=transaction.meta_data['agent_info_dict']['user'])
                user.profile.type = ProfileType.AGENT
                user.agent_info.status = AgentStatus.COMPLETE
                user.agent_info.save(); user.profile.save()
                transaction.recipient = request.user; transaction.save(update_fields=["recipient", "updated_at"])
                transaction.append_history("Demande employe approuvee", actor=request.user, details=f"Le compte de {user.get_full_name() or user.email} a ete active comme employe.", status=Status.COMPLETE)
                messages.success(request, "Demande employe approuvee.")
            except (Transaction.DoesNotExist, User.DoesNotExist, KeyError, AttributeError):
                messages.error(request, "Impossible d'approuver cette demande employe.")
            return redirect("admin_notifications")

    search = (request.GET.get("search") or "").strip()
    category = (request.GET.get("category") or "").strip()
    severity = (request.GET.get("severity") or "").strip()
    notifications = SystemNotification.objects.filter(Q(recipient=request.user) | Q(recipient__isnull=True), is_archived=False)
    incidents = Incident.objects.select_related("reported_by", "assigned_to").all()
    if search:
        notifications = notifications.filter(Q(title__icontains=search) | Q(message__icontains=search) | Q(source__icontains=search))
        incidents = incidents.filter(Q(reference__icontains=search) | Q(title__icontains=search) | Q(description__icontains=search))
    if category:
        notifications = notifications.filter(category=category)
    if severity:
        notifications = notifications.filter(severity=severity)
    agent_requests = Transaction.objects.filter(status=Status.PENDING, type=TansactionType.AGENT_REQUEST).order_by("-created_at", "-pk")
    context = {
        "notifications": notifications[:100], "incidents": incidents[:100], "agent_requests": agent_requests,
        "unread_count": notifications.filter(is_read=False).count(),
        "open_incidents": Incident.objects.exclude(status__in=[IncidentStatus.RESOLVED, IncidentStatus.CLOSED]).count(),
        "critical_incidents": Incident.objects.filter(priority=IncidentPriority.CRITICAL).exclude(status__in=[IncidentStatus.RESOLVED, IncidentStatus.CLOSED]).count(),
        "incident_priorities": IncidentPriority.choices, "incident_statuses": IncidentStatus.choices,
    }
    return render(request, "admins/notifications.html", context)


@admin_panel_required
def manage_plan_configurations(request):
    edit_id = request.GET.get("edit")
    plan_to_edit = None
    if edit_id:
        try:
            plan_to_edit = PlanConfiguration.objects.get(pk=edit_id)
        except PlanConfiguration.DoesNotExist:
            plan_to_edit = None

    if request.method == "POST":
        action = request.POST.get("action", "save")
        action_plan_id = request.POST.get("action_plan_id")
        if action in {"toggle", "duplicate"} and action_plan_id:
            source = get_object_or_404(PlanConfiguration, pk=action_plan_id)
            if action == "toggle":
                source.is_active = not source.is_active
                source.save(update_fields=["is_active", "updated_at"])
                messages.success(request, f"Le plan {source.plan_type} est maintenant {'actif' if source.is_active else 'inactif'}.")
            else:
                base_name = f"{source.plan_type} - Copie"
                name = base_name
                suffix = 2
                while PlanConfiguration.objects.filter(plan_type=name).exists():
                    name = f"{base_name} {suffix}"
                    suffix += 1
                source.pk = None
                source.plan_type = name
                source.is_active = False
                source.save()
                messages.success(request, f"Copie créée : {source.plan_type}. Vérifiez-la avant activation.")
            return redirect("manage_plan_configurations")

        plan_id = request.POST.get("plan_id")
        instance = PlanConfiguration.objects.filter(pk=plan_id).first() if plan_id else None
        form = PlanConfigurationForm(request.POST, instance=instance)
        if form.is_valid():
            saved_plan = form.save()
            saved_plan.saving_plans.update(
                plan_type=saved_plan.plan_type,
                savings_type=saved_plan.savings_type,
                amount=saved_plan.amount,
                book_price=saved_plan.book_price,
                period=saved_plan.duration_days,
                agent_gain_percentage=saved_plan.agent_gain_percentage,
                admin_gain_percentage=saved_plan.admin_gain_percentage,
                agent_activation_payroll_percentage=saved_plan.agent_activation_payroll_percentage,
                agent_deposit_payroll_percentage=saved_plan.agent_deposit_payroll_percentage,
                agent_withdrawal_payroll_percentage=saved_plan.agent_withdrawal_payroll_percentage,
                agent_transfer_payroll_percentage=saved_plan.agent_transfer_payroll_percentage,
                admin_activation_payroll_percentage=saved_plan.admin_activation_payroll_percentage,
                admin_deposit_payroll_percentage=saved_plan.admin_deposit_payroll_percentage,
                admin_withdrawal_payroll_percentage=saved_plan.admin_withdrawal_payroll_percentage,
                admin_transfer_payroll_percentage=saved_plan.admin_transfer_payroll_percentage,
                easywallet_to_gourde_rate=saved_plan.easywallet_to_gourde_rate,
            )
            return redirect("manage_plan_configurations")
    else:
        form = PlanConfigurationForm(instance=plan_to_edit)

    plans = PlanConfiguration.objects.all()
    search = (request.GET.get("search") or "").strip()
    savings_type = request.GET.get("savings_type")
    status = request.GET.get("status")
    min_amount = (request.GET.get("min_amount") or "").strip()
    max_amount = (request.GET.get("max_amount") or "").strip()

    if search:
        plans = plans.filter(plan_type__icontains=search)
    if savings_type:
        plans = plans.filter(savings_type=savings_type)
    if status == "active":
        plans = plans.filter(is_active=True)
    elif status == "inactive":
        plans = plans.filter(is_active=False)
    try:
        if min_amount:
            plans = plans.filter(amount__gte=float(min_amount))
        if max_amount:
            plans = plans.filter(amount__lte=float(max_amount))
    except ValueError:
        pass

    plans = plans.order_by("plan_type")
    all_plans = PlanConfiguration.objects.all()
    plan_stats = {
        "total": all_plans.count(),
        "active": all_plans.filter(is_active=True).count(),
        "inactive": all_plans.filter(is_active=False).count(),
        "subscriptions": SavingPlans.objects.filter(plan_configuration__isnull=False).count(),
    }
    return render(request, "admins/manage_plans.html", {
        "form": form,
        "plans": plans,
        "plan_to_edit": plan_to_edit,
        "plan_stats": plan_stats,
        "savings_type_choices": SAVINGS_TYPE_CHOICES,
    })


@admin_panel_required
def manage_home_banners(request):
    enterprise = request.enterprise
    edit_id = request.GET.get("edit")
    banner_to_edit = None
    if edit_id:
        banner_to_edit = get_object_or_404(HomeBanner, pk=edit_id, enterprise=enterprise)

    if request.method == "POST":
        action = request.POST.get("action", "save")
        action_banner_id = request.POST.get("action_banner_id")
        if action in {"toggle", "duplicate"} and action_banner_id:
            source = get_object_or_404(HomeBanner, pk=action_banner_id, enterprise=enterprise)
            if action == "toggle":
                source.is_active = not source.is_active
                source.save(update_fields=["is_active", "updated_at"])
                messages.success(request, f"La bannière est maintenant {'active' if source.is_active else 'inactive'}.")
            else:
                source.pk = None
                source.title = f"{source.title} - Copie"
                source.is_active = False
                source.order = HomeBanner.objects.filter(enterprise=enterprise).count() + 1
                source.save()
                messages.success(request, "Bannière dupliquée en mode inactif.")
            return redirect("manage_home_banners")

        banner_id = request.POST.get("banner_id")
        instance = get_object_or_404(HomeBanner, pk=banner_id, enterprise=enterprise) if banner_id else None
        form = HomeBannerForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            banner = form.save(commit=False)
            banner.enterprise = enterprise
            banner.save()
            messages.success(request, "Bannière enregistrée avec succès.")
            return redirect("manage_home_banners")
    else:
        form = HomeBannerForm(instance=banner_to_edit)

    banners = HomeBanner.objects.filter(enterprise=enterprise)
    search = (request.GET.get("search") or "").strip()
    status = request.GET.get("status")
    start_date = _parse_report_date(request.GET.get("start_date"))
    end_date = _parse_report_date(request.GET.get("end_date"))

    if search:
        banners = banners.filter(
            Q(title__icontains=search)
            | Q(subtitle__icontains=search)
            | Q(description__icontains=search)
        )
    if status == "active":
        banners = banners.filter(is_active=True)
    elif status == "inactive":
        banners = banners.filter(is_active=False)
    if start_date:
        banners = banners.filter(created_at__date__gte=start_date)
    if end_date:
        banners = banners.filter(created_at__date__lte=end_date)

    banners = banners.order_by("order", "-created_at")
    all_banners = HomeBanner.objects.filter(enterprise=enterprise)
    banner_stats = {
        "total": all_banners.count(),
        "live": sum(1 for item in all_banners if item.publication_status == "live"),
        "scheduled": sum(1 for item in all_banners if item.publication_status == "scheduled"),
        "expired": sum(1 for item in all_banners if item.publication_status == "expired"),
    }
    return render(request, "admins/manage_home_banners.html", {
        "form": form,
        "banners": banners,
        "banner_to_edit": banner_to_edit,
        "banner_stats": banner_stats,
        "enterprise": enterprise,
    })


@admin_panel_required
def delete_home_banner(request, pk):
    banner = get_object_or_404(HomeBanner, pk=pk, enterprise=request.enterprise)
    if request.method == "POST":
        banner.delete()
    return redirect("manage_home_banners")


@admin_panel_required
def site_settings_view(request):
    """Permet a l'administration de piloter apparence, documents et droits."""
    enterprise = request.enterprise
    settings_obj = EnterpriseSettings.for_enterprise(enterprise)
    can_manage_roles = getattr(request.user.profile, "type", None) == ProfileType.SUPERADMIN
    can_manage_access = getattr(request.user.profile, "type", None) in {ProfileType.ADMIN, ProfileType.SUPERADMIN}

    identity_form = EnterpriseIdentityForm(instance=enterprise)
    branding_form = EnterpriseBrandingForm(instance=settings_obj)
    operations_form = EnterpriseOperationsForm(instance=settings_obj)
    role_form = RoleAssignmentForm()
    access_form = AccessControlForm()
    banner_edit = get_object_or_404(HomeBanner, pk=request.GET.get("banner_edit"), enterprise=enterprise) if request.GET.get("banner_edit") else None
    banner_form = HomeBannerForm(instance=banner_edit)

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "banner_settings":
            banner_id = request.POST.get("banner_id")
            instance = get_object_or_404(HomeBanner, pk=banner_id, enterprise=enterprise) if banner_id else None
            banner_form = HomeBannerForm(request.POST, request.FILES, instance=instance)
            if banner_form.is_valid():
                banner = banner_form.save(commit=False)
                banner.enterprise = enterprise
                banner.is_active = True
                banner.save()
                messages.success(request, "Bannière enregistrée avec succès.")
                return redirect("site_settings")

        if action in {"banner_toggle", "banner_delete"}:
            banner = get_object_or_404(HomeBanner, pk=request.POST.get("banner_id"), enterprise=enterprise)
            if action == "banner_toggle":
                banner.is_active = not banner.is_active
                banner.save(update_fields=["is_active", "updated_at"])
                messages.success(request, "Statut de la bannière mis à jour.")
            else:
                banner.delete()
                messages.success(request, "Bannière supprimée.")
            return redirect("site_settings")

        if action == "identity_settings":
            identity_form = EnterpriseIdentityForm(request.POST, instance=enterprise)
            if identity_form.is_valid():
                identity_form.save()
                messages.success(request, "Idantite antrepriz la mete ajou.")
                return redirect("site_settings")

        if action == "branding_settings":
            branding_form = EnterpriseBrandingForm(
                request.POST, request.FILES, instance=settings_obj
            )
            if branding_form.is_valid():
                branding_form.save()
                messages.success(request, "Mak ak koule antrepriz la mete ajou.")
                return redirect("site_settings")

        if action in {"operations_settings", "site_settings"}:
            operations_form = EnterpriseOperationsForm(
                request.POST, request.FILES, instance=settings_obj
            )
            if operations_form.is_valid():
                operations_form.save()
                messages.success(request, "Reg ak dokiman antrepriz la mete ajou.")
                return redirect("site_settings")

        if action == "appearance_settings":
            appearance_mode = (request.POST.get("appearance_mode") or "").strip().lower()
            if appearance_mode not in {"dark", "light"}:
                messages.error(request, "Mode d'apparence invalide.")
                return redirect("site_settings")
            settings_obj.appearance_mode = appearance_mode
            settings_obj.save(update_fields=["appearance_mode"])
            messages.success(request, "Tem antrepriz la mete ajou.")
            return redirect("site_settings")

        if action == "assign_role":
            if not can_manage_roles:
                messages.error(request, "Seul un superadmin peut modifier les roles.")
                return redirect("site_settings")

            role_form = RoleAssignmentForm(request.POST)
            if role_form.is_valid():
                target_user = get_object_or_404(User, pk=role_form.cleaned_data["user_id"])
                profile, _ = Profile.objects.get_or_create(user=target_user, defaults={"type": ProfileType.USER})
                profile.type = role_form.cleaned_data["profile_type"]
                profile.save(update_fields=["type"])
                _sync_role_permissions(target_user, profile.type)
                messages.success(request, f"Le role de {target_user.email} a ete mis a jour.")
                return redirect("site_settings")

        if action == "update_access":
            if not can_manage_access:
                messages.error(request, "Vous n'avez pas l'autorisation de modifier ces acces.")
                return redirect("site_settings")

            access_form = AccessControlForm(request.POST)
            if access_form.is_valid():
                target_user = get_object_or_404(User, pk=access_form.cleaned_data["user_id"])
                profile, _ = Profile.objects.get_or_create(user=target_user, defaults={"type": ProfileType.USER})

                if target_user == request.user:
                    messages.error(request, "Vous ne pouvez pas vous bloquer vous-meme.")
                    return redirect("site_settings")

                if profile.type == ProfileType.SUPERADMIN and not can_manage_roles:
                    messages.error(request, "Seul un superadmin peut modifier un autre superadmin.")
                    return redirect("site_settings")

                profile.is_blocked = access_form.cleaned_data["is_blocked"]
                profile.set_custom_access_sections(access_form.cleaned_data["access_sections"])
                profile.save(update_fields=["is_blocked", "uses_custom_access", "access_sections"])

                target_user.is_active = not profile.is_blocked
                target_user.save(update_fields=["is_active"])
                messages.success(request, f"Les acces de {target_user.email} ont ete mis a jour.")
                return redirect("site_settings")

        if action == "reset_access":
            if not can_manage_access:
                messages.error(request, "Vous n'avez pas l'autorisation de modifier ces acces.")
                return redirect("site_settings")

            target_user = get_object_or_404(User, pk=request.POST.get("user_id"))
            profile, _ = Profile.objects.get_or_create(user=target_user, defaults={"type": ProfileType.USER})

            if target_user == request.user:
                messages.error(request, "Vous ne pouvez pas reinitialiser vos propres acces ici.")
                return redirect("site_settings")

            profile.is_blocked = False
            profile.reset_access_sections()
            profile.save(update_fields=["is_blocked", "uses_custom_access", "access_sections"])
            target_user.is_active = True
            target_user.save(update_fields=["is_active"])
            messages.success(request, f"Les acces par defaut de {target_user.email} ont ete restaures.")
            return redirect("site_settings")

    users = User.objects.select_related("profile").filter(
        enterprise_memberships__enterprise=enterprise,
        enterprise_memberships__is_active=True,
    ).distinct().order_by("first_name", "last_name", "email")
    settings_banners = HomeBanner.objects.filter(enterprise=enterprise).order_by("order", "-created_at")
    subscription_plans = [
        {"name": "Mensuel", "price": 20, "period": "1 mois", "duration": "30 jours", "highlight": False},
        {"name": "Trimestriel", "price": 50, "period": "3 mois", "duration": "90 jours", "highlight": True},
        {"name": "Annuel", "price": 200, "period": "1 an", "duration": "365 jours", "highlight": False},
    ]
    for current_user in users:
        current_user.profile, _ = Profile.objects.get_or_create(
            user=current_user,
            defaults={"type": ProfileType.USER},
        )

    return render(
        request,
        "admins/site_settings.html",
        {
            "enterprise": enterprise,
            "identity_form": identity_form,
            "branding_form": branding_form,
            "operations_form": operations_form,
            "role_form": role_form,
            "access_form": access_form,
            "users": users,
            "can_manage_roles": can_manage_roles,
            "can_manage_access": can_manage_access,
            "settings_banners": settings_banners,
            "banner_form": banner_form,
            "banner_edit": banner_edit,
            "subscription_plans": subscription_plans,
        },
    )

@admin_panel_required
def transaction_print(request, transaction_id):
    """Vue compacte pour imprimante de livret / reçu. Le dialogue système choisit l'imprimante."""
    item = get_object_or_404(
        Transaction.objects.select_related('user', 'sender', 'recipient'), pk=transaction_id
    )
    plan = _plan_from_transaction(item)
    entries = []
    print_pages = []
    if plan is not None:
        entries, _ = _build_passbook_entries(plan)
        printed = set(PassbookPrintedEntry.objects.filter(plan=plan).values_list("transaction_id", "entry_index"))
        entries = [
            entry for entry in entries
            if entry["transaction_id"] and (entry["transaction_id"], entry["entry_index"]) not in printed
        ]
        printer, _ = PassbookPrinterSettings.objects.get_or_create(user=request.user)
        print_pages = _passbook_print_pages(entries, len(printed), printer.rows_per_page)
    return render(request, 'admins/transaction_print.html', {
        'transaction': item,
        'plan': plan,
        'entries': entries,
        'print_pages': print_pages,
    })


@admin_panel_required
@require_POST
def client_biometric_begin(request, user_id):
    try:
        client = get_object_or_404(User, pk=user_id)
        server = _webauthn_server(request)
        existing = [{'type': 'public-key', 'id': bytes(c.credential_id)} for c in client.biometric_credentials.all()]
        options, state = server.register_begin(
            {'id': str(client.pk).encode(), 'name': client.email, 'displayName': client.get_full_name() or client.email},
            credentials=existing, user_verification='required',
        )
        request.session[f'admin_webauthn_register_state_{client.pk}'] = state
        public = _webauthn_creation_options_json(options)
        return JsonResponse({'ok': True, 'options': public})
    except Exception as exc:
        return JsonResponse({'ok': False, 'error': str(exc) or 'Preparation biometrique impossible.'}, status=400)

@admin_panel_required
@require_POST
def signatory_biometric_begin(request, signatory_id):
    signatory = get_object_or_404(AccountSignatory, pk=signatory_id)
    try:
        server = _webauthn_server(request)
        existing = ([{'type': 'public-key', 'id': bytes(signatory.biometric_credential_id)}]
                    if signatory.biometric_credential_id else [])
        options, state = server.register_begin(
            {'id': f'signatory-{signatory.pk}'.encode(), 'name': signatory.full_name,
             'displayName': signatory.full_name},
            credentials=existing, user_verification='required',
        )
        public = _webauthn_creation_options_json(options)
        request.session[f'signatory_webauthn_state_{signatory.pk}'] = state
        return JsonResponse({'ok': True, 'options': public})
    except (ValueError, TypeError, KeyError) as exc:
        return JsonResponse({'ok': False, 'error': str(exc) or 'Préparation WebAuthn impossible.'}, status=400)


@admin_panel_required
@require_POST
def signatory_biometric_complete(request, signatory_id):
    signatory = get_object_or_404(AccountSignatory, pk=signatory_id)
    state = request.session.pop(f'signatory_webauthn_state_{signatory.pk}', None)
    if not state:
        return JsonResponse({'ok': False, 'error': 'Session biometrique expiree.'}, status=400)
    try:
        auth_data = _webauthn_server(request).register_complete(state, json.loads(request.body.decode()))
        credential = auth_data.credential_data
        credential_id = bytes(credential.credential_id)
        if (BiometricCredential.objects.filter(credential_id=credential_id).exists()
                or AccountSignatory.objects.exclude(pk=signatory.pk).filter(biometric_credential_id=credential_id).exists()):
            raise ValueError("Identifiant WebAuthn déjà associé à un autre dossier.")
        signatory.biometric_credential_id = credential_id
        signatory.biometric_public_key = cbor.encode(dict(credential.public_key))
        signatory.biometric_sign_count = auth_data.counter or 0
        signatory.save(update_fields=['biometric_credential_id','biometric_public_key','biometric_sign_count','updated_at'])
        return JsonResponse({'ok': True})
    except (ValueError, TypeError, KeyError) as exc:
        return JsonResponse({'ok': False, 'error': str(exc) or 'Enregistrement WebAuthn impossible.'}, status=400)


@admin_panel_required
@require_POST
def client_biometric_complete(request, user_id):
    try:
        client = get_object_or_404(User, pk=user_id)
        server = _webauthn_server(request)
        payload = json.loads(request.body.decode())
        state = request.session.pop(f'admin_webauthn_register_state_{client.pk}', None)
        if not state:
            return JsonResponse({'ok': False, 'error': 'Session biometrique expiree.'}, status=400)
        auth_data = server.register_complete(state, payload)
        credential = auth_data.credential_data
        # La biometrie ne peut activer que le meme dossier dont la piece KYC a ete validee.
        if client.kyc_document_status != 'VALIDATED':
            return JsonResponse({'ok': False, 'error': 'Activation refusee : la piece du client n est pas validee.'}, status=400)
        if not client.id_document_photo or not client.id_document_back_photo:
            return JsonResponse({'ok': False, 'error': 'Activation refusee : recto/verso de la piece manquants.'}, status=400)
        if not client.id_document_expiry_date or client.id_document_expiry_date < timezone.localdate():
            return JsonResponse({'ok': False, 'error': 'Activation refusee : piece expiree ou date expiration absente.'}, status=400)

        with db_transaction.atomic():
            _store_biometric_credential(client, auth_data, 'Appareil WebAuthn client')
            if not client.is_active:
                client.is_active = True
                client.save(update_fields=['is_active'])
        return JsonResponse({'ok': True, 'activated': True})
    except Exception as exc:
        return JsonResponse({'ok': False, 'error': str(exc) or 'Enregistrement biometrique impossible.'}, status=400)


@admin_panel_required
@require_POST
def client_withdrawal_biometric_begin(request, user_id):
    try:
        client = get_object_or_404(User, pk=user_id, profile__type=ProfileType.USER)
        credentials = _client_webauthn_credentials(client)
        if not credentials:
            return JsonResponse({'ok': False, 'error': 'Pa gen empreinte ki anrejistre sou dosye kliyan sa a.'}, status=400)
        server = _webauthn_server(request)
        options, state = server.authenticate_begin(credentials, user_verification='required')
        request.session[f'admin_webauthn_auth_state_{client.pk}'] = state
        return JsonResponse({'ok': True, 'options': _webauthn_request_options_json(options)})
    except Exception as exc:
        return JsonResponse({'ok': False, 'error': str(exc) or 'Preparasyon biometric kliyan an enposib.'}, status=400)


@admin_panel_required
@require_POST
def client_withdrawal_biometric_complete(request, user_id):
    try:
        client = get_object_or_404(User, pk=user_id, profile__type=ProfileType.USER)
        credentials = _client_webauthn_credentials(client)
        payload = json.loads(request.body.decode())
        state = request.session.pop(f'admin_webauthn_auth_state_{client.pk}', None)
        if not state:
            return JsonResponse({'ok': False, 'error': 'Session biometric kliyan an expire.'}, status=400)
        verified = _webauthn_server(request).authenticate_complete(state, credentials, payload)
        credential = client.biometric_credentials.filter(credential_id=bytes(verified.credential_id)).first()
        if credential is not None:
            credential.sign_count = max(credential.sign_count or 0, getattr(verified, 'counter', 0) or 0)
            credential.last_used_at = timezone.now()
            credential.save(update_fields=['sign_count', 'last_used_at'])
        token = get_random_string(32)
        request.session[f'client_withdrawal_bio_verified_{client.pk}'] = token
        return JsonResponse({'ok': True, 'token': token})
    except Exception as exc:
        return JsonResponse({'ok': False, 'error': str(exc) or 'Verification empreinte kliyan an enposib.'}, status=400)
