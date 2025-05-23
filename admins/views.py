from django.shortcuts import render
from django.contrib.auth import get_user_model
from django.db.models import Q
from datetime import datetime
import json
User = get_user_model()
from savings.models import (
     Pocket ,Transaction ,TansactionType
)

from accounts.models import ProfileType
# Create your views here.
# @login_required
def pocket_list(request):
    pockets = Pocket.objects.select_related('agent', 'admin_user')
    return render(request, 'admins/list_pocket.html', {'pockets': pockets})



# @login_required
def agent_list(request):
    agents = User.objects.filter(profile__type=ProfileType.AGENT)
    return render(request, 'admins/list_agent.html', {'agents': agents})


# @login_required
def user_list(request):
    users = User.objects.filter(profile__type=ProfileType.USER)
    return render(request, 'admins/list_user.html', {'users': users})


# Pocket Views
# @login_required
def transaction_list(request):
    transactions = Transaction.objects.select_related('user').order_by('-created_at')
    
    # Get filter parameters
    transaction_type = request.GET.get('transaction_type')
    profile_type = request.GET.get('profile_type')
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    
    # Apply filters
    if transaction_type:
        transactions = transactions.filter(type=transaction_type)
    
    if profile_type:
        transactions = transactions.filter(user__profile__type=profile_type)
    
    if start_date:
        try:
            start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
            transactions = transactions.filter(created_at__gte=start_date)
        except ValueError:
            pass
    
    if end_date:
        try:
            end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
            transactions = transactions.filter(created_at__lte=end_date)
        except ValueError:
            pass
    
    # Prepare context
    context = {
        'transactions': transactions,
        'transaction_types': TansactionType.choices,
        'profile_types': [
            ('USER', 'Utilisateur'),
            ('AGENT', 'Agent')
        ]
    }
    
    return render(request, 'admins/list_transaction.html', context)


def report_list(request):
    reports = Transaction.objects.select_related('user').order_by('-created_at')
    return render(request, 'admins/report_list.html', {'reports': reports})
