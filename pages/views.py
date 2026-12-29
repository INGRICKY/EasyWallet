from django.db.models import Q
from django.shortcuts import render
from savings.models import SavingPlans, Deposit, Transaction
from admins.models import HomeBanner
from enterprises.models import Enterprise

from django.contrib.auth.decorators import login_required
from savings.views import sync_plan_activation, sync_plan_balance

# Create your views here.

@login_required
def home(request):
    my_regular_plans = SavingPlans.objects.filter(user=request.user.pk,savings_type='regular').prefetch_related("deposits")
    my_irregular_plans = SavingPlans.objects.filter(user=request.user.pk,savings_type='irregular').prefetch_related("deposits")
    for p in my_regular_plans:
        sync_plan_balance(p)
        sync_plan_activation(p)

    for p in my_irregular_plans:
        sync_plan_balance(p)
        sync_plan_activation(p)

    all_plans = list(my_regular_plans) + list(my_irregular_plans)
    total_regular_balance = sum(float(plan.balance or 0) for plan in my_regular_plans)
    total_irregular_balance = sum(float(plan.balance or 0) for plan in my_irregular_plans)
    active_plans_count = sum(1 for plan in all_plans if plan.is_active)
    recent_transactions = Transaction.objects.filter(
        Q(user=request.user) | Q(sender=request.user) | Q(recipient=request.user)
    ).distinct().order_by("-created_at", "-pk")[:5]

    return render(
        request,
        'user-account/index.html',
        {
            'my_irregular_plans': my_irregular_plans,
            'my_regular_plans': my_regular_plans,
            'all_plans': all_plans,
            'total_regular_balance': total_regular_balance,
            'total_irregular_balance': total_irregular_balance,
            'active_plans_count': active_plans_count,
            'plans_count': len(all_plans),
            'recent_transactions': recent_transactions,
        },
    )

# this for welcome page
def welcome_page(request):
    enterprise = getattr(request, "enterprise", None) or Enterprise.get_default()
    banners = HomeBanner.objects.filter(enterprise=enterprise, is_active=True).order_by('order', '-created_at')
    return render(request, 'home/home.html', {
        'banners': banners,
    })
