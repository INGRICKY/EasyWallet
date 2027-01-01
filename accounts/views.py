from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from datetime import datetime
from collections.abc import Mapping
from enum import Enum
import json

from savings.models import (
    AgentPayroll,
    Deposit,
    Pocket,
    PayrollEntry,
    PayrollRole,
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
from enterprises.models import Enterprise, EnterpriseSettings

from .forms import PasswordChangeForm, UserCodeForm, UserPreferenceForm, UserUpdateForm
from .models import ChatMessage, Profile, ProfileType, User


@login_required
def profile(request):
    user = request.user
    profile_obj, _ = Profile.objects.get_or_create(
        user=user,
        defaults={"type": ProfileType.USER},
    )
    # Never expose the stored transaction PIN (hashed or legacy).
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
            user_code = request.user.user_code
        except ObjectDoesNotExist:
            user_code = None

        if not submitted_secret_code:
            messages.error(request, "Veuillez entrer votre code secret.")
            return redirect('notifications')

        if user_code is not None and user_code.check_secret_code(submitted_secret_code):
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
    today = timezone.localdate()
    week_start = today - timezone.timedelta(days=today.weekday())
    # Group read-only aggregates on each table into a single query. The date
    # filters, counts, sums, role filter and existing gain arithmetic are
    # intentionally identical to the previous dashboard implementation.
    user_counts = User.objects.aggregate(
        clients=Count("pk", filter=Q(profile__type=ProfileType.USER)),
        agents=Count("pk", filter=Q(profile__type=ProfileType.AGENT)),
    )
    plans = SavingPlans.objects.aggregate(
        total=Count("pk"),
        active=Count("pk", filter=Q(is_active=True)),
        regular=Count("pk", filter=Q(savings_type="regular")),
        irregular=Count("pk", filter=Q(savings_type="irregular")),
        balance=Sum("balance"),
    )
    book_fees = UserFee.objects.aggregate(
        today=Sum("amount", filter=Q(created_at__date=today)),
        week=Sum("amount", filter=Q(created_at__date__gte=week_start)),
        total=Sum("amount"),
    )
    admin_commissions = PayrollEntry.objects.filter(role=PayrollRole.ADMIN).aggregate(
        today=Sum("payroll_amount", filter=Q(created_at__date=today)),
        week=Sum("payroll_amount", filter=Q(created_at__date__gte=week_start)),
    )
    pending = Transaction.objects.filter(
        status__in=[Status.PENDING, Status.WAITING_VALIDATION]
    ).aggregate(
        agent_requests=Count("pk", filter=Q(type=TansactionType.AGENT_REQUEST, status=Status.PENDING)),
        total=Count("pk"),
    )
    today_book_fees = book_fees["today"] or 0
    today_admin_commissions = admin_commissions["today"] or 0
    week_book_fees = book_fees["week"] or 0
    week_admin_commissions = admin_commissions["week"] or 0
    admin_context = {
        'total_users': user_counts["clients"],
        'total_agents': user_counts["agents"],
        'total_saving_plans': plans["total"],
        'active_saving_plans': plans["active"],
        'regular_saving_plans': plans["regular"],
        'irregular_saving_plans': plans["irregular"],
        'today_admin_gain': today_book_fees + today_admin_commissions,
        'week_admin_gain': week_book_fees + week_admin_commissions,
        'pending_agent_requests': pending["agent_requests"],
        'pending_transactions': pending["total"],
        'total_savings_balance': plans["balance"] or 0,
        'total_account_balance': SavingAccount.objects.aggregate(total=Sum('amount'))['total'] or 0,
        'total_agent_fees': book_fees["total"] or 0,
        'generated_payroll_amount': AgentPayroll.objects.aggregate(total=Sum('amount'))['total'] or 0,
        'recent_transactions': transactions,
    }
    return render(request, 'admins/admin_space.html', admin_context)


def _is_chat_admin(user):
    profile_type = getattr(getattr(user, "profile", None), "type", None)
    return bool(user.is_superuser or profile_type in {ProfileType.ADMIN, ProfileType.SUPERADMIN})


def _can_chat_with(sender, recipient):
    if not sender or not recipient or sender.pk == recipient.pk:
        return False
    return _is_chat_admin(sender) or _is_chat_admin(recipient)


def _chat_contact_queryset_for_user(user):
    contacts = User.objects.exclude(pk=user.pk).select_related("profile")
    if _is_chat_admin(user):
        return contacts.order_by("first_name", "last_name", "email")
    return contacts.filter(
        Q(is_superuser=True) | Q(profile__type__in=[ProfileType.ADMIN, ProfileType.SUPERADMIN])
    ).order_by("first_name", "last_name", "email")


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

    contacts = list(_chat_contact_queryset_for_user(user))
    if flattened_ids:
        prioritized = [contact for contact in contacts if contact.id in flattened_ids]
        remaining = [contact for contact in contacts if contact.id not in flattened_ids]
        contacts = prioritized + remaining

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
        selected_candidate = get_object_or_404(User, pk=selected_user_id)
        if _can_chat_with(request.user, selected_candidate):
            selected_user = selected_candidate
    elif contacts:
        selected_user = contacts[0]

    if not selected_user and contacts:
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
    if not _can_chat_with(request.user, other_user):
        return JsonResponse({'error': 'Conversation non autorisee.'}, status=403)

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
    if not _can_chat_with(request.user, recipient):
        return JsonResponse({'error': 'Vous pouvez ecrire uniquement a un admin.'}, status=403)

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
    enterprise = getattr(request, "enterprise", None)
    if enterprise is None:
        raise PermissionDenied("Ou bezwen yon membership antrepriz aktif pou gade dokiman sa yo.")
    site_settings = EnterpriseSettings.for_enterprise(enterprise)
    base_template = 'base.html' if getattr(request, 'user', None) and request.user.is_authenticated else 'home/base.html'
    return render(
        request,
        'home/documents.html',
        {
            'site_settings': site_settings,
            'base_template': base_template,
            'profile_type': getattr(getattr(request.user, 'profile', None), 'type', None),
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

# --- Biométrie WebAuthn (empreinte/Face ID/Windows Hello) ---
# Le navigateur/OS garde la donnée biométrique. EasyWallet ne stocke que la clé publique.
import base64
import json
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.conf import settings
from fido2.server import Fido2Server
from fido2 import cbor
from fido2.webauthn import PublicKeyCredentialRpEntity
from .models import BiometricCredential


def _b64u(data):
    if isinstance(data, str):
        return data
    if isinstance(data, memoryview):
        data = data.tobytes()
    return base64.urlsafe_b64encode(bytes(data)).rstrip(b'=').decode('ascii')


def _unb64u(value):
    value = value.encode('ascii') if isinstance(value, str) else value
    return base64.urlsafe_b64decode(value + b'=' * (-len(value) % 4))


def _webauthn_json_value(value):
    """Convert python-fido2 mappings to plain JSON values.

    python-fido2 2.x exposes WebAuthn dataclasses as Mapping objects whose
    JSON keys are camelCase.  Keeping the conversion here avoids coupling the
    browser code to the exact Mapping implementation/version.
    """
    if isinstance(value, memoryview):
        value = value.tobytes()
    if isinstance(value, (bytes, bytearray)):
        return _b64u(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Mapping):
        return {str(k): _webauthn_json_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_webauthn_json_value(v) for v in value]
    return value


def _webauthn_creation_options_json(options):
    """Return a stable browser-facing {publicKey: ...} envelope.

    Accepts both the standardized python-fido2 2.x shape and older/snake-case
    variants so a dependency mismatch cannot silently produce an undefined
    ``publicKey`` in JavaScript.
    """
    data = _webauthn_json_value(options)
    if not isinstance(data, dict):
        raise ValueError('Options WebAuthn invalides renvoyees par le serveur.')

    public_key = data.get('publicKey') or data.get('public_key')
    if public_key is None and 'challenge' in data:
        public_key = data
    public_key = _webauthn_json_value(public_key)
    if not isinstance(public_key, dict):
        raise ValueError('Options WebAuthn sans bloc publicKey.')

    # Compatibility aliases for older/custom serializers.
    aliases = {
        'pub_key_cred_params': 'pubKeyCredParams',
        'exclude_credentials': 'excludeCredentials',
        'authenticator_selection': 'authenticatorSelection',
        'attestation_formats': 'attestationFormats',
    }
    for old, new in aliases.items():
        if old in public_key and new not in public_key:
            public_key[new] = public_key.pop(old)

    user = public_key.get('user')
    if isinstance(user, dict) and 'display_name' in user and 'displayName' not in user:
        user['displayName'] = user.pop('display_name')

    auth_selection = public_key.get('authenticatorSelection')
    if isinstance(auth_selection, dict):
        for old, new in {
            'authenticator_attachment': 'authenticatorAttachment',
            'resident_key': 'residentKey',
            'user_verification': 'userVerification',
            'require_resident_key': 'requireResidentKey',
        }.items():
            if old in auth_selection and new not in auth_selection:
                auth_selection[new] = auth_selection.pop(old)

    if not public_key.get('challenge'):
        raise ValueError('Challenge WebAuthn absent.')
    if not isinstance(public_key.get('user'), dict) or not public_key['user'].get('id'):
        raise ValueError('Identifiant utilisateur WebAuthn absent.')
    if not public_key.get('pubKeyCredParams'):
        raise ValueError('Algorithmes WebAuthn absents.')

    return {'publicKey': public_key}


def _webauthn_server(request):
    from urllib.parse import urlsplit
    from fido2.rpid import verify_rp_id

    origin = f"{request.scheme}://{request.get_host()}"
    host = urlsplit(origin).hostname
    rp_id = getattr(settings, 'WEBAUTHN_RP_ID', None) or host
    rp_name = getattr(settings, 'WEBAUTHN_RP_NAME', 'EasyWallet')
    if not host or not verify_rp_id(rp_id, origin):
        raise ValueError(
            "Origine WebAuthn non valide. Utilisez HTTPS sur le réseau ou "
            "http://localhost sur ce PC et vérifiez le domaine WebAuthn configuré."
        )
    return Fido2Server(PublicKeyCredentialRpEntity(id=rp_id, name=rp_name))


def _store_biometric_credential(user, auth_data, name):
    """Persist a verified credential without ever transferring it between users."""
    from .models import AccountSignatory

    credential = auth_data.credential_data
    if credential is None:
        raise ValueError("Identifiant WebAuthn absent.")
    credential_id = bytes(credential.credential_id)
    public_key = cbor.encode(dict(credential.public_key))
    if AccountSignatory.objects.filter(biometric_credential_id=credential_id).exists():
        raise ValueError("Cet authentificateur est déjà associé à un signataire.")
    stored, _ = BiometricCredential.objects.get_or_create(
        credential_id=credential_id,
        defaults={
            'user': user, 'public_key': public_key, 'sign_count': auth_data.counter or 0,
            'name': str(name or 'Appareil WebAuthn')[:100],
        },
    )
    if stored.user_id != user.pk or bytes(stored.public_key) != public_key:
        raise ValueError("Identifiant WebAuthn déjà associé à un autre dossier.")
    return stored


@login_required
def biometric_settings(request):
    return render(request, 'user-account/biometric.html', {
        'credentials': request.user.biometric_credentials.all().order_by('-created_at')
    })


@login_required
@require_POST
def biometric_register_begin(request):
    try:
        server = _webauthn_server(request)
        existing = [{'type': 'public-key', 'id': bytes(c.credential_id)} for c in request.user.biometric_credentials.all()]
        options, state = server.register_begin(
            {'id': str(request.user.pk).encode(), 'name': request.user.email,
             'displayName': request.user.get_full_name() or request.user.email},
            credentials=existing,
            user_verification='required',
        )
        public = _webauthn_creation_options_json(options)
        request.session['webauthn_register_state'] = state
        return JsonResponse({'ok': True, 'options': public})
    except (ValueError, TypeError, KeyError) as exc:
        return JsonResponse({'ok': False, 'error': str(exc) or 'Préparation WebAuthn impossible.'}, status=400)


@login_required
@require_POST
def biometric_register_complete(request):
    state = request.session.pop('webauthn_register_state', None)
    if not state:
        return JsonResponse({'ok': False, 'error': 'Session biométrique expirée.'}, status=400)
    try:
        server = _webauthn_server(request)
        payload = json.loads(request.body.decode())
        if not isinstance(payload, dict):
            raise ValueError("Réponse WebAuthn invalide.")
        auth_data = server.register_complete(state, payload)
        _store_biometric_credential(request.user, auth_data, payload.get('device_name'))
        return JsonResponse({'ok': True})
    except (ValueError, TypeError, KeyError) as exc:
        return JsonResponse({'ok': False, 'error': str(exc) or 'Enregistrement WebAuthn impossible.'}, status=400)

@login_required
@require_POST
def biometric_delete(request, credential_id):
    request.user.biometric_credentials.filter(pk=credential_id).delete()
    return JsonResponse({'ok': True})
