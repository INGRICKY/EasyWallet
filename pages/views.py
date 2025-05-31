from django.shortcuts import render
from savings.models import SavingPlans, Deposit

from django.contrib.auth.decorators import login_required

# Create your views here.

@login_required
def home(request):
    my_regular_plans = SavingPlans.objects.filter(user=request.user.pk,savings_type='regular')
    my_irregular_plans = SavingPlans.objects.filter(user=request.user.pk,savings_type='irregular')
    depots = None
    total_regular = 0
    total_irregular = 0
    for p in my_regular_plans:
        depots = Deposit.objects.filter(plan=p.pk)
        for d in depots:
            total_regular+= d.amount

    for p in my_irregular_plans:
        depots = Deposit.objects.filter(plan=p.pk)
        for d in depots:
            total_irregular+= d.amount

    return render(request,'user-account/index.html',{'my_irregular_plans':my_irregular_plans,'my_regular_plans':my_regular_plans,'total_regular':total_regular,'total_irregular':total_irregular})

# this for welcome page
def welcome_page(request):

    return render(request,'home/home.html')