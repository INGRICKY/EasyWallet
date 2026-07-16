from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth import get_user_model
from django.contrib import messages
from django.db import models
from savings.models import Transaction, Pocket, Withdrawal, SavingPlans
from django.utils import timezone
from datetime import datetime, timedelta
from savings.models import TansactionType, Status, PayrollEventType
from savings.views import (
    create_payroll_entries_for_event,
    apply_withdrawal_financial_effects,
    get_plan_event_deductions,
    normalize_withdrawal_mode,
    send_transaction_chat_notifications,
    WITHDRAWAL_MODE_LABELS,
)
from django.core.exceptions import ValidationError
from .models import AgentInfo
from .forms import AgentInfoForm
from accounts.models import ProfileType

User = get_user_model()


def _filter_agent_transaction_list(items, search="", start_date="", end_date=""):
    filtered_items = items
    search = (search or "").strip().lower()

    if search:
        def _matches(transaction_obj):
            withdrawal_dict = (transaction_obj.meta_data or {}).get("withdrawal_dict", {}) or {}
            searchable_values = [
                str(transaction_obj.pk),
                str(transaction_obj.transaction_code or ""),
                str(transaction_obj.order_id or ""),
                str(transaction_obj.get_type_display() or transaction_obj.type or ""),
                str(transaction_obj.get_status_display() or transaction_obj.status or ""),
                str(withdrawal_dict.get("plan_label") or ""),
                str(withdrawal_dict.get("amount") or ""),
                str(withdrawal_dict.get("agent_label") or ""),
                str(withdrawal_dict.get("user") or ""),
            ]
            return search in " ".join(searchable_values).lower()

        filtered_items = [item for item in filtered_items if _matches(item)]

    if start_date:
        try:
            start_date_value = datetime.strptime(start_date, "%Y-%m-%d").date()
            filtered_items = [item for item in filtered_items if item.created_at.date() >= start_date_value]
        except ValueError:
            pass

    if end_date:
        try:
            end_date_value = datetime.strptime(end_date, "%Y-%m-%d").date()
            filtered_items = [item for item in filtered_items if item.created_at.date() <= end_date_value]
        except ValueError:
            pass

    return filtered_items

@login_required
def profile(request):
    return render(request,'agent/profile.html')


def _get_admin_recipient():
    return User.objects.filter(
        profile__type__in=[ProfileType.ADMIN, ProfileType.SUPERADMIN]
    ).order_by("id").first()

@login_required
def transactions_view(request):
    transactions = Transaction.objects.select_related("user", "sender", "recipient").filter(
        models.Q(user=request.user) | models.Q(sender=request.user) | models.Q(recipient=request.user)
    ).distinct().order_by("-created_at", "-pk")
    transaction_type = request.GET.get("transaction_type")
    status = request.GET.get("status")
    start_date = request.GET.get("start_date")
    end_date = request.GET.get("end_date")
    search = (request.GET.get("search") or "").strip()

    if transaction_type:
        transactions = transactions.filter(type=transaction_type)
    if status:
        transactions = transactions.filter(status=status)
    if start_date:
        try:
            transactions = transactions.filter(created_at__date__gte=datetime.strptime(start_date, "%Y-%m-%d").date())
        except ValueError:
            pass
    if end_date:
        try:
            transactions = transactions.filter(created_at__date__lte=datetime.strptime(end_date, "%Y-%m-%d").date())
        except ValueError:
            pass
    if search:
        transactions = transactions.filter(
            models.Q(transaction_code__icontains=search)
            | models.Q(order_id__icontains=search)
            | models.Q(user__first_name__icontains=search)
            | models.Q(user__last_name__icontains=search)
            | models.Q(user__email__icontains=search)
            | models.Q(sender__first_name__icontains=search)
            | models.Q(sender__last_name__icontains=search)
            | models.Q(sender__email__icontains=search)
            | models.Q(recipient__first_name__icontains=search)
            | models.Q(recipient__last_name__icontains=search)
            | models.Q(recipient__email__icontains=search)
        )
    return render(request,'agent/transactions.html',{'transactions':transactions, 'transaction_types': TansactionType.choices, 'statuses': Status.choices})

@login_required
def notifications_view(request):
    try:
        my_pocket = Pocket.objects.get(agent=request.user)
    except Pocket.DoesNotExist:
        messages.error(request, "Aucun compte agent n'a ete trouve.")
        my_pocket = None

    withdrawal_requests = Transaction.objects.filter(
        type=TansactionType.WITHDRAWAL,
        status=Status.WAITING_VALIDATION,
    ).order_by('-created_at')
    withdrawal_requests = [
        transaction_obj for transaction_obj in withdrawal_requests
        if str(transaction_obj.meta_data.get('withdrawal_dict', {}).get('agent')) == str(request.user.pk)
    ]

    # Demandes en attente où l'agent est l'utilisateur (doit choisir carnet/jours)
    user_withdrawal_transactions = Transaction.objects.filter(
        type=TansactionType.WITHDRAWAL,
    ).order_by('-created_at')
    withdrawal_transactions = [
        t for t in user_withdrawal_transactions
        if str(t.meta_data.get('withdrawal_dict', {}).get('user')) == str(request.user.pk)
        and t.status == Status.PENDING
    ]
    waiting_agent_withdrawal_transactions = [
        t for t in user_withdrawal_transactions
        if str(t.meta_data.get('withdrawal_dict', {}).get('user')) == str(request.user.pk)
        and t.status == Status.WAITING_VALIDATION
    ]

    pending_search = request.GET.get("pending_search", "")
    pending_start_date = request.GET.get("pending_start_date", "")
    pending_end_date = request.GET.get("pending_end_date", "")
    sent_search = request.GET.get("sent_search", "")
    sent_start_date = request.GET.get("sent_start_date", "")
    sent_end_date = request.GET.get("sent_end_date", "")
    validate_search = request.GET.get("validate_search", "")
    validate_start_date = request.GET.get("validate_start_date", "")
    validate_end_date = request.GET.get("validate_end_date", "")
    system_search = request.GET.get("system_search", "")
    system_start_date = request.GET.get("system_start_date", "")
    system_end_date = request.GET.get("system_end_date", "")

    system_transactions = Transaction.objects.select_related("user", "sender", "recipient").all().order_by("-created_at", "-pk")
    if system_search:
        system_transactions = system_transactions.filter(
            models.Q(transaction_code__icontains=system_search)
            | models.Q(order_id__icontains=system_search)
            | models.Q(user__first_name__icontains=system_search)
            | models.Q(user__last_name__icontains=system_search)
            | models.Q(user__email__icontains=system_search)
            | models.Q(sender__first_name__icontains=system_search)
            | models.Q(sender__last_name__icontains=system_search)
            | models.Q(sender__email__icontains=system_search)
            | models.Q(recipient__first_name__icontains=system_search)
            | models.Q(recipient__last_name__icontains=system_search)
            | models.Q(recipient__email__icontains=system_search)
        )
    if system_start_date:
        try:
            system_transactions = system_transactions.filter(created_at__date__gte=datetime.strptime(system_start_date, "%Y-%m-%d").date())
        except ValueError:
            pass
    if system_end_date:
        try:
            system_transactions = system_transactions.filter(created_at__date__lte=datetime.strptime(system_end_date, "%Y-%m-%d").date())
        except ValueError:
            pass

    withdrawal_transactions = _filter_agent_transaction_list(
        withdrawal_transactions,
        search=pending_search,
        start_date=pending_start_date,
        end_date=pending_end_date,
    )
    waiting_agent_withdrawal_transactions = _filter_agent_transaction_list(
        waiting_agent_withdrawal_transactions,
        search=sent_search,
        start_date=sent_start_date,
        end_date=sent_end_date,
    )
    withdrawal_requests = _filter_agent_transaction_list(
        withdrawal_requests,
        search=validate_search,
        start_date=validate_start_date,
        end_date=validate_end_date,
    )

    if request.method == 'POST':
        transaction_id = request.POST.get('transaction_id')
        if transaction_id:
            try:
                if my_pocket is None:
                    raise ValidationError("Aucun compte agent n'a ete trouve.")
                transaction_obj = Transaction.objects.get(
                    pk=transaction_id,
                    type=TansactionType.WITHDRAWAL,
                    status=Status.WAITING_VALIDATION,
                )
                if str(transaction_obj.meta_data.get('withdrawal_dict', {}).get('agent')) != str(request.user.pk):
                    raise ValidationError("Cette demande n'appartient pas a cet agent.")
                withdrawal_dict = transaction_obj.meta_data.get('withdrawal_dict', {})
                withdrawal_mode = normalize_withdrawal_mode(request.POST.get("withdrawal_mode"))
                plan = SavingPlans.objects.get(pk=int(withdrawal_dict['plan']))
                withdrawal = Withdrawal.objects.create(
                    plan=plan,
                    agent=request.user,
                    user_id=int(withdrawal_dict['user']),
                    pocket=my_pocket,
                    amount=float(withdrawal_dict['amount']),
                )
                deductions = get_plan_event_deductions(
                    plan=plan,
                    event_type=PayrollEventType.WITHDRAWAL,
                    base_amount=float(withdrawal_dict['amount']),
                )
                withdrawal_dict['final_withdrawal_id'] = withdrawal.pk
                withdrawal_dict['deductions'] = deductions
                withdrawal_dict['withdrawal_mode'] = withdrawal_mode
                withdrawal_dict['withdrawal_mode_label'] = WITHDRAWAL_MODE_LABELS[withdrawal_mode]
                transaction_obj.meta_data['withdrawal_dict'] = withdrawal_dict
                create_payroll_entries_for_event(
                    plan=plan,
                    event_type=PayrollEventType.WITHDRAWAL,
                    base_amount=float(withdrawal_dict['amount']),
                    transaction_obj=transaction_obj,
                    agent_user=request.user,
                    source_user=request.user,
                )
                transaction_obj.sender = request.user
                transaction_obj.recipient = transaction_obj.recipient or User.objects.filter(pk=int(withdrawal_dict['user'])).first()
                transaction_obj.save(update_fields=["sender", "recipient", "meta_data", "updated_at"])
                transaction_obj.append_history(
                    "Retrait valide",
                    actor=request.user,
                    details=f"{WITHDRAWAL_MODE_LABELS[withdrawal_mode]} confirme pour {withdrawal_dict.get('amount')} HTG.",
                    status=Status.COMPLETE,
                )
                apply_withdrawal_financial_effects(
                    plan=plan,
                    pocket=my_pocket,
                    user=withdrawal.user,
                    amount=float(withdrawal_dict['amount']),
                )
                send_transaction_chat_notifications(
                    transaction_obj,
                    plan=plan,
                    agent_user=request.user,
                    actor_user=request.user,
                )
                messages.success(request, "Retrait valide avec succes.")
                return redirect('agent_notifications')
            except (Transaction.DoesNotExist, SavingPlans.DoesNotExist, ValidationError, KeyError, TypeError, ValueError):
                messages.error(request, "Impossible de valider ce retrait.")

    return render(request, 'agent/notifications.html', {
        'my_pocket': my_pocket,
        'withdrawal_requests': withdrawal_requests,
        'withdrawal_transactions': withdrawal_transactions,
        'waiting_agent_withdrawal_transactions': waiting_agent_withdrawal_transactions,
        'system_transactions': system_transactions[:120],
        'agent_list_filters': {
            'pending_search': pending_search,
            'pending_start_date': pending_start_date,
            'pending_end_date': pending_end_date,
            'sent_search': sent_search,
            'sent_start_date': sent_start_date,
            'sent_end_date': sent_end_date,
            'validate_search': validate_search,
            'validate_start_date': validate_start_date,
            'validate_end_date': validate_end_date,
            'system_search': system_search,
            'system_start_date': system_start_date,
            'system_end_date': system_end_date,
        },
    })

@login_required
def agent_space_view(request):
    return render(request,'agent/agent_space.html')




@login_required
def create_agent_info(request):
    # Check if the user already has agent info
    if hasattr(request.user, 'agent_info'):
        return redirect('update_agent_info')
    
    if request.method == 'POST':
        form = AgentInfoForm(request.POST, user=request.user)
        
        if form.is_valid():
            agent_info = form.save(commit=False)
            agent_info.user = request.user
            agent_info.save()
            agent_info_dict= AgentInfo.to_dict(agent_info)

            data = {
                'agent_info_dict':agent_info_dict,
            }
            transaction_obj = Transaction.objects.create(
                user=request.user,
                sender=request.user,
                recipient=_get_admin_recipient(),
                meta_data=data,
                type=TansactionType.AGENT_REQUEST,
                status=Status.PENDING,
            )
            transaction_obj.append_history(
                "Demande agent creee",
                actor=request.user,
                details="Demande de validation envoyee a l'administration.",
            )
            agent_info.save()
            return redirect('home')  # Replace with your success URL
    else:
        form = AgentInfoForm(user=request.user)
    
    return render(request, 'user-account/agent_request.html', {'form': form})

@login_required
def update_agent_info(request):
    agent_info = get_object_or_404(AgentInfo, user=request.user)
    
    if request.method == 'POST':
        form = AgentInfoForm(request.POST, instance=agent_info, user=request.user)
       
        if form.is_valid():
            valid_form = form.save(commit=False)
            agent_info_dict= AgentInfo.to_dict(valid_form)

            data = {
                'agent_info_dict':agent_info_dict,
            }
            transaction_obj, created = Transaction.objects.get_or_create(
                user=request.user,
                type=TansactionType.AGENT_REQUEST,
                status=Status.PENDING,
                defaults={
                    "sender": request.user,
                    "recipient": _get_admin_recipient(),
                    "meta_data": data,
                },
            )
            if not created:
                transaction_obj.sender = request.user
                transaction_obj.recipient = transaction_obj.recipient or _get_admin_recipient()
                transaction_obj.meta_data = data
                transaction_obj.save(update_fields=["sender", "recipient", "meta_data", "updated_at"])
                transaction_obj.append_history(
                    "Demande agent mise a jour",
                    actor=request.user,
                    details="Les informations agent ont ete actualisees.",
                )
            else:
                transaction_obj.append_history(
                    "Demande agent creee",
                    actor=request.user,
                    details="Demande de validation envoyee a l'administration.",
                )
            valid_form.save()
            return redirect('home')  # Replace with your success URL
    else:
        form = AgentInfoForm(instance=agent_info, user=request.user)
    
    return render(request, 'user-account/agent_request.html', {'form': form})

@login_required
def agent_info_detail(request):
    agent_info = get_object_or_404(AgentInfo, user=request.user)
    return render(request, 'agent_info/detail.html', {'agent_info': agent_info})
