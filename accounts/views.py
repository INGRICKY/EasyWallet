from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from .models import User
from .forms import CustomSignupForm, CustomUserChangeForm,CustomUserCreationForm, UserCodeForm
from savings.models import Transaction, SavingPlans, Status


def profile(request):
    return render(request,'user-account/profile.html')

@login_required
def transactions_view(request):
    plan = SavingPlans.objects.filter(user=request.user.pk)
    plan_list = [el.pk for el in plan ]
    deposit_transactions = Transaction.objects.filter(meta_data__deposit_dict__plan__in=plan_list,status=Status.COMPLETE)
    withdrawal_transactions = Transaction.objects.filter(meta_data__withdrawal_dict__user=request.user.pk,status=Status.COMPLETE)
    transfer_transactions = Transaction.objects.filter(meta_data__transfer_dict__send_user=request.user.pk,status=Status.COMPLETE)
    return render(request,'user-account/transactions.html',{'deposit_transactions':deposit_transactions,'withdrawal_transactions':withdrawal_transactions,'transfer_transactions':transfer_transactions})

@login_required
def notifications_view(request):
    
    withdrawal_transactions = Transaction.objects.filter(meta_data__withdrawal_dict__user=request.user.pk,status=Status.PENDING)
    transfer_transactions = Transaction.objects.filter(meta_data__transfer_dict__send_user=request.user.pk,status=Status.PENDING)
    if request.method == 'POST':
        form = UserCodeForm(request.POST)
        if form.is_valid():
            form.save()
    else:
        form = UserCodeForm()
    return render(request,'user-account/notifications.html',{'withdrawal_transactions':withdrawal_transactions,'transfer_transactions':transfer_transactions,'form':form})

def agent_space_view(request):
    return render(request,'agent/agent_space.html')