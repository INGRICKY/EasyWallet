from django.shortcuts import render
from savings.models import SavingPlans, Deposit
from admins.models import HomeBanner

from django.contrib.auth.decorators import login_required
from savings.views import sync_plan_activation, sync_plan_balance

# Create your views here.

@login_required
def home(request):
    my_regular_plans = SavingPlans.objects.filter(user=request.user.pk,savings_type='regular')
    my_irregular_plans = SavingPlans.objects.filter(user=request.user.pk,savings_type='irregular')
    for p in my_regular_plans:
        sync_plan_balance(p)
        sync_plan_activation(p)

    for p in my_irregular_plans:
        sync_plan_balance(p)
        sync_plan_activation(p)

    return render(request,'user-account/index.html',{'my_irregular_plans':my_irregular_plans,'my_regular_plans':my_regular_plans})

# this for welcome page
def welcome_page(request):
    banners = HomeBanner.objects.filter(is_active=True).order_by('order', '-created_at')
    return render(request, 'home/home.html', {
        'banners': banners,
    })
