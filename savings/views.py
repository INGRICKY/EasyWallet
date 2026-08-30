from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from django.contrib.auth import get_user_model
from django.contrib import messages
from django.http import JsonResponse
from django.core.exceptions import ValidationError
from django.utils import timezone
import json
User = get_user_model()
from django.db import transaction
from django.db.models import Q
from datetime import datetime, timedelta
from .models import (
    PocketAdmin, Pocket, SavingPlans, Deposit,
    Withdrawal, Transfer, Transaction, TansactionType, Status, SavingAccount, UserFee,
    PlanConfiguration, PayrollEntry, PayrollEventType, PayrollRole, credit_admin_pocket,
    get_or_create_system_admin_pocket, PassbookPrintedEntry, PassbookPrinterSettings
)
from .forms import (
    PocketAdminForm, PocketForm, SavingPlansForm,
    DepositForm, WithdrawalForm, TransferForm
)
from accounts.models import ProfileType
from accounts.models import ChatMessage
from agent.models import AgentInfo

WITHDRAWAL_MODE_DUE = "due"
WITHDRAWAL_MODE_DIRECT = "direct"
WITHDRAWAL_MODE_CHOICES = {WITHDRAWAL_MODE_DUE, WITHDRAWAL_MODE_DIRECT}
WITHDRAWAL_MODE_LABELS = {
    WITHDRAWAL_MODE_DUE: "Pret / jour du",
    WITHDRAWAL_MODE_DIRECT: "Retrait direct",
}


def normalize_withdrawal_mode(value):
    return value if value in WITHDRAWAL_MODE_CHOICES else WITHDRAWAL_MODE_DIRECT


def _profile_type_for(user):
    return getattr(getattr(user, "profile", None), "type", None)


def _is_admin_like(user):
    return _profile_type_for(user) in {ProfileType.ADMIN, ProfileType.SUPERADMIN}


def _is_agent_like(user):
    return _profile_type_for(user) in {ProfileType.AGENT, ProfileType.SUPERADMIN}


def _user_plan_queryset(user):
    return SavingPlans.objects.filter(user=user)


def _can_access_plan(user, plan):
    return plan.user_id == user.id or _is_agent_like(user) or _is_admin_like(user)


def _system_message_sender(fallback_user=None):
    admin_pocket = get_or_create_system_admin_pocket()
    if admin_pocket is not None and admin_pocket.user_id:
        return admin_pocket.user

    sender = User.objects.filter(
        Q(profile__type=ProfileType.SUPERADMIN)
        | Q(profile__type=ProfileType.ADMIN)
        | Q(is_superuser=True)
        | Q(is_staff=True)
    ).distinct().order_by("id").first()
    return sender or fallback_user


def _resolve_transaction_plan(transaction_obj, explicit_plan=None):
    if explicit_plan is not None:
        return explicit_plan

    meta_data = transaction_obj.meta_data or {}
    for payload_key in ("deposit_dict", "withdrawal_dict", "transfer_dict", "payroll_dict"):
        payload = meta_data.get(payload_key, {}) or {}
        plan_id = payload.get("plan")
        if not plan_id:
            continue
        try:
            return SavingPlans.objects.filter(pk=int(plan_id)).first()
        except (TypeError, ValueError):
            continue
    return None


def _resolve_transaction_agent(transaction_obj, explicit_agent=None):
    if explicit_agent is not None:
        return explicit_agent

    meta_data = transaction_obj.meta_data or {}
    for payload_key in ("deposit_dict", "withdrawal_dict", "transfer_dict", "payroll_dict"):
        payload = meta_data.get(payload_key, {}) or {}
        agent_id = payload.get("agent")
        if agent_id:
            try:
                agent_user = User.objects.filter(pk=int(agent_id)).first()
                if agent_user is not None:
                    return agent_user
            except (TypeError, ValueError):
                pass

    for candidate in (transaction_obj.sender, transaction_obj.recipient, transaction_obj.user):
        if candidate is None:
            continue
        if getattr(getattr(candidate, "profile", None), "type", None) == ProfileType.AGENT:
            return candidate
    return None


def _transaction_deduction_total(transaction_obj, plan=None):
    meta_data = transaction_obj.meta_data or {}
    payload_map = {
        TansactionType.DEPOSIT: "deposit_dict",
        TansactionType.WITHDRAWAL: "withdrawal_dict",
        TansactionType.TRANSFER: "transfer_dict",
        TansactionType.PAYROLL: "payroll_dict",
    }
    payload = meta_data.get(payload_map.get(transaction_obj.type, ""), {}) or {}
    deductions = payload.get("deductions") or {}
    try:
        total_amount = float(deductions.get("total_amount") or 0)
        if total_amount:
            return total_amount
    except (TypeError, ValueError):
        pass

    if plan is None:
        return 0.0

    event_type_map = {
        TansactionType.DEPOSIT: PayrollEventType.DEPOSIT,
        TansactionType.WITHDRAWAL: PayrollEventType.WITHDRAWAL,
        TansactionType.TRANSFER: PayrollEventType.TRANSFER,
    }
    event_type = event_type_map.get(transaction_obj.type)
    if event_type is None:
        return 0.0
    return float(get_plan_event_deductions(plan, event_type, transaction_obj.amount_value).get("total_amount") or 0)


def send_transaction_chat_notifications(transaction_obj, plan=None, agent_user=None, actor_user=None):
    plan = _resolve_transaction_plan(transaction_obj, explicit_plan=plan)
    if plan is not None:
        sync_plan_balance(plan)
        sync_plan_activation(plan)

    agent_user = _resolve_transaction_agent(transaction_obj, explicit_agent=agent_user)
    system_sender = _system_message_sender(fallback_user=actor_user or transaction_obj.sender or transaction_obj.user)
    if system_sender is None:
        return []

    recipients = []
    for candidate in (transaction_obj.user, transaction_obj.recipient, agent_user):
        if candidate is None or candidate.id == system_sender.id:
            continue
        if all(existing.id != candidate.id for existing in recipients):
            recipients.append(candidate)

    if not recipients:
        return []

    interest_amount = _transaction_deduction_total(transaction_obj, plan=plan)
    amount_value = float(transaction_obj.amount_value or 0)
    net_amount = max(amount_value - interest_amount, 0.0)
    agent_label = agent_user.get_full_name() or agent_user.email if agent_user is not None else "Aucun agent"
    transaction_date = timezone.localtime(transaction_obj.updated_at or transaction_obj.created_at).strftime('%Y-%m-%d %H:%M')
    transaction_code = transaction_obj.transaction_code or str(transaction_obj.order_id)
    transaction_label = transaction_obj.get_type_display() or transaction_obj.type
    status_label = transaction_obj.get_status_display()

    created_messages = []
    for recipient in recipients:
        role_label = "Utilisateur" if recipient.id == getattr(transaction_obj.user, "id", None) else "Agent"
        message = (
            f"Notification de transaction\n"
            f"{role_label} : {recipient.get_full_name() or recipient.email}\n"
            f"Type : {transaction_label}\n"
            f"Montant : {amount_value:.2f} HTG\n"
            f"Interet/commission : {interest_amount:.2f} HTG\n"
            f"Reste a recevoir : {net_amount:.2f} HTG\n"
            f"Code transaction : {transaction_code}\n"
            f"Date : {transaction_date}\n"
            f"Agent concerne : {agent_label}\n"
            f"Statut : {status_label}"
        )
        created_messages.append(
            ChatMessage.objects.create(
                sender=system_sender,
                recipient=recipient,
                message=message,
            )
        )

    return created_messages


def calculate_irregular_day_amount(base_amount, day_number):
    return base_amount * day_number


def calculate_irregular_total(base_amount, start_day, number_of_days):
    end_day = start_day + number_of_days - 1
    return sum(calculate_irregular_day_amount(base_amount, day_number) for day_number in range(start_day, end_day + 1))


def _coerce_days_list(values):
    normalized_days = []
    for value in values or []:
        try:
            day_number = int(value)
        except (TypeError, ValueError):
            continue
        if day_number > 0:
            normalized_days.append(day_number)
    return normalized_days


def _deposit_target_days_from_payload(plan, deposit_dict, fallback_start_day):
    target_days = _coerce_days_list((deposit_dict or {}).get('target_days'))
    if target_days:
        return target_days

    payment_times = int((deposit_dict or {}).get('payment_times') or 1)
    if payment_times <= 0:
        payment_times = 1

    start_day = (deposit_dict or {}).get('start_day')
    end_day = (deposit_dict or {}).get('end_day')
    try:
        start_day = int(start_day)
        end_day = int(end_day)
        if start_day > 0 and end_day >= start_day:
            return list(range(start_day, end_day + 1))
    except (TypeError, ValueError):
        pass

    return list(range(fallback_start_day, fallback_start_day + payment_times))


def get_deposit_paid_days(plan):
    paid_days = []
    next_fallback_day = 1
    completed_deposits = Transaction.objects.filter(
        type=TansactionType.DEPOSIT,
        status=Status.COMPLETE,
    ).order_by('created_at', 'pk')

    for transaction_obj in completed_deposits:
        deposit_dict = (transaction_obj.meta_data or {}).get('deposit_dict', {}) or {}
        if str(deposit_dict.get('plan')) != str(plan.pk):
            continue

        target_days = _deposit_target_days_from_payload(plan, deposit_dict, next_fallback_day)
        if not target_days:
            continue

        for day_number in target_days:
            if day_number < 1 or day_number > plan.period:
                continue
            amount = calculate_irregular_day_amount(plan.amount, day_number) if plan.savings_type == 'irregular' else plan.amount
            paid_days.append({
                'day': day_number,
                'amount': amount,
            })

        next_fallback_day = max(next_fallback_day, max(target_days) + 1)

    return paid_days


def get_withdrawn_days(plan):
    completed_withdrawals = Transaction.objects.filter(
        type=TansactionType.WITHDRAWAL,
        status=Status.COMPLETE,
    ).order_by('created_at', 'pk')

    withdrawn_days = set()
    for transaction_obj in completed_withdrawals:
        withdrawal_dict = transaction_obj.meta_data.get('withdrawal_dict', {})
        if str(withdrawal_dict.get('user')) != str(plan.user_id):
            continue
        if str(withdrawal_dict.get('plan')) != str(plan.pk):
            continue
        for day in withdrawal_dict.get('selected_days', []):
            try:
                withdrawn_days.add(int(day))
            except (TypeError, ValueError):
                continue
    return withdrawn_days


def get_plan_day_statuses(plan):
    plan_start = timezone.localtime(plan.start_at or plan.created_at).date()
    plan_end = timezone.localtime(plan.end_at).date() if plan.end_at else plan_start + timedelta(days=max((plan.period or 1) - 1, 0))

    day_statuses = {
        day: {
            'day': day,
            'label': f'Jour {day}',
            'date': plan_end if day == plan.period else plan_start + timedelta(days=day - 1),
            'amount': calculate_irregular_day_amount(plan.amount, day) if plan.savings_type == 'irregular' else plan.amount,
            'expected_amount': calculate_irregular_day_amount(plan.amount, day) if plan.savings_type == 'irregular' else plan.amount,
            'is_paid': False,
            'is_due': False,
            'is_pending': True,
            'is_withdrawn': False,
        }
        for day in range(1, plan.period + 1)
    }

    completed_transactions = Transaction.objects.filter(
        status=Status.COMPLETE,
        type__in=[TansactionType.DEPOSIT, TansactionType.WITHDRAWAL],
    ).order_by('created_at', 'pk')

    fallback_next_day = 1
    for transaction_obj in completed_transactions:
        meta_data = transaction_obj.meta_data or {}

        if transaction_obj.type == TansactionType.DEPOSIT:
            deposit_dict = meta_data.get('deposit_dict', {}) or {}
            if str(deposit_dict.get('plan')) != str(plan.pk):
                continue

            target_days = _deposit_target_days_from_payload(plan, deposit_dict, fallback_next_day)
            if not target_days:
                continue

            for day_number in target_days:
                day_state = day_statuses.get(day_number)
                if not day_state:
                    continue
                day_state['is_paid'] = True
                day_state['is_due'] = False
                day_state['is_pending'] = False
                day_state['is_withdrawn'] = False

            fallback_next_day = max(fallback_next_day, max(target_days) + 1)
            continue

        withdrawal_dict = meta_data.get('withdrawal_dict', {}) or {}
        if str(withdrawal_dict.get('user')) != str(plan.user_id):
            continue
        if str(withdrawal_dict.get('plan')) != str(plan.pk):
            continue

        for day_number in _coerce_days_list(withdrawal_dict.get('selected_days')):
            day_state = day_statuses.get(day_number)
            if not day_state:
                continue
            withdrawal_mode = normalize_withdrawal_mode(withdrawal_dict.get("withdrawal_mode"))
            day_state['is_paid'] = False
            day_state['is_due'] = withdrawal_mode == WITHDRAWAL_MODE_DUE
            day_state['is_pending'] = False
            day_state['is_withdrawn'] = True

    return list(day_statuses.values())


def get_completed_days(plan):
    return len([item for item in get_plan_day_statuses(plan) if item['is_paid']])


def get_due_days(plan):
    return [item for item in get_plan_day_statuses(plan) if item['is_due']]


def get_pending_days(plan):
    return [item for item in get_plan_day_statuses(plan) if item['is_pending']]


def get_next_payable_days(plan):
    return get_due_days(plan) + get_pending_days(plan)


def get_withdrawable_paid_days(plan):
    return [item for item in get_plan_day_statuses(plan) if item['is_paid']]


def get_current_plan_balance(plan):
    if plan.savings_type == 'irregular':
        balance = 0.0
        transactions = Transaction.objects.filter(
            status=Status.COMPLETE,
            type__in=[TansactionType.DEPOSIT, TansactionType.WITHDRAWAL, TansactionType.TRANSFER],
        ).order_by('created_at', 'pk')
        for transaction_obj in transactions:
            meta_data = transaction_obj.meta_data or {}
            if transaction_obj.type == TansactionType.DEPOSIT:
                payload = meta_data.get('deposit_dict', {}) or {}
                if _payload_plan_matches(payload, plan):
                    balance += _payload_amount(payload)
                continue
            if transaction_obj.type == TansactionType.WITHDRAWAL:
                payload = meta_data.get('withdrawal_dict', {}) or {}
                if _payload_plan_matches(payload, plan):
                    balance -= _payload_amount(payload)
                continue
            payload = meta_data.get('transfer_dict', {}) or {}
            if _payload_plan_matches(payload, plan):
                balance -= _payload_amount(payload)
        return round(balance, 2)
    balance = sum(item['expected_amount'] for item in get_plan_day_statuses(plan) if item['is_paid'])
    completed_withdrawals = Transaction.objects.filter(
        type=TansactionType.WITHDRAWAL,
        status=Status.COMPLETE,
    ).order_by('created_at', 'pk')
    for transaction_obj in completed_withdrawals:
        payload = (transaction_obj.meta_data or {}).get('withdrawal_dict', {}) or {}
        if not payload.get('free_amount'):
            continue
        if _payload_plan_matches(payload, plan):
            balance -= _payload_amount(payload)
    return round(balance, 2)


def get_plan_payroll_percentages(plan, event_type):
    event_field_map = {
        PayrollEventType.BOOK_ACTIVATION: ('agent_activation_payroll_percentage', 'admin_activation_payroll_percentage'),
        PayrollEventType.DEPOSIT: ('agent_deposit_payroll_percentage', 'admin_deposit_payroll_percentage'),
        PayrollEventType.WITHDRAWAL: ('agent_withdrawal_payroll_percentage', 'admin_withdrawal_payroll_percentage'),
        PayrollEventType.TRANSFER: ('agent_transfer_payroll_percentage', 'admin_transfer_payroll_percentage'),
    }
    agent_field, admin_field = event_field_map[event_type]
    agent_percentage = float(getattr(plan, agent_field, 0) or 0)
    admin_percentage = float(getattr(plan, admin_field, 0) or 0)

    # Backward compatibility: old generic gain percentages continue to feed deposit payroll.
    if event_type == PayrollEventType.DEPOSIT:
        if not agent_percentage:
            agent_percentage = float(getattr(plan, 'agent_gain_percentage', 0) or 0)
        if not admin_percentage:
            admin_percentage = float(getattr(plan, 'admin_gain_percentage', 0) or 0)

    return agent_percentage, admin_percentage


def create_payroll_entries_for_event(plan, event_type, base_amount, transaction_obj=None, agent_user=None, source_user=None):
    if not plan or not base_amount:
        return []

    base_amount = float(base_amount)
    if base_amount <= 0:
        return []

    created_entries = []
    agent_percentage, admin_percentage = get_plan_payroll_percentages(plan, event_type)

    if agent_user is not None and agent_percentage > 0:
        created_entries.append(
            PayrollEntry.objects.create(
                user=agent_user,
                role=PayrollRole.AGENT,
                event_type=event_type,
                plan=plan,
                transaction=transaction_obj,
                source_user=source_user or agent_user,
                base_amount=base_amount,
                payroll_percentage=agent_percentage,
                payroll_amount=round((base_amount * agent_percentage) / 100, 2),
            )
        )

    admin_pocket = get_or_create_system_admin_pocket()
    admin_user = admin_pocket.user if admin_pocket is not None else None
    if admin_user is not None and admin_percentage > 0:
        admin_amount = round((base_amount * admin_percentage) / 100, 2)
        created_entries.append(
            PayrollEntry.objects.create(
                user=admin_user,
                role=PayrollRole.ADMIN,
                event_type=event_type,
                plan=plan,
                transaction=transaction_obj,
                source_user=source_user or agent_user,
                base_amount=base_amount,
                payroll_percentage=admin_percentage,
                payroll_amount=admin_amount,
            )
        )
        credit_admin_pocket(admin_amount, admin_user=admin_user)

    return created_entries


def get_plan_event_deductions(plan, event_type, base_amount):
    base_amount = float(base_amount or 0)
    if base_amount <= 0:
        return {
            'base_amount': 0.0,
            'agent_percentage': 0.0,
            'admin_percentage': 0.0,
            'agent_amount': 0.0,
            'admin_amount': 0.0,
            'total_amount': 0.0,
        }

    agent_percentage, admin_percentage = get_plan_payroll_percentages(plan, event_type)
    agent_amount = round((base_amount * agent_percentage) / 100, 2)
    admin_amount = round((base_amount * admin_percentage) / 100, 2)
    return {
        'base_amount': round(base_amount, 2),
        'agent_percentage': round(agent_percentage, 2),
        'admin_percentage': round(admin_percentage, 2),
        'agent_amount': agent_amount,
        'admin_amount': admin_amount,
        'total_amount': round(agent_amount + admin_amount, 2),
    }


def apply_deposit_financial_effects(plan, pocket, amount):
    amount = float(amount or 0)
    if amount <= 0:
        raise ValidationError("Le montant du depot doit etre superieur a zero.")

    if pocket.amount < amount:
        raise ValidationError("Credit agent insuffisant pour effectuer ce depot.")

    account, _ = SavingAccount.objects.get_or_create(user=plan.user)
    pocket.amount -= amount
    pocket.save(update_fields=['amount'])
    account.amount += amount
    account.save(update_fields=['amount'])

    if not plan.start_at:
        plan.start_at = timezone.now()
    if not plan.end_at:
        plan.end_at = timezone.now() + timedelta(days=plan.period)
    if not plan.is_active:
        plan.is_active = True
    plan.save(update_fields=['start_at', 'end_at', 'is_active'])
    sync_plan_balance(plan)


def apply_withdrawal_financial_effects(plan, pocket, user, amount):
    amount = float(amount or 0)
    if amount <= 0:
        raise ValidationError("Le montant du retrait doit etre superieur a zero.")

    account, _ = SavingAccount.objects.get_or_create(user=user)
    if account.amount < amount:
        raise ValidationError("Le compte utilisateur est insuffisant pour effectuer ce retrait.")

    account.amount -= amount
    account.save(update_fields=['amount'])
    pocket.amount += amount
    pocket.save(update_fields=['amount'])
    sync_plan_balance(plan)


def sync_plan_balance(plan):
    current_balance = get_current_plan_balance(plan)
    should_end = False if plan.savings_type == 'irregular' else get_completed_days(plan) >= plan.period
    fields_to_update = []

    if plan.balance != current_balance:
        plan.balance = current_balance
        fields_to_update.append('balance')
    if plan.is_end != should_end:
        plan.is_end = should_end
        fields_to_update.append('is_end')

    if fields_to_update:
        plan.save(update_fields=fields_to_update)
    return plan.balance


def parse_selected_days_from_request(request):
    selected_days = []
    raw_selected_days = request.POST.getlist('selected_days[]') or request.POST.getlist('selected_days')
    if raw_selected_days:
        normalized_days = []
        for day in raw_selected_days:
            if isinstance(day, str) and ',' in day:
                normalized_days.extend([chunk.strip() for chunk in day.split(',') if chunk.strip()])
            elif str(day).strip():
                normalized_days.append(str(day).strip())
        return [int(day) for day in normalized_days]

    selected_days_payload = request.POST.get('selected_days_payload', '').strip()
    if selected_days_payload:
        if selected_days_payload.startswith('['):
            parsed_days = json.loads(selected_days_payload)
        else:
            parsed_days = [chunk.strip() for chunk in selected_days_payload.split(',') if chunk.strip()]
        return [int(day) for day in parsed_days]

    return selected_days


@login_required
def api_agent_lookup(request):
    agent_code = str(request.GET.get('agent_code', '')).strip().upper()
    if not agent_code:
        return JsonResponse({'error': 'Agent code is required'}, status=400)

    try:
        agent_info = AgentInfo.objects.select_related('user').get(
            agent_code=agent_code,
            status='COMPLETE',
            user__profile__type=ProfileType.AGENT,
            user__user_pocket__isnull=False,
        )
    except AgentInfo.DoesNotExist:
        return JsonResponse({'error': 'Agent not found'}, status=404)

    return JsonResponse({
        'agent_code': agent_info.agent_code,
        'agent_id': agent_info.user_id,
        'full_name': agent_info.user.get_full_name() or agent_info.user.email,
        'email': agent_info.user.email,
        'telephone': agent_info.user.telephone,
    })


def get_plan_total_amount(plan):
    if plan.savings_type == 'irregular':
        return calculate_irregular_total(plan.amount, 1, plan.period)
    return plan.amount * plan.period


def sync_plan_activation(plan, book_fee_paid=None):
    if book_fee_paid is None:
        book_fee_paid = UserFee.objects.filter(plan=plan).exists()

    if book_fee_paid and not plan.is_active:
        plan.is_active = True
        plan.save(update_fields=['is_active'])

    return book_fee_paid


def get_paid_days_for_plan(plan):
    return get_withdrawable_paid_days(plan)
# PocketAdmin Views
@login_required
def pocket_admin_list(request):
    pockets = PocketAdmin.objects.all()
    return render(request, 'pocket_admin/list.html', {'pockets': pockets})

@login_required
def pocket_admin_create(request):
    if request.method == 'POST':
        form = PocketAdminForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('pocket_admin_list')
    else:
        form = PocketAdminForm()
    return render(request, 'pocket_admin/form.html', {'form': form})

@login_required
def pocket_admin_update(request, pk):
    pocket = get_object_or_404(PocketAdmin, pk=pk)
    if request.method == 'POST':
        form = PocketAdminForm(request.POST, instance=pocket)
        if form.is_valid():
            form.save()
            return redirect('pocket_admin_list')
    else:
        form = PocketAdminForm(instance=pocket)
    return render(request, 'pocket_admin/form.html', {'form': form})

@login_required
def pocket_admin_delete(request, pk):
    pocket = get_object_or_404(PocketAdmin, pk=pk)
    if request.method == 'POST':
        pocket.delete()
        return redirect('pocket_admin_list')
    return render(request, 'pocket_admin/confirm_delete.html', {'object': pocket})



# @login_required
# def create_pocket(request):
#     if request.method == 'POST':
#         form = PocketForm(request.POST)
#         if form.is_valid():
#             form.save()
#             return redirect('pocket_create')
#     else:
#         form = PocketForm()
#     return render(request, 'pocket/form.html', {'form': form})

@login_required
def pocket_create(request):
    if request.method == 'POST':
        form = PocketForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('pocket_list')
    else:
        form = PocketForm()
    return render(request, 'pocket/form.html', {'form': form})

@login_required
def pocket_update(request, pk):
    pocket = get_object_or_404(Pocket, pk=pk)
    if request.method == 'POST':
        form = PocketForm(request.POST, instance=pocket)
        if form.is_valid():
            form.save()
            return redirect('pocket_list')
    else:
        form = PocketForm(instance=pocket)
    return render(request, 'pocket/form.html', {'form': form})

@login_required
def pocket_delete(request, pk):
    pocket = get_object_or_404(Pocket, pk=pk)
    if request.method == 'POST':
        pocket.delete()
        return redirect('pocket_list')
    return render(request, 'pocket/confirm_delete.html', {'object': pocket})

# SavingPlans Views
@login_required
def saving_plans_list(request):
    plans = SavingPlans.objects.filter(user=request.user).order_by('-created_at')
    return render(request, 'saving_plans/list.html', {'plans': plans})


def _payload_plan_matches(payload, plan):
    return str((payload or {}).get("plan")) == str(plan.pk)


def _payload_amount(payload):
    payload = payload or {}
    amount = payload.get("batch_total_amount", payload.get("amount", 0))
    try:
        return float(amount or 0)
    except (TypeError, ValueError):
        return 0.0


def _build_passbook_entries(plan):
    """Construit les lignes du livret comme un carnet bancaire.

    Une transaction qui couvre plusieurs jours produit une ligne par jour, dans
    l'ordre chronologique. La date de transaction reste la date reelle de
    paiement; la date fixee correspond a l'echeance contractuelle du jour.
    """
    transactions = Transaction.objects.filter(
        status=Status.COMPLETE,
        type__in=[TansactionType.DEPOSIT, TansactionType.WITHDRAWAL, TansactionType.TRANSFER],
    ).order_by("created_at", "pk")

    entries = []
    running_balance = 0.0
    plan_start = timezone.localtime(plan.start_at or plan.created_at)

    for transaction_obj in transactions:
        meta_data = transaction_obj.meta_data or {}
        tx_date = timezone.localtime(transaction_obj.created_at)
        code = transaction_obj.transaction_code or transaction_obj.order_id

        if transaction_obj.type == TansactionType.DEPOSIT:
            payload = meta_data.get("deposit_dict", {}) or {}
            if not _payload_plan_matches(payload, plan):
                continue
            if plan.savings_type == 'irregular' and payload.get("free_amount"):
                total = _payload_amount(payload)
                running_balance += total
                entries.append({
                    "date": tx_date, "code": code, "label": "Depot",
                    "fixed_date": None, "paid_day": "-", "amount": total, "balance": running_balance,
                })
                continue
            target_days = _deposit_target_days_from_payload(plan, payload, 1)
            if not target_days:
                continue
            total = _payload_amount(payload)
            amounts = []
            for day_number in target_days:
                amount = calculate_irregular_day_amount(plan.amount, day_number) if plan.savings_type == 'irregular' else float(plan.amount)
                amounts.append(float(amount))
            # Preserve exact transaction total if legacy metadata differs slightly.
            if amounts and total and abs(sum(amounts) - total) > 0.001:
                amounts[-1] += total - sum(amounts)
            for day_number, amount in zip(target_days, amounts):
                running_balance += amount
                entries.append({
                    "date": tx_date, "code": code, "label": "Depot",
                    "fixed_date": plan_start + timedelta(days=day_number - 1),
                    "paid_day": f"Jour {day_number}", "amount": amount, "balance": running_balance,
                })
            continue

        if transaction_obj.type == TansactionType.WITHDRAWAL:
            payload = meta_data.get("withdrawal_dict", {}) or {}
            if not _payload_plan_matches(payload, plan):
                continue
            if payload.get("free_amount"):
                total = _payload_amount(payload)
                running_balance -= total
                entries.append({
                    "date": tx_date, "code": code, "label": "Retrait",
                    "fixed_date": None, "paid_day": "-", "amount": -total, "balance": running_balance,
                })
                continue
            selected_days = _coerce_days_list(payload.get('selected_days'))
            total = _payload_amount(payload)
            if selected_days:
                per_day = total / len(selected_days) if selected_days else total
                for day_number in sorted(selected_days):
                    running_balance -= per_day
                    entries.append({
                        "date": tx_date, "code": code, "label": "Retrait",
                        "fixed_date": plan_start + timedelta(days=day_number - 1),
                        "paid_day": f"Jour {day_number}", "amount": -per_day, "balance": running_balance,
                    })
            else:
                running_balance -= total
                entries.append({"date": tx_date, "code": code, "label": "Retrait", "fixed_date": None, "paid_day": "-", "amount": -total, "balance": running_balance})
            continue

        payload = meta_data.get("transfer_dict", {}) or {}
        if not _payload_plan_matches(payload, plan):
            continue
        total = _payload_amount(payload)
        running_balance -= total
        entries.append({"date": tx_date, "code": code, "label": f"Virement vers {transaction_obj.recipient_display}", "fixed_date": None, "paid_day": "-", "amount": -total, "balance": running_balance})

    # Stable physical-line identity: transaction id + index inside that transaction.
    per_transaction_index = {}
    for entry in entries:
        tx_id = entry.pop("_transaction_id", None)
        if tx_id is None:
            # Resolve by transaction code for entries built above.
            tx = next((t for t in transactions if (t.transaction_code or t.order_id) == entry["code"]), None)
            tx_id = tx.pk if tx else None
        idx = per_transaction_index.get(tx_id, 0)
        entry["transaction_id"] = tx_id
        entry["entry_index"] = idx
        per_transaction_index[tx_id] = idx + 1
    return entries, running_balance


def _passbook_print_pages(pending_entries, printed_count, rows_per_page):
    """Split pending lines exactly as they must occupy the physical booklet pages."""
    rows_per_page = max(1, min(int(rows_per_page or 10), 40))
    occupied = printed_count % rows_per_page
    first_capacity = rows_per_page - occupied if occupied else rows_per_page
    pages, cursor = [], 0
    capacity = first_capacity
    page_number = (printed_count // rows_per_page) + 1
    while cursor < len(pending_entries):
        chunk = pending_entries[cursor:cursor + capacity]
        pages.append({
            "number": page_number,
            "start_line": (occupied + 1) if not pages else 1,
            "entries": chunk,
        })
        cursor += len(chunk)
        page_number += 1
        occupied = 0
        capacity = rows_per_page
    return pages


@login_required
@require_http_methods(["GET", "POST"])
def passbook_printer_calibration(request):
    settings_obj, _ = PassbookPrinterSettings.objects.get_or_create(user=request.user)
    if request.method == "POST":
        decimal_fields = ["page_width_mm", "page_height_mm", "top_offset_mm", "left_offset_mm", "right_margin_mm", "bottom_margin_mm", "row_height_mm", "font_size_pt"]
        try:
            from decimal import Decimal
            for field in decimal_fields:
                if field in request.POST:
                    value = Decimal(request.POST[field])
                    if value < 0:
                        raise ValueError
                    setattr(settings_obj, field, value)
            rows = int(request.POST.get("rows_per_page", settings_obj.rows_per_page))
            if rows < 1 or rows > 40:
                raise ValueError
            settings_obj.rows_per_page = rows
            settings_obj.show_print_header = request.POST.get("show_print_header") == "on"
            settings_obj.save()
            messages.success(request, "Calibration de l'imprimante livret enregistree.")
            return redirect("passbook_printer_calibration")
        except (ValueError, TypeError, ArithmeticError):
            messages.error(request, "Valeurs de calibration invalides.")
    page_width_mm = max(settings_obj.page_width_mm, settings_obj.page_height_mm)
    page_height_mm = min(settings_obj.page_width_mm, settings_obj.page_height_mm)
    return render(request, "saving_plans/passbook_calibration.html", {
        "printer": settings_obj,
        "page_width_mm": page_width_mm,
        "page_height_mm": page_height_mm,
    })


@login_required
def saving_plan_passbook(request, pk):
    plan = get_object_or_404(
        SavingPlans.objects.select_related("user", "plan_configuration"),
        pk=pk,
    )
    if not _can_access_plan(request.user, plan):
        messages.error(request, "Vous n'avez pas acces a ce livret.")
        return redirect("saving_plans_list")

    entries, computed_balance = _build_passbook_entries(plan)
    printed = set(PassbookPrintedEntry.objects.filter(plan=plan).values_list("transaction_id", "entry_index"))
    for entry in entries:
        entry["is_printed"] = (entry["transaction_id"], entry["entry_index"]) in printed
    pending_entries = [entry for entry in entries if not entry["is_printed"]]
    printer, _ = PassbookPrinterSettings.objects.get_or_create(user=request.user)
    page_width_mm = max(printer.page_width_mm, printer.page_height_mm)
    page_height_mm = min(printer.page_width_mm, printer.page_height_mm)
    printed_count = len(entries) - len(pending_entries)
    print_pages = _passbook_print_pages(pending_entries, printed_count, printer.rows_per_page)
    return render(request, "saving_plans/passbook.html", {
        "plan": plan,
        "entries": entries,
        "pending_entries": pending_entries,
        "pending_count": len(pending_entries),
        "computed_balance": computed_balance,
        "printer": printer,
        "page_width_mm": page_width_mm,
        "page_height_mm": page_height_mm,
        "print_pages": print_pages,
        "printed_count": printed_count,
    })


@login_required
@require_http_methods(["POST"])
def saving_plan_passbook_confirm_print(request, pk):
    plan = get_object_or_404(SavingPlans, pk=pk)
    if not _can_access_plan(request.user, plan):
        messages.error(request, "Vous n'avez pas acces a ce livret.")
        return redirect("saving_plans_list")

    entries, _ = _build_passbook_entries(plan)
    already = set(PassbookPrintedEntry.objects.filter(plan=plan).values_list("transaction_id", "entry_index"))
    created = 0
    with transaction.atomic():
        for entry in entries:
            key = (entry["transaction_id"], entry["entry_index"])
            if entry["transaction_id"] and key not in already:
                _, was_created = PassbookPrintedEntry.objects.get_or_create(
                    plan=plan, transaction_id=entry["transaction_id"], entry_index=entry["entry_index"],
                    defaults={"printed_by": request.user},
                )
                created += int(was_created)
    messages.success(request, f"{created} nouvelle(s) ligne(s) marquee(s) comme imprimee(s).")
    return redirect("saving_plan_passbook", pk=plan.pk)


def _parse_history_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


@login_required
def passbook_print_history(request):
    search = (request.GET.get("search") or "").strip()
    start_date = _parse_history_date(request.GET.get("start_date"))
    end_date = _parse_history_date(request.GET.get("end_date"))

    printed_entries = PassbookPrintedEntry.objects.select_related(
        "plan",
        "plan__user",
        "transaction",
        "printed_by",
    ).order_by("-printed_at", "-pk")

    if not _is_admin_like(request.user):
        printed_entries = printed_entries.filter(plan__user=request.user)

    if search:
        printed_entries = printed_entries.filter(
            Q(plan__user__first_name__icontains=search)
            | Q(plan__user__last_name__icontains=search)
            | Q(plan__user__email__icontains=search)
            | Q(plan__user__telephone__icontains=search)
            | Q(plan__user__nif_or_cin__icontains=search)
            | Q(plan__plan_type__icontains=search)
            | Q(transaction__code__icontains=search)
        )
    if start_date:
        printed_entries = printed_entries.filter(printed_at__date__gte=start_date)
    if end_date:
        printed_entries = printed_entries.filter(printed_at__date__lte=end_date)

    base_template = "admins/base.html" if _is_admin_like(request.user) else "base.html"
    return render(
        request,
        "saving_plans/print_history.html",
        {
            "base_template": base_template,
            "printed_entries": printed_entries[:300],
            "printed_lines_count": printed_entries.count(),
            "printed_plans_count": printed_entries.values("plan_id").distinct().count(),
            "printed_transactions_count": printed_entries.values("transaction_id").distinct().count(),
        },
    )

@login_required
@require_http_methods(["GET", "POST"])
def saving_plans_create(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            form = SavingPlansForm(data, user=request.user)

            if form.is_valid():
                plan_configuration = form.cleaned_data['plan_configuration']
                valid_form = SavingPlans(
                    user=request.user,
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
                valid_form.save()
                SavingAccount.objects.get_or_create(user=request.user)
                return JsonResponse({
                    'success': True,
                    'message': 'Saving plan created successfully'
                })
            else:
                return JsonResponse({
                    'success': False,
                    'errors': form.errors
                }, status=400)
                
        except json.JSONDecodeError:
            return JsonResponse({
                'success': False,
                'error': 'Invalid JSON data'
            }, status=400)
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)
    
    else:
        form = SavingPlansForm(user=request.user)
        plan_configurations = PlanConfiguration.objects.filter(is_active=True).order_by('plan_type')
        plan_configurations_data = [
            {
                'id': plan.id,
                'plan_type': plan.plan_type,
                'savings_type': plan.savings_type,
                'savings_type_display': plan.get_savings_type_display(),
                'amount': plan.amount,
                'book_price': plan.book_price,
                'duration_days': plan.duration_days,
                'agent_gain_percentage': float(plan.agent_gain_percentage),
                'admin_gain_percentage': float(plan.admin_gain_percentage),
                'agent_activation_payroll_percentage': float(plan.agent_activation_payroll_percentage),
                'agent_deposit_payroll_percentage': float(plan.agent_deposit_payroll_percentage),
                'agent_withdrawal_payroll_percentage': float(plan.agent_withdrawal_payroll_percentage),
                'agent_transfer_payroll_percentage': float(plan.agent_transfer_payroll_percentage),
                'admin_activation_payroll_percentage': float(plan.admin_activation_payroll_percentage),
                'admin_deposit_payroll_percentage': float(plan.admin_deposit_payroll_percentage),
                'admin_withdrawal_payroll_percentage': float(plan.admin_withdrawal_payroll_percentage),
                'admin_transfer_payroll_percentage': float(plan.admin_transfer_payroll_percentage),
                'easywallet_to_gourde_rate': plan.easywallet_to_gourde_rate,
            }
            for plan in plan_configurations
        ]
        return render(request, 'user-account/saving_plans.html', {
            'form': form,
            'plan_configurations': plan_configurations,
            'plan_configurations_data': plan_configurations_data,
        })

@login_required
def saving_plans_update(request, pk):
    plan = get_object_or_404(SavingPlans, pk=pk, user=request.user)
    if request.method == 'POST':
        form = SavingPlansForm(request.POST, instance=plan)
        if form.is_valid():
            form.save()
            return redirect('saving_plans_list')
    else:
        form = SavingPlansForm(instance=plan)
    return render(request, 'user-account/saving_plans.html', {'form': form})

@login_required
def saving_plans_delete(request, pk):
    plan = get_object_or_404(SavingPlans, pk=pk, user=request.user)
    if request.method == 'POST':
        plan.delete()
        return redirect('saving_plans_list')
    return render(request, 'saving_plans/confirm_delete.html', {'object': plan})

# Deposit Views
@login_required
def deposit_list(request):
    deposits = Deposit.objects.filter(pocket__agent=request.user).order_by('-created_at', '-pk')
    return render(request, 'deposit/list.html', {'deposits': deposits})


@login_required
@transaction.atomic 
def deposit_create(request):
    if request.method == 'POST':
        try:
            # Get data from POST
            selected_user_id = request.POST.get('selected_user')
            plan_id = request.POST.get('plan')
            payment_mode = request.POST.get('payment_mode', 'recharge')
            amount = request.POST.get('amount')
            payment_times = request.POST.get('payment_times')
            fees = request.POST.get('fees')
            
            # Validate required fields
            errors = {}
            if not selected_user_id:
                errors['selected_user'] = 'User is required'
            if not plan_id:
                errors['plan'] = 'Plan is required'
            if payment_mode not in {'recharge', 'due_day'}:
                errors['payment_mode'] = 'Invalid payment mode'
            if not amount:
                errors['amount'] = 'Amount is required'
            if not payment_times:
                errors['payment_times'] = 'Payment times is required'
            
            if errors:
                return JsonResponse({'errors': errors}, status=400)
            
            # Convert and validate types
            try:
                amount = int(float(amount))
                payment_times = int(payment_times)
                if amount <= 0:
                    errors['amount'] = 'Amount must be positive'
                if payment_times <= 0:
                    errors['payment_times'] = 'Payment times must be positive'
            except (ValueError, TypeError):
                errors['amount'] = 'Invalid amount or payment times'
            
            if errors:
                return JsonResponse({'errors': errors}, status=400)
            
            # Get and validate plan
            try:
                plan = SavingPlans.objects.get(pk=plan_id)
            except SavingPlans.DoesNotExist:
                return JsonResponse({'error': 'Plan not found'}, status=400)

            if str(plan.user_id) != str(selected_user_id):
                return JsonResponse({'error': 'Selected plan does not belong to the selected user'}, status=400)
            
            sync_plan_balance(plan)
            book_fee_paid = sync_plan_activation(plan)
            plan_total = get_plan_total_amount(plan)
            is_due_day_payment = payment_mode == 'due_day'
            is_free_savings_deposit = plan.savings_type == 'irregular' and not is_due_day_payment
            due_days = get_due_days(plan)
            pending_days = get_pending_days(plan)
            payable_days = due_days if is_due_day_payment else pending_days
            paid_days_count = get_completed_days(plan)
            remaining_days = len(payable_days)
            total_deposited = plan.balance

            if is_free_savings_deposit:
                payment_times = 1
                selected_payable_days = []
                start_day = None
                end_day = None
                total_deposit_amount = amount
            elif is_due_day_payment and not due_days:
                return JsonResponse({'error': 'Aucun jour du disponible pour ce plan.'}, status=400)
            elif not is_due_day_payment and not pending_days:
                if due_days:
                    return JsonResponse({'error': 'Les jours en attente de recharge sont termines. Utilisez le paiement du jour du pour regler les jours dus.'}, status=400)
                return JsonResponse({'error': 'This plan is already completed'}, status=400)

            if is_due_day_payment and not is_free_savings_deposit:
                payment_times = 1
            
            if not is_free_savings_deposit and payment_times > remaining_days:
                return JsonResponse({
                    'error': f"Le nombre de jours a payer depasse les jours restants ({remaining_days})."
                }, status=400)

            if not is_free_savings_deposit:
                selected_payable_days = payable_days[:payment_times]
                start_day = selected_payable_days[0]['day']
                end_day = selected_payable_days[-1]['day']
                expected_next_amount = selected_payable_days[0]['expected_amount']

                if is_due_day_payment:
                    amount = expected_next_amount

                if plan.savings_type == 'irregular' and amount != expected_next_amount:
                    return JsonResponse({
                        'error': f"Montant invalide pour le prochain jour a regler ({start_day}). Le montant attendu est {expected_next_amount} HTG."
                    }, status=400)

                total_deposit_amount = sum(item['expected_amount'] for item in selected_payable_days) if (plan.savings_type == 'irregular' or is_due_day_payment) else amount * payment_times

            remaining_amount = plan_total - total_deposited
            
            if not is_free_savings_deposit and total_deposit_amount > remaining_amount:
                return JsonResponse({
                    'error': f'Total deposit ({total_deposit_amount} HTG) exceeds remaining amount ({remaining_amount} HTG)'
                }, status=400)
            
            if not is_free_savings_deposit and not plan.is_active and not book_fee_paid:
                return JsonResponse({'error': 'Book payment is required before recharging this plan'}, status=400)
            
            # Get pocket
            try:
                pocket = Pocket.objects.get(agent=request.user)
            except Pocket.DoesNotExist:
                return JsonResponse({'error': 'Pocket not found'}, status=400)

            if pocket.amount < total_deposit_amount:
                return JsonResponse({
                    'error': f"Credit agent insuffisant. Solde disponible: {pocket.amount} HTG, montant requis: {total_deposit_amount} HTG."
                }, status=400)
            
            deductions = get_plan_event_deductions(plan, PayrollEventType.DEPOSIT, total_deposit_amount)

            # Create deposit
            if plan.savings_type == 'irregular':
                deposit = Deposit.objects.create(
                    plan=plan,
                    amount=total_deposit_amount,
                    payment_times=payment_times,
                    pocket=pocket
                )
            else:
                deposit = Deposit.objects.create(
                    plan=plan,
                    amount=amount,
                    payment_times=payment_times,
                    pocket=pocket
                )
            
            # Create transaction
            deposit_dict = Deposit.to_dict(deposit)
            deposit_dict['batch_days_count'] = payment_times
            deposit_dict['batch_total_amount'] = total_deposit_amount
            deposit_dict['start_day'] = start_day
            deposit_dict['end_day'] = end_day
            deposit_dict['target_days'] = [item['day'] for item in selected_payable_days]
            deposit_dict['free_amount'] = is_free_savings_deposit
            deposit_dict['paid_days_before'] = paid_days_count
            deposit_dict['payment_mode'] = payment_mode
            deposit_dict['payment_mode_label'] = 'Paiement jour du' if is_due_day_payment else 'Recharge'
            deposit_dict['deductions'] = deductions
            transaction_obj = Transaction.objects.create(
                user=request.user,
                sender=request.user,
                recipient=plan.user,
                meta_data={'deposit_dict': deposit_dict},
                type=TansactionType.DEPOSIT,
                status=Status.COMPLETE
            )
            apply_deposit_financial_effects(
                plan=plan,
                pocket=pocket,
                amount=total_deposit_amount,
            )
            transaction_obj.append_history(
                "Depot enregistre",
                actor=request.user,
                details=(
                    f"{'Depot libre' if is_free_savings_deposit else ('1 jour du regle' if is_due_day_payment else f'{payment_times} jour(s) regle(s)')} "
                    f"pour {plan.user.get_full_name() or plan.user.email}."
                ),
            )
            create_payroll_entries_for_event(
                plan=plan,
                event_type=PayrollEventType.DEPOSIT,
                base_amount=total_deposit_amount,
                transaction_obj=transaction_obj,
                agent_user=request.user,
                source_user=request.user,
            )
            send_transaction_chat_notifications(
                transaction_obj,
                plan=plan,
                agent_user=request.user,
                actor_user=request.user,
            )
            
            return JsonResponse({'success': True, 'transaction_id': transaction_obj.id})
        except ValidationError as e:
            message = e.message_dict if hasattr(e, 'message_dict') else e.messages if hasattr(e, 'messages') else str(e)
            return JsonResponse({'error': message}, status=400)
            
        except Exception as e:
            return JsonResponse({'error': str(e) or 'An unexpected error occurred'}, status=500)
    
    # GET request
    agent_book_activations_count = UserFee.objects.filter(agent=request.user).count()
    return render(request, 'agent/deposit.html', {
        'agent_book_activations_count': agent_book_activations_count,
    })


@login_required
@transaction.atomic
def pay_plan_book(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)

    plan_id = request.POST.get('plan')
    selected_user_id = request.POST.get('selected_user')

    if not plan_id or not selected_user_id:
        return JsonResponse({'error': 'User and plan are required'}, status=400)

    try:
        plan = SavingPlans.objects.get(pk=plan_id)
    except SavingPlans.DoesNotExist:
        return JsonResponse({'error': 'Plan not found'}, status=404)

    if str(plan.user_id) != str(selected_user_id):
        return JsonResponse({'error': 'Selected plan does not belong to the selected user'}, status=400)

    if UserFee.objects.filter(plan=plan).exists():
        sync_plan_activation(plan, book_fee_paid=True)
        return JsonResponse({'success': True, 'already_paid': True, 'book_price': float(plan.book_price)})

    admin_pocket = get_or_create_system_admin_pocket()
    if admin_pocket is None:
        return JsonResponse({'error': 'Admin pocket not found. Create an admin or superadmin pocket first.'}, status=400)

    account, _ = SavingAccount.objects.get_or_create(user=plan.user)
    if account.amount < float(plan.book_price):
        return JsonResponse({
            'error': f"Solde utilisateur insuffisant. Solde disponible: {account.amount} HTG, montant requis: {float(plan.book_price)} HTG."
        }, status=400)

    fee = UserFee.objects.create(
        agent=request.user,
        plan=plan,
        amount=float(plan.book_price),
    )
    account.amount -= float(plan.book_price)
    account.save(update_fields=['amount'])
    sync_plan_activation(plan, book_fee_paid=True)
    create_payroll_entries_for_event(
        plan=plan,
        event_type=PayrollEventType.BOOK_ACTIVATION,
        base_amount=float(plan.book_price),
        agent_user=request.user,
        source_user=request.user,
    )

    return JsonResponse({
        'success': True,
        'book_price': fee.amount,
        'agent_book_activations_count': UserFee.objects.filter(agent=request.user).count(),
    })

def api_deposit_users(request):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Not authenticated'}, status=401)
    if not _is_agent_like(request.user):
        return JsonResponse({'error': 'Forbidden'}, status=403)

    users = User.objects.filter(
        savings_plans__isnull=False
    ).exclude(
        pk=request.user.pk
    ).distinct().order_by('first_name', 'last_name', 'email')

    users_data = [
        {
            'id': user.id,
            'full_name': user.get_full_name().strip() or user.email,
            'email': user.email,
            'telephone': getattr(user, 'telephone', ''),
        }
        for user in users
    ]

    return JsonResponse(users_data, safe=False)

def api_user_plans(request, user_id):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Not authenticated'}, status=401)
    if not _is_agent_like(request.user):
        return JsonResponse({'error': 'Forbidden'}, status=403)

    plans = SavingPlans.objects.filter(user_id=user_id).select_related('user', 'plan_configuration').order_by('-created_at')
    plans_data = []

    for plan in plans:
        sync_plan_balance(plan)
        book_fee_paid = sync_plan_activation(plan)
        total_amount = get_plan_total_amount(plan)
        completed_days = get_completed_days(plan)
        due_days = get_due_days(plan)
        pending_days = get_pending_days(plan)
        payable_days = get_next_payable_days(plan)
        remaining_days = len(payable_days)
        next_due_day = due_days[0]['day'] if due_days else None
        next_due_amount = due_days[0]['expected_amount'] if due_days else None
        next_recharge_day = pending_days[0]['day'] if pending_days else None
        next_recharge_amount = pending_days[0]['expected_amount'] if pending_days else None
        plans_data.append({
            'id': plan.id,
            'user_id': plan.user_id,
            'display_text': f"Plan {plan.id} - {plan.plan_type or plan.get_savings_type_display()} - {plan.amount} HTG/{plan.period} jours",
            'plan_type': plan.plan_type,
            'savings_type': plan.savings_type,
            'savings_type_display': plan.get_savings_type_display(),
            'amount': plan.amount,
            'period': plan.period,
            'balance': plan.balance,
            'total_amount': total_amount,
            'remaining_amount': total_amount - plan.balance,
            'completed_days': completed_days,
            'remaining_days': remaining_days,
            'due_days_count': len(due_days),
            'pending_days_count': len(pending_days),
            'next_due_day': next_due_day,
            'next_due_amount': next_due_amount,
            'next_recharge_day': next_recharge_day,
            'next_recharge_amount': next_recharge_amount,
            'is_active': plan.is_active,
            'book_fee_paid': book_fee_paid,
            'is_end': plan.is_end,
            'book_price': plan.book_price,
            'agent_gain_percentage': float(plan.agent_gain_percentage),
            'admin_gain_percentage': float(plan.admin_gain_percentage),
            'agent_activation_payroll_percentage': float(plan.agent_activation_payroll_percentage),
            'agent_deposit_payroll_percentage': float(plan.agent_deposit_payroll_percentage),
            'agent_withdrawal_payroll_percentage': float(plan.agent_withdrawal_payroll_percentage),
            'agent_transfer_payroll_percentage': float(plan.agent_transfer_payroll_percentage),
            'admin_activation_payroll_percentage': float(plan.admin_activation_payroll_percentage),
            'admin_deposit_payroll_percentage': float(plan.admin_deposit_payroll_percentage),
            'admin_withdrawal_payroll_percentage': float(plan.admin_withdrawal_payroll_percentage),
            'admin_transfer_payroll_percentage': float(plan.admin_transfer_payroll_percentage),
            'easywallet_to_gourde_rate': plan.easywallet_to_gourde_rate,
            'user': str(plan.user),
        })

    return JsonResponse(plans_data, safe=False)

def api_available_plans(request):
    """API endpoint to get available plans for the current user"""
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Not authenticated'}, status=401)
    
    plans = SavingPlans.objects.exclude(user=request.user.pk)
    plans_data = []
    
    for plan in plans:
        sync_plan_balance(plan)
        sync_plan_activation(plan)
        plans_data.append({
            'id': plan.id,
            'display_text': f"Plan {plan.id} - {plan.plan_type or plan.get_savings_type_display()} - {plan.amount} HTG/{plan.period} jours - {plan.user.__str__()}",
            'plan_type': plan.plan_type,
            'savings_type': plan.savings_type,
            'savings_type_display': plan.get_savings_type_display(),
            'amount': plan.amount,
            'period': plan.period,
            'balance': plan.balance,
            'is_active': plan.is_active,
            'book_price': plan.book_price,
            'agent_gain_percentage': float(plan.agent_gain_percentage),
            'admin_gain_percentage': float(plan.admin_gain_percentage),
            'agent_activation_payroll_percentage': float(plan.agent_activation_payroll_percentage),
            'agent_deposit_payroll_percentage': float(plan.agent_deposit_payroll_percentage),
            'agent_withdrawal_payroll_percentage': float(plan.agent_withdrawal_payroll_percentage),
            'agent_transfer_payroll_percentage': float(plan.agent_transfer_payroll_percentage),
            'admin_activation_payroll_percentage': float(plan.admin_activation_payroll_percentage),
            'admin_deposit_payroll_percentage': float(plan.admin_deposit_payroll_percentage),
            'admin_withdrawal_payroll_percentage': float(plan.admin_withdrawal_payroll_percentage),
            'admin_transfer_payroll_percentage': float(plan.admin_transfer_payroll_percentage),
            'easywallet_to_gourde_rate': plan.easywallet_to_gourde_rate,
            'user': str(plan.user),
        })
    
    return JsonResponse(plans_data, safe=False)

def api_plan_detail(request, plan_id):
    """API endpoint to get detailed plan information"""
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Not authenticated'}, status=401)
    
    try:
        plan = SavingPlans.objects.get(id=plan_id)
        if not _can_access_plan(request.user, plan):
            return JsonResponse({'error': 'Forbidden'}, status=403)
        sync_plan_balance(plan)
        sync_plan_activation(plan)
        plan_data = {
            'id': plan.id,
            'plan_type': plan.plan_type,
            'savings_type': plan.savings_type,
            'savings_type_display': plan.get_savings_type_display(),
            'amount': plan.amount,
            'period': plan.period,
            'balance': plan.balance,
            'book_price': plan.book_price,
            'agent_gain_percentage': float(plan.agent_gain_percentage),
            'admin_gain_percentage': float(plan.admin_gain_percentage),
            'agent_activation_payroll_percentage': float(plan.agent_activation_payroll_percentage),
            'agent_deposit_payroll_percentage': float(plan.agent_deposit_payroll_percentage),
            'agent_withdrawal_payroll_percentage': float(plan.agent_withdrawal_payroll_percentage),
            'agent_transfer_payroll_percentage': float(plan.agent_transfer_payroll_percentage),
            'admin_activation_payroll_percentage': float(plan.admin_activation_payroll_percentage),
            'admin_deposit_payroll_percentage': float(plan.admin_deposit_payroll_percentage),
            'admin_withdrawal_payroll_percentage': float(plan.admin_withdrawal_payroll_percentage),
            'admin_transfer_payroll_percentage': float(plan.admin_transfer_payroll_percentage),
            'easywallet_to_gourde_rate': plan.easywallet_to_gourde_rate,
            'is_active': plan.is_active,
            'is_end': plan.is_end,
            'created_at': timezone.localtime(plan.created_at).isoformat(),
            'start_at': timezone.localtime(plan.start_at).isoformat() if plan.start_at else None,
            'end_at': timezone.localtime(plan.end_at).isoformat() if plan.end_at else None,
        }
        return JsonResponse(plan_data)
    except SavingPlans.DoesNotExist:
        return JsonResponse({'error': 'Plan not found'}, status=404)

def api_plan_deposits(request, plan_id):
    """API endpoint to get deposit history for a plan"""
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Not authenticated'}, status=401)
    
    try:
        plan = SavingPlans.objects.get(id=plan_id)
        if not _can_access_plan(request.user, plan):
            return JsonResponse({'error': 'Forbidden'}, status=403)
        deposits = Deposit.objects.filter(plan=plan).order_by('-created_at')[:10]
        deposits_data = []
        
        for deposit in deposits:
            deposits_data.append({
                'id': deposit.id,
                'amount': deposit.amount,
                'payment_times': deposit.payment_times,
                'total_amount': deposit.amount * deposit.payment_times,
                'created_at': timezone.localtime(deposit.created_at).strftime('%Y-%m-%d %H:%M'),
            })
        
        return JsonResponse(deposits_data, safe=False)
    except SavingPlans.DoesNotExist:
        return JsonResponse({'error': 'Plan not found'}, status=404)


@login_required
def api_withdrawable_days(request, plan_id):
    try:
        plan = SavingPlans.objects.get(pk=plan_id, user=request.user)
    except SavingPlans.DoesNotExist:
        return JsonResponse({'error': 'Plan not found'}, status=404)

    sync_plan_balance(plan)
    available_days = get_paid_days_for_plan(plan)
    return JsonResponse({
        'plan_id': plan.pk,
        'plan_type': plan.plan_type,
        'savings_type': plan.savings_type,
        'days': available_days,
    })
    
@login_required
def deposit_update(request, pk):
    deposit = get_object_or_404(Deposit, pk=pk, pocket__agent=request.user)
    if request.method == 'POST':
        form = DepositForm(request.POST, instance=deposit)
        if form.is_valid():
            form.save()
            return redirect('deposit_list')
    else:
        form = DepositForm(instance=deposit)
    return render(request, 'deposit/form.html', {'form': form})

@login_required
def deposit_delete(request, pk):
    deposit = get_object_or_404(Deposit, pk=pk, pocket__agent=request.user)
    if request.method == 'POST':
        deposit.delete()
        return redirect('deposit_list')
    return render(request, 'deposit/confirm_delete.html', {'object': deposit})

# Withdrawal Views
@login_required
def withdrawal_list(request):
    withdrawals = Withdrawal.objects.filter(user_id=request.user.id).order_by('-id')
    return render(request, 'withdrawal/list.html', {'withdrawals': withdrawals})

@login_required
@transaction.atomic 
def withdrawal_create(request):
    my_plans = SavingPlans.objects.filter(user=request.user).order_by('-created_at')

    if request.method == 'POST':
        plan_id = request.POST.get('plan')
        agent_code = str(request.POST.get('agent_code', '')).strip().upper()
        submitted_secret_code = str(request.POST.get('secret_code', '')).strip()

        if not plan_id:
            return render(request, 'user-account/withdrawal_request.html', {
                'my_plans': my_plans,
                'error_message': "Veuillez choisir un carnet.",
            })

        if not agent_code:
            return render(request, 'user-account/withdrawal_request.html', {
                'my_plans': my_plans,
                'error_message': "Veuillez entrer un code agent.",
            })

        try:
            user_code = request.user.user_code
        except Exception:
            user_code = None

        if not submitted_secret_code or user_code is None or not user_code.check_secret_code(submitted_secret_code):
            return render(request, 'user-account/withdrawal_request.html', {
                'my_plans': my_plans,
                'error_message': "Code secret incorrect.",
            })

        try:
            plan = SavingPlans.objects.get(pk=plan_id, user=request.user)
            sync_plan_balance(plan)
            agent_info = AgentInfo.objects.select_related('user').get(
                agent_code=agent_code,
                status='COMPLETE',
                user__profile__type=ProfileType.AGENT,
                user__user_pocket__isnull=False,
            )
            selected_days = parse_selected_days_from_request(request)
            if not selected_days:
                raise ValidationError("Veuillez choisir au moins un jour a retirer.")

            available_days = get_paid_days_for_plan(plan)
            available_map = {
                int(item['day']): item['amount']
                for item in available_days
            }
            invalid_days = [day for day in selected_days if day not in available_map]
            if invalid_days:
                raise ValidationError("Certains jours selectionnes ne sont pas disponibles.")

            total_amount = sum(available_map[day] for day in selected_days)
            withdrawal_dict = {
                'agent': agent_info.user_id,
                'agent_code': agent_info.agent_code,
                'agent_label': agent_info.user.get_full_name() or agent_info.user.email,
                'user': request.user.pk,
                'plan': plan.pk,
                'plan_label': plan.plan_type or f"Plan {plan.pk}",
                'stage': 'AGENT_CONFIRMATION',
                'selected_days': sorted(selected_days),
                'amount': total_amount,
            }
            withdrawal_transaction = Transaction.objects.create(
                user=request.user,
                sender=agent_info.user,
                recipient=request.user,
                meta_data={'withdrawal_dict': withdrawal_dict},
                type=TansactionType.WITHDRAWAL,
                status=Status.WAITING_VALIDATION,
            )
            withdrawal_transaction.append_history(
                "Demande de retrait creee",
                actor=request.user,
                details=f"Retrait demande via l'agent {agent_info.user.get_full_name() or agent_info.user.email}.",
            )
            send_transaction_chat_notifications(
                withdrawal_transaction,
                plan=plan,
                agent_user=agent_info.user,
                actor_user=request.user,
            )
            messages.success(request, "Votre demande de retrait a ete envoyee a l'agent.")
            return redirect('notifications')
        except (
            SavingPlans.DoesNotExist,
            AgentInfo.DoesNotExist,
            ValidationError,
            ValueError,
            TypeError,
            KeyError,
            json.JSONDecodeError,
        ) as exc:
            if isinstance(exc, ValidationError):
                error_message = " ".join(str(message) for message in exc.messages)
            elif isinstance(exc, AgentInfo.DoesNotExist):
                error_message = "Code agent introuvable ou agent non valide."
            else:
                error_message = str(exc) or "Impossible de creer cette demande de retrait."
            return render(request, 'user-account/withdrawal_request.html', {
                'my_plans': my_plans,
                'error_message': error_message,
            })

    return render(request, 'user-account/withdrawal_request.html', {
        'my_plans': my_plans,
    })

@login_required
def withdrawal_update(request, pk):
    withdrawal = get_object_or_404(Withdrawal, pk=pk, user_id=request.user.id)
    if request.method == 'POST':
        form = WithdrawalForm(request.POST, instance=withdrawal)
        if form.is_valid():
            form.save()
            return redirect('withdrawal_list')
    else:
        form = WithdrawalForm(instance=withdrawal)
    return render(request, 'withdrawal/form.html', {'form': form})

@login_required
def withdrawal_delete(request, pk):
    withdrawal = get_object_or_404(Withdrawal, pk=pk, user_id=request.user.id)
    if request.method == 'POST':
        withdrawal.delete()
        return redirect('withdrawal_list')
    return render(request, 'withdrawal/confirm_delete.html', {'object': withdrawal})

# Transfer Views
@login_required
def transfer_list(request):
    transfers = Transfer.objects.filter(send_user=request.user).order_by('-id')
    return render(request, 'user-account/transactions.html', {'transfers': transfers})

@login_required
def transfer_create(request):
    if request.method == 'POST':
        form = TransferForm(request.POST,current_user=request.user)
        if form.is_valid():
                # Additional validation
                amount = form.cleaned_data.get('amount')
                saving = SavingAccount.objects.get(user=request.user.pk)
                solde = SavingPlans.objects.filter(user=request.user.pk).last()
                is_valid = form.is_valid()
                if saving.amount < amount  and solde.balance < amount:
                    form.add_error('amount', "Votre compte est insuffisant")
                    is_valid = False
                if is_valid:
                    valid_form=form.save(commit=False)
                    valid_form.send_user = request.user
                    transfer_dict= Transfer.to_dict(valid_form)
                    data={
                        'transfer_dict':transfer_dict,
                    }
                    transfer_transaction = Transaction.objects.create(
                        user=request.user,
                        sender=request.user,
                        recipient=valid_form.receive_user,
                        meta_data=data,
                        type=TansactionType.TRANSFER,
                    )
                    transfer_transaction.append_history(
                        "Demande de transfert creee",
                        actor=request.user,
                        details=f"Transfert initie vers {valid_form.receive_user.get_full_name() or valid_form.receive_user.email}.",
                    )
                    send_transaction_chat_notifications(
                        transfer_transaction,
                        plan=valid_form.plan,
                        actor_user=request.user,
                    )
                    return redirect('transactions')
    else:
        form = TransferForm(current_user=request.user)
    return render(request, 'user-account/transfer.html', {'form': form})

@login_required
def transfer_update(request, pk):
    transfer = get_object_or_404(Transfer, pk=pk, send_user=request.user)
    if request.method == 'POST':
        form = TransferForm(request.POST, instance=transfer)
        if form.is_valid():
            form.save()
            return redirect('transfer_list')
    else:
        form = TransferForm(instance=transfer)
    return render(request, 'transfer/form.html', {'form': form})

@login_required
def transfer_delete(request, pk):
    transfer = get_object_or_404(Transfer, pk=pk, send_user=request.user)
    if request.method == 'POST':
        transfer.delete()
        return redirect('transfer_list')
    return render(request, 'transfer/confirm_delete.html', {'object': transfer})  
