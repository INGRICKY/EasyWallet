from functools import wraps
from datetime import datetime

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction as db_transaction
from django.db.models import Count, Prefetch, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import resolve
from django.utils import timezone
from django.utils.crypto import get_random_string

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
)
from savings.forms import PocketForm, PlanConfigurationForm
from savings.views import (
    get_next_payable_days,
    get_withdrawable_paid_days,
    normalize_withdrawal_mode,
    sync_plan_balance,
    WITHDRAWAL_MODE_DIRECT,
    WITHDRAWAL_MODE_LABELS,
)
from .forms import AccessControlForm, HomeBannerForm, RoleAssignmentForm, SiteSettingsForm
from .models import HomeBanner, SiteSettings

from accounts.models import EmployeeStatus, ProfileType, Profile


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
        if profile_type not in ADMIN_PANEL_ROLES and not has_section_access:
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


def _admin_apply_client_account_transaction(request, selected_user):
    operation = request.POST.get("operation")
    amount = _parse_positive_amount(request.POST.get("amount"))
    note = (request.POST.get("note") or "").strip()

    if operation not in {"credit", "debit"}:
        raise ValidationError("Type d'operation invalide.")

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
    return account


def _admin_apply_client_plan_transaction(request, selected_user):
    operation = request.POST.get("operation")
    plan_id = request.POST.get("plan_id")
    try:
        days_count = int(request.POST.get("days_count") or 0)
    except (TypeError, ValueError):
        raise ValidationError("Veuillez saisir un nombre de jours valide.")

    if days_count <= 0:
        raise ValidationError("Le nombre de jours doit etre superieur a zero.")
    if operation not in {"credit", "debit"}:
        raise ValidationError("Type d'operation invalide.")

    plan = get_object_or_404(SavingPlans, pk=plan_id, user=selected_user)
    note = (request.POST.get("note") or "").strip()
    withdrawal_mode = normalize_withdrawal_mode(request.POST.get("withdrawal_mode"))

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
                "user": selected_user.pk,
                "amount": amount,
                "batch_total_amount": amount,
                "payment_times": len(target_days),
                "start_day": min(target_days),
                "end_day": max(target_days),
                "target_days": target_days,
                "note": note,
            }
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
                "user": selected_user.pk,
                "amount": amount,
                "selected_days": target_days,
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
            details=note or f"{WITHDRAWAL_MODE_LABELS[withdrawal_mode] if operation == 'debit' else 'Credit'}: {len(target_days)} jour(s), {amount:.2f} HTG, carnet #{plan.pk}.",
            status=Status.COMPLETE,
        )

    sync_plan_balance(plan)
    return plan, account, amount, len(target_days)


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
    profile_payroll_amount = float(getattr(getattr(employee, "profile", None), "employee_payroll_amount", 0) or 0)
    total_amount = sum(entry.payroll_amount for entry in pending_entries) if entries_count else profile_payroll_amount
    return round(float(total_amount or 0), 2)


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
    profile_payroll_amount = float(getattr(getattr(employee, "profile", None), "employee_payroll_amount", 0) or 0)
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
                "generated_at": timezone.now().isoformat(),
                "base_employee_payroll": profile_payroll_amount,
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
                    "amount": payroll.amount,
                    "base_employee_payroll": profile_payroll_amount,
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
        employee.pending_payroll_total_amount = round(sum(entry.payroll_amount for entry in pending_entries), 2)
        employee.pending_payroll_base_total = round(sum(entry.base_amount for entry in pending_entries), 2)
        employee.employee_payroll_amount = float(getattr(employee.profile, "employee_payroll_amount", 0) or 0)
        employee.payroll_available_amount = employee.pending_payroll_total_amount or employee.employee_payroll_amount
        employee.pending_payroll_event_stats = [event_totals[event_value] for event_value, _ in PayrollEventType.choices]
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

    client = User.objects.create_user(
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
        user=client,
        defaults={"type": ProfileType.USER},
    )
    SavingAccount.objects.get_or_create(user=client)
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

    if request.FILES.get("identity_photo"):
        selected_user.identity_photo = request.FILES["identity_photo"]
    if request.FILES.get("id_document_photo"):
        selected_user.id_document_photo = request.FILES["id_document_photo"]

    selected_user.save(update_fields=[
        "email",
        "first_name",
        "last_name",
        "telephone",
        "nif_or_cin",
        "identity_photo",
        "id_document_photo",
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
    pockets = Pocket.objects.select_related("agent", "admin_user")
    return render(request, "admins/list_pocket.html", {"pockets": pockets})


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

    payroll_rows = list(payroll_report[:250])
    for payroll in payroll_rows:
        source_meta = payroll.source_meta or {}
        payroll.payroll_plan_id = source_meta.get("payroll_plan_id")
        payroll.custom_label = source_meta.get("custom_label", "")
        payroll.employee_poste_label = payroll.agent.profile.get_employee_status_display() if getattr(payroll.agent, "profile", None) else ""

    report_total_amount = round(sum(float(payroll.amount or 0) for payroll in payroll_rows), 2)
    report_paid_amount = round(sum(float(payroll.amount or 0) for payroll in payroll_rows if payroll.status == PayrollStatus.PAID), 2)
    report_generated_count = len(payroll_rows)
    report_paid_count = sum(1 for payroll in payroll_rows if payroll.status == PayrollStatus.PAID)

    pending_total = round(sum(float(employee.payroll_available_amount or 0) for employee in filtered_employees), 2)

    return render(
        request,
        "admins/payroll_center.html",
        {
            "employees": filtered_employees,
            "employee_status_choices": EmployeeStatus.choices,
            "payroll_rows": payroll_rows,
            "report_total_amount": report_total_amount,
            "report_paid_amount": report_paid_amount,
            "report_generated_count": report_generated_count,
            "report_paid_count": report_paid_count,
            "pending_total": pending_total,
        },
    )


@admin_panel_required
def user_list(request):
    users = User.objects.select_related("profile").all().order_by("first_name", "last_name", "email")
    return render(
        request,
        "admins/list_user.html",
        {
            "users": users,
            "list_title": "Utilisateurs",
            "list_subtitle": "Tous les comptes: clients, employes, admins et superadmins.",
            "count_label": "comptes",
            "empty_label": "Aucun utilisateur trouve.",
        },
    )


@admin_panel_required
def client_list(request):
    clients = User.objects.select_related("profile").filter(
        profile__type=ProfileType.USER,
    ).order_by("first_name", "last_name", "email")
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
        },
    )


@admin_panel_required
def client_create(request):
    plan_configurations = PlanConfiguration.objects.filter(is_active=True).order_by("plan_type")
    form_data = {}
    if request.method == "POST":
        form_data = request.POST
        plan_configuration_id = request.POST.get("plan_configuration")

        try:
            with db_transaction.atomic():
                client = _create_client_account(request.POST, files=request.FILES)
                if plan_configuration_id:
                    plan_configuration = PlanConfiguration.objects.filter(pk=plan_configuration_id, is_active=True).first()
                    if plan_configuration is not None:
                        _create_plan_for_client(client, plan_configuration)
            messages.success(request, f"Client cree: {client.email}.")
            return redirect("admin_user_detail", user_id=client.pk)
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

    if request.method == "POST" and request.POST.get("action") == "delete_user_account":
        if selected_user.pk == request.user.pk:
            messages.error(request, "Vous ne pouvez pas supprimer votre propre compte.")
            return redirect("admin_user_detail", user_id=selected_user.pk)
        selected_user.delete()
        messages.success(request, "Compte utilisateur supprime.")
        return redirect("user_list")

    if request.method == "POST" and request.POST.get("action") == "client_account_transaction":
        try:
            account = _admin_apply_client_account_transaction(request, selected_user)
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
            plan, account, amount, days_count = _admin_apply_client_plan_transaction(request, selected_user)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            messages.success(
                request,
                f"Transaction carnet appliquee: {days_count} jour(s), {amount:.2f} HTG, carnet #{plan.pk}. Nouveau solde portefeuille: {account.amount:.2f} HTG.",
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

    stats = {
        "plans_count": len(plans),
        "active_plans_count": len([plan for plan in plans if plan.is_active]),
        "completed_plans_count": len([plan for plan in plans if plan.is_end]),
        "savings_balance": sum(float(plan.balance or 0) for plan in plans),
        "account_balance": getattr(getattr(selected_user, "account", None), "amount", 0) or 0,
        "total_deposit_amount": round(sum(_get_effective_deposit_amount(item) for item in deposits), 2),
        "total_withdrawal_amount": round(sum(_extract_transaction_amount(item) for item in withdrawals), 2),
        "total_transfer_amount": round(sum(_extract_transaction_amount(item) for item in transfers), 2),
        "transaction_count": related_transactions.count(),
    }

    return render(
        request,
        "admins/user_detail.html",
        {
            "selected_user": selected_user,
            "plans": plans,
            "recent_transactions": related_transactions[:12],
            "stats": stats,
            "agent_pocket": Pocket.objects.filter(agent=selected_user).first(),
            "admin_pocket": PocketAdmin.objects.filter(user=selected_user).first(),
            "plan_configurations": PlanConfiguration.objects.filter(is_active=True).order_by("plan_type"),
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
    user_id = request.GET.get("user_id")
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

    if user_id:
        transactions = transactions.filter(user_id=user_id)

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
            | Q(sender__first_name__icontains=search)
            | Q(sender__last_name__icontains=search)
            | Q(sender__email__icontains=search)
            | Q(recipient__first_name__icontains=search)
            | Q(recipient__last_name__icontains=search)
            | Q(recipient__email__icontains=search)
        )

    context = {
        "transactions": transactions,
        "transaction_types": TansactionType.choices,
        "statuses": Status.choices,
        "profile_types": ProfileType.choices,
        "users": User.objects.select_related("profile").all().order_by("first_name", "last_name", "email"),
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
        "deposit_volume": round(sum(_extract_transaction_amount(item) for item in deposit_transactions), 2),
        "withdrawal_volume": round(sum(_extract_transaction_amount(item) for item in withdrawal_transactions), 2),
        "transfer_volume": round(sum(_extract_transaction_amount(item) for item in transfer_transactions), 2),
        "payroll_generated": round(sum(_extract_transaction_amount(item) for item in payroll_transactions), 2),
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
    clients = User.objects.select_related("profile").filter(
        profile__type=ProfileType.USER
    ).order_by("first_name", "last_name", "email")
    recent_transactions = Transaction.objects.filter(
        type__in=[TansactionType.DEPOSIT, TansactionType.WITHDRAWAL],
    ).filter(
        Q(meta_data__deposit_dict__admin_direct=True)
        | Q(meta_data__withdrawal_dict__admin_direct=True)
    ).select_related("user", "sender", "recipient").order_by("-created_at", "-pk")[:12]

    if request.method == "POST":
        client_id = request.POST.get("client_id")
        try:
            selected_user = User.objects.select_related("profile").get(
                pk=client_id,
                profile__type=ProfileType.USER,
            )
            account = _admin_apply_client_account_transaction(request, selected_user)
            operation_label = "Depo" if request.POST.get("operation") == "credit" else "Retrait"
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
            "recent_transactions": recent_transactions,
        },
    )

@admin_panel_required
def notifications_view(request):
    agent_requests = Transaction.objects.filter(
        status=Status.PENDING, type=TansactionType.AGENT_REQUEST
    )
    if request.method == 'POST':
        if request.user.profile.type == "SUPERADMIN":
            try:
                transaction = Transaction.objects.get(pk=request.POST.get('transaction_id'))
                user = User.objects.get(pk=transaction.meta_data['agent_info_dict']['user'])
                user.profile.type =ProfileType.AGENT
                user.agent_info.status = AgentStatus.COMPLETE
                user.agent_info.save()
                user.profile.save()
                transaction.recipient = request.user
                transaction.save(update_fields=["recipient", "updated_at"])
                transaction.append_history(
                    "Demande employe approuvee",
                    actor=request.user,
                    details=f"Le compte de {user.get_full_name() or user.email} a ete active comme employe.",
                    status=Status.COMPLETE,
                )
            except (Transaction.DoesNotExist, User.DoesNotExist, KeyError, AttributeError):
                messages.error(request, "Impossible d'approuver cette demande employe.")
    return render(request,'admins/notifications.html',{'agent_requests':agent_requests})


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
        plan_id = request.POST.get("plan_id")
        instance = None
        if plan_id:
            try:
                instance = PlanConfiguration.objects.get(pk=plan_id)
            except PlanConfiguration.DoesNotExist:
                instance = None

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

    plans = PlanConfiguration.objects.all().order_by("plan_type")
    return render(request, "admins/manage_plans.html", {
        "form": form,
        "plans": plans,
        "plan_to_edit": plan_to_edit,
    })


@admin_panel_required
def manage_home_banners(request):
    edit_id = request.GET.get("edit")
    banner_to_edit = None
    if edit_id:
        banner_to_edit = get_object_or_404(HomeBanner, pk=edit_id)

    if request.method == "POST":
        banner_id = request.POST.get("banner_id")
        instance = HomeBanner.objects.filter(pk=banner_id).first() if banner_id else None
        form = HomeBannerForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            form.save()
            return redirect("manage_home_banners")
    else:
        form = HomeBannerForm(instance=banner_to_edit)

    banners = HomeBanner.objects.all().order_by("order", "-created_at")
    return render(request, "admins/manage_home_banners.html", {
        "form": form,
        "banners": banners,
        "banner_to_edit": banner_to_edit,
    })


@admin_panel_required
def delete_home_banner(request, pk):
    banner = get_object_or_404(HomeBanner, pk=pk)
    if request.method == "POST":
        banner.delete()
    return redirect("manage_home_banners")


@admin_panel_required
def site_settings_view(request):
    """Permet a l'administration de piloter apparence, documents et droits."""
    settings_obj = SiteSettings.get_solo()
    can_manage_roles = getattr(request.user.profile, "type", None) == ProfileType.SUPERADMIN
    can_manage_access = getattr(request.user.profile, "type", None) in {ProfileType.ADMIN, ProfileType.SUPERADMIN}

    site_form = SiteSettingsForm(instance=settings_obj)
    role_form = RoleAssignmentForm()
    access_form = AccessControlForm()

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "site_settings":
            site_form = SiteSettingsForm(request.POST, request.FILES, instance=settings_obj)
            if site_form.is_valid():
                site_form.save()
                messages.success(request, "Les parametres du site ont ete enregistres.")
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

    users = User.objects.select_related("profile").order_by("first_name", "last_name", "email")
    for current_user in users:
        current_user.profile, _ = Profile.objects.get_or_create(
            user=current_user,
            defaults={"type": ProfileType.USER},
        )

    return render(
        request,
        "admins/site_settings.html",
        {
            "site_form": site_form,
            "role_form": role_form,
            "access_form": access_form,
            "users": users,
            "can_manage_roles": can_manage_roles,
            "can_manage_access": can_manage_access,
        },
    )
