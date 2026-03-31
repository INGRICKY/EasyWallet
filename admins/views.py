from functools import wraps
from datetime import datetime

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Prefetch, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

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
    credit_agent_pocket,
)
from savings.forms import PocketForm, PlanConfigurationForm
from .forms import AccessControlForm, HomeBannerForm, RoleAssignmentForm, SiteSettingsForm
from .models import HomeBanner, SiteSettings

from accounts.models import ProfileType, Profile


ADMIN_PANEL_ROLES = {ProfileType.ADMIN, ProfileType.SUPERADMIN}


def _credit_payroll_to_agent(payroll, actor_user=None):
    if payroll is None or payroll.credited_to_agent or float(payroll.amount or 0) <= 0:
        return payroll

    credit_agent_pocket(
        payroll.agent,
        payroll.amount,
        admin_user=actor_user or payroll.admin_user,
    )
    payroll.credited_to_agent = True
    payroll.save(update_fields=["credited_to_agent", "updated_at"])
    return payroll


def admin_panel_required(view_func):
    """Reserve les ecrans d'administration aux profils admin et superadmin."""

    @wraps(view_func)
    @login_required
    def _wrapped_view(request, *args, **kwargs):
        profile_type = getattr(getattr(request.user, "profile", None), "type", None)
        if profile_type not in ADMIN_PANEL_ROLES:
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


def _sync_role_permissions(user, profile_type):
    """Synchronise les drapeaux Django avec le role metier selectionne."""
    user.is_staff = profile_type in {ProfileType.ADMIN, ProfileType.SUPERADMIN}
    user.is_superuser = profile_type == ProfileType.SUPERADMIN
    user.save(update_fields=["is_staff", "is_superuser"])

    if profile_type in {ProfileType.ADMIN, ProfileType.SUPERADMIN}:
        PocketAdmin.objects.get_or_create(user=user, defaults={"amount": 0})

    if profile_type == ProfileType.AGENT:
        agent_info, _ = AgentInfo.objects.get_or_create(user=user)
        if agent_info.status != AgentStatus.COMPLETE:
            agent_info.status = AgentStatus.COMPLETE
            agent_info.save(update_fields=["status"])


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
                    profile.save()
            except User.DoesNotExist:
                pass
        elif payroll_agent_id:
            agent = User.objects.filter(pk=payroll_agent_id).first()
            if agent is not None:
                pending_entries = PayrollEntry.objects.filter(
                    user=agent,
                    role=PayrollRole.AGENT,
                    payroll__isnull=True,
                ).select_related("plan", "transaction").order_by("created_at", "pk")
                entries_count = pending_entries.count()
                total_amount = sum(entry.payroll_amount for entry in pending_entries)
                if entries_count:
                    payroll = AgentPayroll.objects.create(
                        agent=agent,
                        admin_user=request.user,
                        activation_count=entries_count,
                        amount=total_amount,
                        source_meta={
                            "payroll_entry_ids": list(pending_entries.values_list("id", flat=True)),
                            "generated_at": datetime.now().isoformat(),
                        },
                    )
                    pending_entries.update(payroll=payroll)
                    _credit_payroll_to_agent(payroll, actor_user=request.user)
                    transaction_obj = Transaction.objects.create(
                        user=agent,
                        sender=request.user,
                        recipient=agent,
                        type=TansactionType.PAYROLL,
                        status=Status.COMPLETE,
                        meta_data={
                            "payroll_dict": {
                                "payroll_id": payroll.pk,
                                "entries_count": payroll.activation_count,
                                "amount": payroll.amount,
                                "admin_user": request.user.pk,
                            }
                        },
                    )
                    transaction_obj.append_history(
                        "Payroll genere",
                        actor=request.user,
                        details=f"Payroll de {payroll.amount} SUC genere pour {agent.get_full_name() or agent.email}.",
                    )
                    messages.success(request, f"Payroll genere pour {agent.get_full_name() or agent.email}.")
                else:
                    messages.info(request, "Aucune ligne de payroll en attente pour cet agent.")
            return redirect("agent_list")
        elif mark_paid_payroll_id:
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
        Q(profile__type=ProfileType.AGENT) | Q(agent_info__isnull=False)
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
    ).annotate(
        activated_books_count=Count("agent_fee", distinct=True)
    ).distinct()
    for agent in agents:
        Profile.objects.get_or_create(
            user=agent,
            defaults={"type": ProfileType.USER},
        )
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

    return render(request, "admins/list_agent.html", {"agents": filtered_agents})


@admin_panel_required
def user_list(request):
    users = User.objects.select_related("profile").all().order_by("first_name", "last_name", "email")
    return render(request, "admins/list_user.html", {"users": users})


@admin_panel_required
def user_detail(request, user_id):
    """Affiche le profil complet d'un utilisateur et ses statistiques globales."""
    selected_user = get_object_or_404(
        User.objects.select_related("profile", "account", "agent_info"),
        pk=user_id,
    )
    plans = SavingPlans.objects.filter(user=selected_user).order_by("-created_at")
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
        "plans_count": plans.count(),
        "active_plans_count": plans.filter(is_active=True).count(),
        "completed_plans_count": plans.filter(is_end=True).count(),
        "savings_balance": plans.aggregate(total=Sum("balance"))["total"] or 0,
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
            "plans": plans[:8],
            "recent_transactions": related_transactions[:12],
            "stats": stats,
            "agent_pocket": Pocket.objects.filter(agent=selected_user).first(),
            "admin_pocket": PocketAdmin.objects.filter(user=selected_user).first(),
        },
    )


# Pocket Views
@admin_panel_required
def transaction_list(request):
    transactions = Transaction.objects.select_related("user", "sender", "recipient").order_by("-created_at")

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
    transactions = Transaction.objects.select_related("user", "user__profile", "sender", "recipient").order_by("-created_at", "-pk")
    transaction_type = request.GET.get("transaction_type")
    status = request.GET.get("status")
    profile_type = request.GET.get("profile_type")
    user_id = request.GET.get("user_id")
    sender_id = request.GET.get("sender_id")
    recipient_id = request.GET.get("recipient_id")
    start_date = _parse_report_date(request.GET.get("start_date"))
    end_date = _parse_report_date(request.GET.get("end_date"))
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

    deposits = Deposit.objects.select_related("plan")
    summaries = {
        "plan_balance": SavingPlans.objects.aggregate(total=Sum("balance"))["total"] or 0,
        "wallet_balance": SavingAccount.objects.aggregate(total=Sum("amount"))["total"] or 0,
        "admin_pocket_balance": PocketAdmin.objects.aggregate(total=Sum("amount"))["total"] or 0,
        "agent_pocket_balance": Pocket.objects.aggregate(total=Sum("amount"))["total"] or 0,
        "deposit_volume": round(sum(_get_effective_deposit_amount(item) for item in deposits), 2),
        "withdrawal_volume": Withdrawal.objects.aggregate(total=Sum("amount"))["total"] or 0,
        "transfer_volume": Transfer.objects.aggregate(total=Sum("amount"))["total"] or 0,
        "fees_collected": UserFee.objects.aggregate(total=Sum("amount"))["total"] or 0,
        "payroll_generated": AgentPayroll.objects.aggregate(total=Sum("amount"))["total"] or 0,
        "filtered_transactions_count": transactions.count(),
        "filtered_transactions_amount": round(sum(_extract_transaction_amount(item) for item in transactions), 2),
    }

    return render(
        request,
        "admins/report_list.html",
        {
            "reports": transactions[:200],
            "summaries": summaries,
            "transaction_types": TansactionType.choices,
            "statuses": Status.choices,
            "profile_types": ProfileType.choices,
            "users": User.objects.select_related("profile").all().order_by("first_name", "last_name", "email"),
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
    if request.method == "POST":
        agent_id = request.POST.get("agent_pocket")
        amount = request.POST.get("amount")

        if agent_id and amount:
            try:
                agent_profile = Profile.objects.get(
                    user__id=agent_id, type=ProfileType.AGENT
                )
                amount_value = float(amount)
                if amount_value <= 0:
                    raise ValueError

                pocket, _ = Pocket.objects.get_or_create(
                    agent=agent_profile.user,
                    defaults={"admin_user": request.user, "amount": 0},
                )
                pocket.amount += amount_value
                pocket.save(update_fields=["amount"])
                return redirect("pocket_list")
            except (Profile.DoesNotExist, ValueError, TypeError):
                pockets = Pocket.objects.select_related("agent", "admin_user").all()
                return render(request, "admins/fund_pocket.html", {"pockets": pockets})

    pockets = Pocket.objects.select_related("agent", "admin_user").all()

    return render(request, "admins/fund_pocket.html", {"pockets": pockets})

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
                    "Demande agent approuvee",
                    actor=request.user,
                    details=f"Le compte de {user.get_full_name() or user.email} a ete active comme agent.",
                    status=Status.COMPLETE,
                )
            except (Transaction.DoesNotExist, User.DoesNotExist, KeyError, AttributeError):
                messages.error(request, "Impossible d'approuver cette demande agent.")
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
                suc_to_gourde_rate=saved_plan.suc_to_gourde_rate,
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
