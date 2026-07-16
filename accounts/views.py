from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from datetime import datetime
import json

from savings.models import (
    AgentPayroll,
    Deposit,
    Pocket,
    SavingAccount,
    SavingPlans,
    Status,
    TansactionType,
    Transaction,
    Transfer,
    UserFee,
    Withdrawal,
)
from savings.views import (
    get_paid_days_for_plan,
    sync_plan_balance,
    create_payroll_entries_for_event,
    parse_selected_days_from_request,
    send_transaction_chat_notifications,
)
from savings.models import PayrollEventType
from admins.models import SiteSettings

from .forms import PasswordChangeForm, UserCodeForm, UserPreferenceForm, UserUpdateForm
from .models import ChatMessage, Profile, ProfileType, User


@login_required
def profile(request):
    user = request.user
    profile_obj, _ = Profile.objects.get_or_create(
        user=user,
        defaults={"type": ProfileType.USER},
    )
    try:
        secret_code = user.user_code.secret_code
    except ObjectDoesNotExist:
        secret_code = None

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "preferences":
            preference_form = UserPreferenceForm(request.POST, instance=profile_obj)
            if preference_form.is_valid():
                preference_form.save()
                messages.success(request, "Vos parametres personnels ont ete mis a jour.")
                return redirect(reverse("profile"))
        elif action == "reset_preferences":
            profile_obj.reset_personalization()
            profile_obj.save(
                update_fields=[
                    "preferred_appearance_mode",
                ]
            )
            messages.success(request, "Les parametres d'affichage ont ete reinitialises.")
            return redirect(f"{reverse('profile')}?reset_display=1")
    else:
        preference_form = UserPreferenceForm(instance=profile_obj)

    context = {
        'user': user,
        'profile': profile_obj,
        'secret_code': secret_code,
        'preference_form': preference_form,
    }
    return render(request, 'user-account/profile.html', context)


@login_required
def edit_profile(request):
    if request.method == 'POST':
        form = UserUpdateForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()

            profile = request.user.profile
            profile.save()

            messages.success(request, 'Votre profil a ete mis a jour avec succes.')
            return redirect('profile')
    else:
        form = UserUpdateForm(instance=request.user)

    return render(request, 'user-account/edit_profile.html', {'form': form})


@login_required
def change_password(request):
    if request.method == 'POST':
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            new_password = form.cleaned_data['new_password1']
            request.user.set_password(new_password)
            request.user.save()

            from django.contrib.auth import update_session_auth_hash

            update_session_auth_hash(request, request.user)

            messages.success(request, 'Votre mot de passe a ete change avec succes!')
            return redirect('profile')
    else:
        form = PasswordChangeForm(request.user)

    return render(request, 'user-account/change_password.html', {'form': form})


@login_required
def transactions_view(request):
    transactions = Transaction.objects.select_related(
        "user",
        "user__profile",
        "sender",
        "sender__profile",
        "recipient",
        "recipient__profile",
    ).filter(
        Q(user=request.user)
        | Q(sender=request.user)
        | Q(recipient=request.user)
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
    return render(
        request,
        'user-account/transactions.html',
        {
            'transactions': transactions,
            'transaction_types': TansactionType.choices,
            'statuses': Status.choices,
        },
    )


@login_required
def global_search_view(request):
    query = (request.GET.get("q") or "").strip()
    profile = getattr(request.user, "profile", None)
    accessible_sections = set(getattr(profile, "effective_access_sections", []) or [])
    can_search_admin_data = bool(
        {"admin_space", "admin_users", "admin_clients", "admin_agents", "admin_transactions", "admin_reports"}
        & accessible_sections
    )

    users = User.objects.none()
    transactions = Transaction.objects.none()
    plans = SavingPlans.objects.none()
    payrolls = AgentPayroll.objects.none()

    if query:
        transaction_filter = (
            Q(transaction_code__icontains=query)
            | Q(order_id__icontains=query)
            | Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(user__email__icontains=query)
            | Q(sender__first_name__icontains=query)
            | Q(sender__last_name__icontains=query)
            | Q(sender__email__icontains=query)
            | Q(recipient__first_name__icontains=query)
            | Q(recipient__last_name__icontains=query)
            | Q(recipient__email__icontains=query)
        )
        plan_filter = (
            Q(plan_type__icontains=query)
            | Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(user__email__icontains=query)
            | Q(user__telephone__icontains=query)
        )

        if can_search_admin_data:
            users = User.objects.select_related("profile").filter(
                Q(first_name__icontains=query)
                | Q(last_name__icontains=query)
                | Q(email__icontains=query)
                | Q(telephone__icontains=query)
                | Q(nif_or_cin__icontains=query)
            ).order_by("first_name", "last_name", "email")[:12]
            transactions = Transaction.objects.select_related(
                "user",
                "user__profile",
                "sender",
                "sender__profile",
                "recipient",
                "recipient__profile",
            ).filter(transaction_filter).order_by("-created_at", "-pk")[:12]
            plans = SavingPlans.objects.select_related("user", "user__profile").filter(plan_filter).order_by("-created_at")[:12]
            payrolls = AgentPayroll.objects.select_related("agent", "agent__profile", "admin_user").filter(
                Q(agent__first_name__icontains=query)
                | Q(agent__last_name__icontains=query)
                | Q(agent__email__icontains=query)
                | Q(admin_user__first_name__icontains=query)
                | Q(admin_user__last_name__icontains=query)
                | Q(admin_user__email__icontains=query)
            ).order_by("-created_at", "-pk")[:8]
        else:
            transactions = Transaction.objects.select_related(
                "user",
                "user__profile",
                "sender",
                "sender__profile",
                "recipient",
                "recipient__profile",
            ).filter(
                Q(user=request.user) | Q(sender=request.user) | Q(recipient=request.user),
                transaction_filter,
            ).order_by("-created_at", "-pk")[:12]
            plans = SavingPlans.objects.select_related("user", "user__profile").filter(user=request.user).filter(plan_filter).order_by("-created_at")[:12]

    base_template = "admins/base.html" if "admin_space" in accessible_sections else "base.html"
    return render(
        request,
        "user-account/global_search.html",
        {
            "query": query,
            "users": users,
            "transactions": transactions,
            "plans": plans,
            "payrolls": payrolls,
            "can_search_admin_data": can_search_admin_data,
            "base_template": base_template,
        },
    )


@login_required
@transaction.atomic
def notifications_view(request):
    user_withdrawal_transactions = Transaction.objects.filter(
        type=TansactionType.WITHDRAWAL,
    ).order_by('-created_at')
    withdrawal_transactions = [
        transaction_obj for transaction_obj in user_withdrawal_transactions
        if str(transaction_obj.meta_data.get('withdrawal_dict', {}).get('user')) == str(request.user.pk)
        and transaction_obj.status == Status.PENDING
    ]
    waiting_agent_withdrawal_transactions = [
        transaction_obj for transaction_obj in user_withdrawal_transactions
        if str(transaction_obj.meta_data.get('withdrawal_dict', {}).get('user')) == str(request.user.pk)
        and transaction_obj.status == Status.WAITING_VALIDATION
    ]
    transfer_transactions = Transaction.objects.filter(
        meta_data__transfer_dict__send_user=request.user.pk,
        status=Status.PENDING,
    )
    if request.method == 'POST':
        form = UserCodeForm(request.POST)
        submitted_secret_code = str(request.POST.get('secret_code', '')).strip()
        try:
            expected_secret_code = str(getattr(request.user.user_code, 'secret_code', '') or '').strip()
        except ObjectDoesNotExist:
            expected_secret_code = ''

        if not submitted_secret_code:
            messages.error(request, "Veuillez entrer votre code secret.")
            return redirect('notifications')

        if submitted_secret_code == expected_secret_code:
            if request.POST.get('plan'):
                try:
                    data = Transaction.objects.select_for_update().get(
                        order_id=request.POST.get('order_id'),
                        pk=int(request.POST.get('id')),
                        type=TansactionType.WITHDRAWAL,
                        status=Status.PENDING,
                    )
                    if str(data.meta_data.get('withdrawal_dict', {}).get('user')) != str(request.user.pk):
                        raise ValidationError("Cette demande de retrait ne vous appartient pas.")
                    withdrawal_dict = dict(data.meta_data.get('withdrawal_dict', {}))
                    plan = SavingPlans.objects.get(
                        pk=int(request.POST.get('plan')),
                        user=request.user,
                    )
                    sync_plan_balance(plan)

                    available_days = get_paid_days_for_plan(plan)

                    selected_days = parse_selected_days_from_request(request)
                    if not selected_days:
                        raise ValidationError("Veuillez choisir au moins un jour a retirer.")

                    available_map = {
                        int(item['day']): item['amount']
                        for item in available_days
                    }

                    invalid_days = [day for day in selected_days if day not in available_map]
                    if invalid_days:
                        raise ValidationError("Certains jours selectionnes ne sont pas disponibles.")

                    total_amount = sum(available_map[day] for day in selected_days)
                    withdrawal_dict.update({
                        'plan': plan.pk,
                        'plan_label': plan.plan_type or f"Plan {plan.pk}",
                        'selected_days': sorted(selected_days),
                        'amount': total_amount,
                        'stage': 'AGENT_CONFIRMATION',
                    })
                    updated_meta_data = dict(data.meta_data or {})
                    updated_meta_data['withdrawal_dict'] = withdrawal_dict
                    data.meta_data = updated_meta_data
                    data.status = Status.WAITING_VALIDATION
                    data.save(update_fields=['meta_data', 'status', 'updated_at'])
                    data.append_history(
                        "Jours selectionnes",
                        actor=request.user,
                        details=f"{len(selected_days)} jour(s) transmis a l'agent {withdrawal_dict.get('agent_label', '')}.",
                    )
                    send_transaction_chat_notifications(
                        data,
                        plan=plan,
                        actor_user=request.user,
                    )
                    messages.success(request, "Votre choix a ete envoye a l'agent pour validation.")
                    return redirect('notifications')
                except (
                    Transaction.DoesNotExist,
                    ValueError,
                    TypeError,
                    KeyError,
                    ValidationError,
                    User.DoesNotExist,
                    SavingPlans.DoesNotExist,
                    Pocket.DoesNotExist,
                    json.JSONDecodeError,
                ) as exc:
                    if isinstance(exc, ValidationError):
                        error_message = " ".join(str(message) for message in exc.messages)
                    else:
                        error_message = str(exc) if str(exc) else "Impossible d'envoyer cette demande a l'agent."
                    messages.error(request, error_message)
                    return redirect('notifications')

            try:
                data = transfer_transactions.get(
                    order_id=request.POST.get('order_id'),
                    pk=int(request.POST.get('id')),
                )
                data.status = Status.COMPLETE
                re_user = User.objects.get(pk=int(data.meta_data['transfer_dict']['receive_user']))
                send_user = User.objects.get(pk=int(data.meta_data['transfer_dict']['send_user']))
                plan = SavingPlans.objects.get(pk=int(data.meta_data['transfer_dict']['plan']))

                Transfer.objects.create(
                    plan=plan,
                    send_user=send_user,
                    receive_user=re_user,
                    amount=int(data.meta_data['transfer_dict']['amount']),
                )
                create_payroll_entries_for_event(
                    plan=plan,
                    event_type=PayrollEventType.TRANSFER,
                    base_amount=int(data.meta_data['transfer_dict']['amount']),
                    transaction_obj=data,
                    agent_user=request.user if getattr(getattr(request.user, 'profile', None), 'type', None) == 'AGENT' else None,
                    source_user=send_user,
                )
                data.append_history(
                    "Transfert valide",
                    actor=request.user,
                    details=f"Reception confirmee par {request.user.get_full_name() or request.user.email}.",
                    status=Status.COMPLETE,
                )
                send_transaction_chat_notifications(
                    data,
                    plan=plan,
                    actor_user=request.user,
                )
                messages.success(request, "Transaction validee avec succes.")
                return redirect('notifications')
            except Exception:
                messages.error(request, "Impossible de valider cette transaction.")
                return redirect('notifications')
        else:
            messages.error(request, "Code secret incorrect.")
            return redirect('notifications')
    else:
        form = UserCodeForm()
    return render(
        request,
        'user-account/notifications.html',
        {
            'withdrawal_transactions': withdrawal_transactions,
            'waiting_agent_withdrawal_transactions': waiting_agent_withdrawal_transactions,
            'transfer_transactions': transfer_transactions,
            'form': form,
        },
    )


@login_required
def agent_space_view(request):
    return render(request, 'agent/agent_space.html')


@login_required
def admin_space_view(request):
    transactions = Transaction.objects.order_by('-created_at')[:8]
    admin_context = {
        'total_users': User.objects.filter(profile__type=ProfileType.USER).count(),
        'total_agents': User.objects.filter(profile__type=ProfileType.AGENT).count(),
        'pending_agent_requests': Transaction.objects.filter(
            type=TansactionType.AGENT_REQUEST,
            status=Status.PENDING,
        ).count(),
        'pending_transactions': Transaction.objects.filter(
            status__in=[Status.PENDING, Status.WAITING_VALIDATION],
        ).count(),
        'total_savings_balance': SavingPlans.objects.aggregate(total=Sum('balance'))['total'] or 0,
        'total_account_balance': SavingAccount.objects.aggregate(total=Sum('amount'))['total'] or 0,
        'total_agent_fees': UserFee.objects.aggregate(total=Sum('amount'))['total'] or 0,
        'generated_payroll_amount': AgentPayroll.objects.aggregate(total=Sum('amount'))['total'] or 0,
        'recent_transactions': transactions,
    }
    return render(request, 'admins/admin_space.html', admin_context)


def _chat_contacts_for_user(user):
    contact_ids = set(
        ChatMessage.objects.filter(Q(sender=user) | Q(recipient=user))
        .values_list('sender_id', 'recipient_id')
    )
    flattened_ids = set()
    for sender_id, recipient_id in contact_ids:
        flattened_ids.add(sender_id)
        flattened_ids.add(recipient_id)
    flattened_ids.discard(user.id)

    contacts = User.objects.exclude(pk=user.pk).select_related('profile').order_by(
        'first_name', 'last_name', 'email'
    )
    if flattened_ids:
        prioritized = [contact for contact in contacts if contact.id in flattened_ids]
        remaining = [contact for contact in contacts if contact.id not in flattened_ids]
        contacts = prioritized + remaining
    else:
        contacts = list(contacts)

    unread_map = {
        item['sender_id']: item['count']
        for item in ChatMessage.objects.filter(recipient=user, is_read=False)
        .values('sender_id')
        .annotate(count=Count('id'))
    }
    for contact in contacts:
        contact.unread_count = unread_map.get(contact.id, 0) or 0
    return contacts


@login_required
def chat_view(request):
    contacts = _chat_contacts_for_user(request.user)
    selected_user = None
    selected_user_id = request.GET.get('user')
    if selected_user_id:
        selected_user = get_object_or_404(User, pk=selected_user_id)
    elif contacts:
        selected_user = contacts[0]

    messages_list = []
    if selected_user:
        messages_list = list(
            ChatMessage.objects.filter(
                Q(sender=request.user, recipient=selected_user)
                | Q(sender=selected_user, recipient=request.user)
            ).select_related('sender', 'recipient').order_by('created_at', 'pk')
        )
        ChatMessage.objects.filter(
            sender=selected_user,
            recipient=request.user,
            is_read=False,
        ).update(is_read=True)

    return render(
        request,
        'user-account/chat.html',
        {
            'contacts': contacts,
            'selected_user': selected_user,
            'messages_list': messages_list,
        },
    )


@login_required
def chat_messages_api(request, user_id):
    other_user = get_object_or_404(User, pk=user_id)
    messages_qs = ChatMessage.objects.filter(
        Q(sender=request.user, recipient=other_user)
        | Q(sender=other_user, recipient=request.user)
    ).select_related('sender', 'recipient').order_by('created_at', 'pk')

    ChatMessage.objects.filter(
        sender=other_user,
        recipient=request.user,
        is_read=False,
    ).update(is_read=True)

    return JsonResponse(
        {
            'messages': [
                {
                    'id': message.id,
                    'message': message.message,
                    'sender_id': message.sender_id,
                    'sender_name': message.sender.get_full_name() or message.sender.email,
                    'created_at': message.created_at.strftime('%Y-%m-%d %H:%M:%S'),
                    'mine': message.sender_id == request.user.id,
                }
                for message in messages_qs
            ]
        }
    )


@login_required
def chat_send_api(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)

    recipient_id = request.POST.get('recipient_id')
    message = (request.POST.get('message') or '').strip()
    if not recipient_id or not message:
        return JsonResponse({'error': 'Recipient and message are required.'}, status=400)

    recipient = get_object_or_404(User, pk=recipient_id)
    chat_message = ChatMessage.objects.create(
        sender=request.user,
        recipient=recipient,
        message=message,
    )
    return JsonResponse(
        {
            'id': chat_message.id,
            'message': chat_message.message,
            'created_at': chat_message.created_at.strftime('%Y-%m-%d %H:%M:%S'),
        }
    )


@login_required
def site_documents_view(request):
    site_settings = SiteSettings.get_solo()
    base_template = 'base.html' if getattr(request, 'user', None) and request.user.is_authenticated else 'home/base.html'
    return render(
        request,
        'home/documents.html',
        {
            'site_settings': site_settings,
            'base_template': base_template,
        },
    )


@login_required
def subscriptions_view(request):
    plans = [
        {
            "name": "Mensuel",
            "price": 20,
            "period": "1 mois",
            "duration": "30 jours",
            "highlight": False,
            "features": [
                "Acces aux services essentiels",
                "Suivi du compte et des transactions",
                "Support standard",
            ],
        },
        {
            "name": "Trimestriel",
            "price": 50,
            "period": "3 mois",
            "duration": "90 jours",
            "highlight": True,
            "features": [
                "Economisez 10 USD par rapport au mensuel",
                "Acces complet aux services TF",
                "Support prioritaire",
            ],
        },
        {
            "name": "Annuel",
            "price": 200,
            "period": "1 an",
            "duration": "365 jours",
            "highlight": False,
            "features": [
                "Meilleur tarif sur l'annee",
                "Acces complet aux services TF",
                "Accompagnement prioritaire",
            ],
        },
    ]
    return render(request, "user-account/subscriptions.html", {"subscription_plans": plans})
