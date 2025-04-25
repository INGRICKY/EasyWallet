from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from .models import User
from .forms import CustomSignupForm, CustomUserChangeForm,CustomUserCreationForm

def is_admin(user):
    return user.is_superuser

