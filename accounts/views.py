from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from .models import User, UserCode
from .forms import  UserCodeForm ,UserUpdateForm,PasswordChangeForm
from savings.models import Transaction, SavingPlans, Status, Withdrawal,Transfer, Pocket
from django.db import transaction
from django.core.exceptions import ValidationError,ObjectDoesNotExist



def profile(request):
    user = request.user
    try:
        secret_code = user.user_code.secret_code
    except ObjectDoesNotExist:
        secret_code = None  
    try:
        profile = user.profile
    except ObjectDoesNotExist:
        profile = None  

    context = {
        'user': user,
        'profile': profile,
        'secret_code': secret_code,
    }
    return render(request, 'user-account/profile.html', context)






@login_required
def edit_profile(request):
    
    if request.method == 'POST':
        form = UserUpdateForm(request.POST, instance=request.user)
        print('formmm is',form)
        if form.is_valid():
            print('form valid')
            form.save()
            
            profile = request.user.profile
            
            profile.save()
            
            messages.success(request, 'Votre profil a été mis à jour avec succès.')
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
            
            # Mettre à jour la session pour éviter la déconnexion
            from django.contrib.auth import update_session_auth_hash
            update_session_auth_hash(request, request.user)
            
            messages.success(request, 'Votre mot de passe a été changé avec succès!')
            return redirect('profile')  # Redirigez vers la page de profil
    else:
        form = PasswordChangeForm(request.user)
    
    return render(request, 'user-account/change_password.html', {'form': form})


# @login_required
def transactions_view(request):
    plan = SavingPlans.objects.filter(user=request.user.pk)
    plan_list = [el.pk for el in plan ]
    deposit_transactions = Transaction.objects.filter(meta_data__deposit_dict__plan__in=plan_list,status=Status.COMPLETE)
    withdrawal_transactions = Transaction.objects.filter(meta_data__withdrawal_dict__user=request.user.pk,status=Status.COMPLETE)
    transfer_transactions = Transaction.objects.filter(meta_data__transfer_dict__send_user=request.user.pk,status=Status.COMPLETE)
    return render(request,'user-account/transactions.html',{'deposit_transactions':deposit_transactions,'withdrawal_transactions':withdrawal_transactions,'transfer_transactions':transfer_transactions})

# @login_required
@transaction.atomic 
def notifications_view(request):
    
    withdrawal_transactions = Transaction.objects.filter(meta_data__withdrawal_dict__user=request.user.pk,status=Status.PENDING)
    transfer_transactions = Transaction.objects.filter(meta_data__transfer_dict__send_user=request.user.pk,status=Status.PENDING)
    if request.method == 'POST':
        form = UserCodeForm(request.POST)
        if form.is_valid():
            valid_form = form.save(commit=False)
            
            if valid_form.secret_code == request.user.user_code.secret_code:
                try:
                    data = withdrawal_transactions.get(order_id=request.POST.get('order_id'),pk=int(request.POST.get('id')))
                    data.status=Status.COMPLETE
                    agent = User.objects.get(pk=int(data.meta_data['withdrawal_dict']['agent']))
                    user = User.objects.get(pk=int(data.meta_data['withdrawal_dict']['user']))
                    plan = SavingPlans.objects.get(pk=int(data.meta_data['withdrawal_dict']['plan']))
                    pocket = Pocket.objects.get(pk=int(data.meta_data['withdrawal_dict']['pocket']))
                   
                   
                    Withdrawal.objects.create(plan=plan,agent=agent,user=user,pocket=pocket,amount=int(data.meta_data['withdrawal_dict']['amount']))
                    data.save()
                except :
                    print("not this type")
               
                print("yes")
                data = transfer_transactions.get(order_id=request.POST.get('order_id'),pk=int(request.POST.get('id')))
                data.status=Status.COMPLETE
                print(data)
                re_user= User.objects.get(pk=int(data.meta_data['transfer_dict']['receive_user']))
                send_user= User.objects.get(pk=int(data.meta_data['transfer_dict']['send_user']))
                plan = SavingPlans.objects.get(pk=int(data.meta_data['transfer_dict']['plan']))

                Transfer.objects.create(plan=plan, send_user=send_user,receive_user=re_user,amount=int(data.meta_data['transfer_dict']['amount']))
                data.save()
                
                

    else:
        form = UserCodeForm()
    return render(request,'user-account/notifications.html',{'withdrawal_transactions':withdrawal_transactions,'transfer_transactions':transfer_transactions,'form':form})

@login_required
def agent_space_view(request):
    return render(request,'agent/agent_space.html')


@login_required
def admin_space_view(request):
    return render(request,'admins/admin_space.html')