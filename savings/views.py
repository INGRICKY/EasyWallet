from django.shortcuts import render, redirect, get_object_or_404,reverse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from django.contrib.auth import get_user_model
from django.http import JsonResponse
import json
import math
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

import json
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

@login_required
@require_http_methods(["GET", "POST"])
def saving_plans_create(request):
    if request.method == 'POST':
        try:
            # Parse JSON data from request body
            data = json.loads(request.body)
            
            # Create form instance with the JSON data
            form = SavingPlansForm(data)
            
            if form.is_valid():
                valid_form = form.save(commit=False)
                valid_form.user = request.user
                valid_form.save()
                SavingAccount.objects.get_or_create(user=request.user)
                
                return JsonResponse({
                    'success': True,
                    'message': 'Saving plan created successfully'
                })
            else:
                # Return form errors as JSON
                return JsonResponse({
                    'success': False,
                    'errors': form.errors
                }, status=400)
                
        except json.JSONDecodeError:
            return JsonResponse({
                'success': False,
                'error': 'Invalid JSON data'
            }, status=400)
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)
    
    else:
        # GET request - render the template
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
        try:
            # Get data from POST
            plan_id = request.POST.get('plan')
            amount = request.POST.get('amount')
            payment_times = request.POST.get('payment_times')
            fees = request.POST.get('fees')
            
            # Validate required fields
            errors = {}
            if not plan_id:
                errors['plan'] = 'Plan is required'
            if not amount:
                errors['amount'] = 'Amount is required'
            if not payment_times:
                errors['payment_times'] = 'Payment times is required'
            
            if errors:
                return JsonResponse({'errors': errors}, status=400)
            
            # Convert and validate types
            try:
                amount = float(amount)
                payment_times = int(payment_times)
                if amount <= 0:
                    errors['amount'] = 'Amount must be positive'
                if payment_times <= 0:
                    errors['payment_times'] = 'Payment times must be positive'
            except (ValueError, TypeError):
                errors['amount'] = 'Invalid amount or payment times'
            
            if errors:
                return JsonResponse({'errors': errors}, status=400)
            
            # Get and validate plan
            try:
                plan = SavingPlans.objects.get(pk=plan_id)
               
            except SavingPlans.DoesNotExist:
                return JsonResponse({'error': 'Plan not found'}, status=400)
            
            # Check if plan is completed
            deposits = Deposit.objects.filter(plan=plan)
            total_deposited = sum(d.amount * d.payment_times for d in deposits)
            plan_total = plan.amount * plan.period
            
            if total_deposited >= plan_total:
                return JsonResponse({'error': 'This plan is already completed'}, status=400)
            
            # Validate total deposit amount
            total_deposit_amount = amount * payment_times
            remaining_amount = plan_total - total_deposited
            
            if total_deposit_amount > remaining_amount:
                return JsonResponse({
                    'error': f'Total deposit ({total_deposit_amount} SUC) exceeds remaining amount ({remaining_amount} SUC)'
                }, status=400)
            
            # Validate fees for inactive plans
            if not plan.is_active:
                if not fees:
                    return JsonResponse({'error': 'Fee is required for inactive plans'}, status=400)
                try:
                    fees = float(fees)
                    required_fees = math.ceil((plan.amount * plan.period * 500) / 50500) * 2
                    if fees != required_fees:
                        return JsonResponse({'error': f'Required fee is {required_fees} SUC'}, status=400)
                except ValueError:
                    return JsonResponse({'error': 'Invalid fee amount'}, status=400)
            
            # Get pocket
            try:
                pocket = Pocket.objects.get(agent=request.user)
            except Pocket.DoesNotExist:
                return JsonResponse({'error': 'Pocket not found'}, status=400)
            
            # Create deposit
            deposit = Deposit.objects.create(
                plan=plan,
                amount=amount,
                payment_times=payment_times,
                pocket=pocket
            )
            
            # Create fee if provided
            if fees:
                UserFee.objects.create(
                    agent=request.user,
                    plan=plan,
                    amount=float(fees)
                )
            
            # Create transaction
            deposit_dict = Deposit.to_dict(deposit)
            transaction_obj = Transaction.objects.create(
                user=request.user,
                meta_data={'deposit_dict': deposit_dict},
                type=TansactionType.DEPOSIT,
                status=Status.COMPLETE
            )
            
            return JsonResponse({'success': True, 'transaction_id': transaction_obj.id})
            
        except Exception as e:
            print(f"Unexpected error: {e}")
            return JsonResponse({'error': 'An unexpected error occurred'}, status=500)
    
    # GET request
    return render(request, 'agent/deposit.html')

def api_available_plans(request):
    """API endpoint to get available plans for the current user"""
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Not authenticated'}, status=401)
    
    plans = SavingPlans.objects.exclude(user=request.user.pk)
    plans_data = []
    
    for plan in plans:
        plans_data.append({
            'id': plan.id,
            'display_text': f"Plan {plan.id} - {plan.get_savings_type_display()} - {plan.amount} SUC/{plan.period} days - {plan.user.__str__()}",
            'savings_type': plan.savings_type,
            'savings_type_display': plan.get_savings_type_display(),
            'amount': plan.amount,
            'period': plan.period,
            'balance': plan.balance,
            'is_active': plan.is_active,
            'user': plan.user.username
        })
    
    return JsonResponse(plans_data, safe=False)

def api_plan_detail(request, plan_id):
    """API endpoint to get detailed plan information"""
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Not authenticated'}, status=401)
    
    try:
        plan = SavingPlans.objects.get(id=plan_id)
        plan_data = {
            'id': plan.id,
            'savings_type': plan.savings_type,
            'savings_type_display': plan.get_savings_type_display(),
            'amount': plan.amount,
            'period': plan.period,
            'balance': plan.balance,
            'is_active': plan.is_active,
            'is_end': plan.is_end,
            'created_at': plan.created_at.isoformat(),
            'start_at': plan.start_at.isoformat() if plan.start_at else None,
            'end_at': plan.end_at.isoformat() if plan.end_at else None,
        }
        return JsonResponse(plan_data)
    except SavingPlans.DoesNotExist:
        return JsonResponse({'error': 'Plan not found'}, status=404)

def api_plan_deposits(request, plan_id):
    """API endpoint to get deposit history for a plan"""
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Not authenticated'}, status=401)
    
    try:
        deposits = Deposit.objects.filter(plan_id=plan_id).order_by('-created_at')[:10]  # Last 10 deposits
        deposits_data = []
        
        for deposit in deposits:
            deposits_data.append({
                'id': deposit.id,
                'amount': deposit.amount,
                'payment_times': deposit.payment_times,
                'total_amount': deposit.amount * deposit.payment_times,
                'created_at': deposit.created_at.strftime('%Y-%m-%d %H:%M'),
            })
        
        return JsonResponse(deposits_data, safe=False)
    except SavingPlans.DoesNotExist:
        return JsonResponse({'error': 'Plan not found'}, status=404)
    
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




