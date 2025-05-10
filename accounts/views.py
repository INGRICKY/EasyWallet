from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from .models import User
from .forms import CustomSignupForm, CustomUserChangeForm,CustomUserCreationForm



def profile(request):
    return render(request,'user-account/profile.html')

def transactions_view(request):
    return render(request,'user-account/transactions.html')

def notifications_view(request):
    return render(request,'user-account/notifications.html')

def agent_space_view(request):
    return render(request,'agent/agent_space.html')