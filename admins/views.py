from django.shortcuts import render,redirect
from django.contrib.auth import get_user_model
from django.db.models import Q
from datetime import datetime
from savings.models import TansactionType, Status
from agent.models import Status as AgentStatus
import json
from django.contrib.auth.decorators import login_required
from accounts.models import ProfileType
User = get_user_model()
from savings.models import (
    Pocket,
    Transaction,
    TansactionType,
)
from savings.forms import PocketForm

from accounts.models import ProfileType, Profile


# Create your views here.
@login_required
def pocket_list(request):
    pockets = Pocket.objects.select_related("agent", "admin_user")
    return render(request, "admins/list_pocket.html", {"pockets": pockets})


@login_required
def agent_list(request):
    agents = User.objects.filter(profile__type=ProfileType.AGENT)
    return render(request, "admins/list_agent.html", {"agents": agents})


@login_required
def user_list(request):
    users = User.objects.filter(profile__type=ProfileType.USER)
    return render(request, "admins/list_user.html", {"users": users})


# Pocket Views
@login_required
def transaction_list(request):
    transactions = Transaction.objects.select_related("user").order_by("-created_at")

    # Get filter parameters
    transaction_type = request.GET.get("transaction_type")
    profile_type = request.GET.get("profile_type")
    start_date = request.GET.get("start_date")
    end_date = request.GET.get("end_date")

    # Apply filters
    if transaction_type:
        transactions = transactions.filter(type=transaction_type)

    if profile_type:
        transactions = transactions.filter(user__profile__type=profile_type)

    if start_date:
        try:
            start_date = datetime.strptime(start_date, "%Y-%m-%d").date()
            transactions = transactions.filter(created_at__gte=start_date)
        except ValueError:
            pass

    if end_date:
        try:
            end_date = datetime.strptime(end_date, "%Y-%m-%d").date()
            transactions = transactions.filter(created_at__lte=end_date)
        except ValueError:
            pass

    context = {
        "transactions": transactions,
        "transaction_types": TansactionType.choices,
        "profile_types": [("USER", "Utilisateur"), ("AGENT", "Agent")],
    }

    return render(request, "admins/list_transaction.html", context)

@login_required
def report_list(request):
    reports = Transaction.objects.select_related("user").order_by("-created_at")
    return render(request, "admins/report_list.html", {"reports": reports})

@login_required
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
                return render(request, "create_pocket.html", {"agents": agents})

    agents=Profile.objects.filter(type=ProfileType.AGENT).exclude(
        user__user_pocket__isnull=False
    ).select_related("user")

    return render(request, "admins/create_pocket.html", {"agents": agents})

@login_required
def fund_pocket(request):
    if request.method == "POST":
        agent_id = request.POST.get("agent_pocket")
        amount = request.POST.get("amount")

        if agent_id and amount:
        
            try:

                agent_profile = Profile.objects.get(
                    user=agent_id
                )
                p = Pocket.objects.get(
                    admin_user=request.user, agent=agent_profile.user
                )
                p.amount += float(amount)
                p.save()
                return redirect("pocket_list")
            except Profile.DoesNotExist:
                pockets=Pocket.objects.all()
                return render(request, "admins/fund_pocket.html", {"pockets": pockets})

    pockets=Pocket.objects.all()

    return render(request, "admins/fund_pocket.html", {"pockets": pockets})

@login_required
def notifications_view(request):
    agent_requests = Transaction.objects.filter(status=Status.PENDING)
    if request.method == 'POST':
        if request.user.profile.type == "SUPERADMIN":
            try:
                transaction = Transaction.objects.get(pk=request.POST.get('transaction_id'))
                user = User.objects.get(pk=transaction.meta_data['agent_info_dict']['user'])
                user.profile.type =ProfileType.AGENT
                user.agent_info.status = AgentStatus.COMPLETE
                user.agent_info.save()
                user.profile.save()
                transaction.status = Status.COMPLETE
                transaction.save()
            except:
                print("no")

            print(request.POST.get('transaction_id'))
    return render(request,'admins/notifications.html',{'agent_requests':agent_requests})
