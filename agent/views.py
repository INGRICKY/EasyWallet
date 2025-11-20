from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from savings.models import Transaction, Pocket
from django.utils import timezone
from datetime import timedelta
from savings.models import TansactionType, Status
from .models import AgentInfo
from .forms import AgentInfoForm

@login_required
def profile(request):
    return render(request,'agent/profile.html')

@login_required
def transactions_view(request):
    transactions = Transaction.objects.filter(user=request.user.pk)
    return render(request,'agent/transactions.html',{'transactions':transactions})

@login_required
def notifications_view(request):
    try:
        my_pocket = Pocket.objects.get(agent=request.user.pk)
    except :
        messages.error(request,f"Erreur")
        my_pocket=None
    
    return render(request,'agent/notifications.html',{'my_pocket':my_pocket})

@login_required
def agent_space_view(request):
    return render(request,'agent/agent_space.html')




@login_required
def create_agent_info(request):
    # Check if the user already has agent info
    if hasattr(request.user, 'agent_info'):
        return redirect('update_agent_info')
    
    if request.method == 'POST':
        form = AgentInfoForm(request.POST, request.FILES)
        
        if form.is_valid():
            agent_info = form.save(commit=False)
            agent_info.user = request.user
            agent_info.save()
            agent_info_dict= AgentInfo.to_dict(agent_info)

            data = {
                'agent_info_dict':agent_info_dict,
            }
            Transaction.objects.create(user=request.user,meta_data=data,type=TansactionType.AGENT_REQUEST, status=Status.PENDING)
            agent_info.save()
            return redirect('home')  # Replace with your success URL
    else:
        form = AgentInfoForm()
    
    return render(request, 'user-account/agent_request.html', {'form': form})

@login_required
def update_agent_info(request):
    agent_info = get_object_or_404(AgentInfo, user=request.user)
    
    if request.method == 'POST':
        form = AgentInfoForm(request.POST, request.FILES, instance=agent_info)
       
        if form.is_valid():
            valid_form = form.save(commit=False)
            agent_info_dict= AgentInfo.to_dict(valid_form)

            data = {
                'agent_info_dict':agent_info_dict,
            }
            Transaction.objects.get_or_create(user=request.user,meta_data=data,type=TansactionType.AGENT_REQUEST, status=Status.PENDING)
            valid_form.save()
            return redirect('home')  # Replace with your success URL
    else:
        form = AgentInfoForm(instance=agent_info)
    
    return render(request, 'user-account/agent_request.html', {'form': form})

@login_required
def agent_info_detail(request):
    agent_info = get_object_or_404(AgentInfo, user=request.user)
    return render(request, 'agent_info/detail.html', {'agent_info': agent_info})