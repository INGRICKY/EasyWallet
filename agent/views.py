from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from savings.models import Transaction, Pocket
from django.utils import timezone
from datetime import timedelta

def profile(request):
    return render(request,'agent/profile.html')

@login_required
def transactions_view(request):
    transactions = Transaction.objects.filter(user=request.user.pk)
    return render(request,'agent/transactions.html',{'transactions':transactions})

def notifications_view(request):
    try:
        my_pocket = Pocket.objects.get(agent=request.user.pk)
    except :
        messages.error(request,f"Erreur")
        my_pocket=None
    
    return render(request,'agent/notifications.html',{'my_pocket':my_pocket})

def agent_space_view(request):
    return render(request,'agent/agent_space.html')