from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from django.contrib.auth import get_user_model
import json
User = get_user_model()
from django.db import transaction
from .models import (
    PocketAdmin, Pocket, SavingPlans, Deposit, 
    Withdrawal, Transfer,Transaction, TansactionType, Status,SavingAccount, UserFee
)
from .forms import (
    PocketAdminForm, PocketForm, SavingPlansForm,
    DepositForm, WithdrawalForm, TransferForm
)
from accounts.models import ProfileType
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
    plans = SavingPlans.objects.all()
    return render(request, 'saving_plans/list.html', {'plans': plans})

@login_required
def saving_plans_create(request):
    if request.method == 'POST':
        form = SavingPlansForm(request.POST)
        if form.is_valid():
            valid_form = form.save(commit=False)
            valid_form.user = request.user
            valid_form.save()
            SavingAccount.objects.get_or_create(user=request.user)
            return redirect('home')
    else:
        form = SavingPlansForm()
    return render(request, 'user-account/saving_plans.html', {'form': form})

@login_required
def saving_plans_update(request, pk):
    plan = get_object_or_404(SavingPlans, pk=pk)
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
    plan = get_object_or_404(SavingPlans, pk=pk)
    if request.method == 'POST':
        plan.delete()
        return redirect('saving_plans_list')
    return render(request, 'saving_plans/confirm_delete.html', {'object': plan})

# Deposit Views
@login_required
def deposit_list(request):
    deposits = Deposit.objects.all()
    return render(request, 'deposit/list.html', {'deposits': deposits})

@login_required
@transaction.atomic 
def deposit_create(request):
    if request.method == 'POST':
        form = DepositForm(request.POST,current_user=request.user)
       
        if form.is_valid():
            valid_form = form.save(commit=False)
            
            plan = SavingPlans.objects.get(pk=valid_form.plan.pk)
            if request.POST.get('fees'):
                UserFee.objects.create(agent=request.user,plan=plan,amount=float(request.POST.get('fees')))
            pocket = Pocket.objects.get(agent=request.user)
            valid_form.pocket = pocket
            deposit_dict= Deposit.to_dict(valid_form)

            data={
                'deposit_dict':deposit_dict,
            }
            valid_form.save()
            Transaction.objects.create(user=request.user,meta_data=data,type=TansactionType.DEPOSIT, status=Status.COMPLETE)

            return redirect('agent_transactions')
    else:
        form = DepositForm(current_user=request.user)
    return render(request, 'agent/deposit.html', {'form': form})

@login_required
def deposit_update(request, pk):
    deposit = get_object_or_404(Deposit, pk=pk)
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
    deposit = get_object_or_404(Deposit, pk=pk)
    if request.method == 'POST':
        deposit.delete()
        return redirect('deposit_list')
    return render(request, 'deposit/confirm_delete.html', {'object': deposit})

# Withdrawal Views
@login_required
def withdrawal_list(request):
    withdrawals = Withdrawal.objects.all()
    return render(request, 'withdrawal/list.html', {'withdrawals': withdrawals})

@login_required
@transaction.atomic 
def withdrawal_create(request):
    print("yes")
    if request.method == 'POST':
        form = WithdrawalForm(request.POST,current_user=request.user)
        print(form.errors)
        if form.is_valid():
            valid_form = form.save(commit=False)
            pocket = Pocket.objects.get(agent=request.user)
            valid_form.pocket = pocket
            valid_form.agent = request.user
            withdrawal_dict= Withdrawal.to_dict(valid_form)
            data={
                'withdrawal_dict':withdrawal_dict,
            }
            Transaction.objects.create(user=request.user,meta_data=data,type=TansactionType.WITHDRAWAL)
            return redirect('agent_transactions')
    else:
        form = WithdrawalForm(current_user=request.user)
    return render(request, 'agent/withdrawal.html', {'form': form})

@login_required
def withdrawal_update(request, pk):
    withdrawal = get_object_or_404(Withdrawal, pk=pk)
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
    withdrawal = get_object_or_404(Withdrawal, pk=pk)
    if request.method == 'POST':
        withdrawal.delete()
        return redirect('withdrawal_list')
    return render(request, 'withdrawal/confirm_delete.html', {'object': withdrawal})

# Transfer Views
@login_required
def transfer_list(request):
    transfers = Transfer.objects.all()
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
                    Transaction.objects.create(user=request.user,meta_data=data,type=TansactionType.TRANSFER)
                    return redirect('transactions')
    else:
        form = TransferForm(current_user=request.user)
    return render(request, 'user-account/transfer.html', {'form': form})

@login_required
def transfer_update(request, pk):
    transfer = get_object_or_404(Transfer, pk=pk)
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
    transfer = get_object_or_404(Transfer, pk=pk)
    if request.method == 'POST':
        transfer.delete()
        return redirect('transfer_list')
    return render(request, 'transfer/confirm_delete.html', {'object': transfer})  




