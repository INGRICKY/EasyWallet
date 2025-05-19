from django.shortcuts import render
from django.contrib.auth import get_user_model
import json
User = get_user_model()
from savings.models import (
     Pocket ,Transaction
)

from accounts.models import ProfileType
# Create your views here.
# @login_required
def pocket_list(request):
    pockets = Pocket.objects.select_related('agent', 'admin_user')
    return render(request, 'display/list_pocket.html', {'pockets': pockets})



# @login_required
def agent_list(request):
    agents = User.objects.filter(profile__type=ProfileType.AGENT)
    return render(request, 'display/list_agent.html', {'agents': agents})


# @login_required
def user_list(request):
    users = User.objects.filter(profile__type=ProfileType.USER)
    return render(request, 'display/list_user.html', {'users': users})


# Pocket Views
# @login_required
def transaction_list(request):
    transactions = Transaction.objects.select_related('user').order_by('-created_at')
    return render(request, 'display/list_transaction.html', {'transactions': transactions})


