from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone
from datetime import timedelta
from django.contrib.auth import get_user_model
User = get_user_model()
from .models import (
    PocketAdmin, Pocket, SavingPlans, Deposit, 
    Withdrawal, Transfer
)

class PocketAdminForm(forms.ModelForm):
    class Meta:
        model = PocketAdmin
        fields = ['user', 'amount']
        widgets = {
            'user': forms.Select(attrs={'class': 'form-control'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control'}),
        }

class PocketForm(forms.ModelForm):
    class Meta:
        model = Pocket
        fields = ['admin_user', 'agent', 'amount']
        widgets = {
            'admin_user': forms.Select(attrs={'class': 'form-control'}),
            'agent': forms.Select(attrs={'class': 'form-control'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control'}),
        }

class SavingPlansForm(forms.ModelForm):
    class Meta:
        model = SavingPlans
        fields = ['user', 'savings_type', 'period', 'start_at']
        widgets = {
            'user': forms.Select(attrs={'class': 'form-control'}),
            'savings_type': forms.Select(attrs={'class': 'form-control'}),
            'period': forms.NumberInput(attrs={'class': 'form-control'}),
            'start_at': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        savings_type = cleaned_data.get('savings_type')
        period = cleaned_data.get('period')

        if savings_type == 'regular' and period != 110:
            raise ValidationError("Regular savings must have a 110-day period.")
        
        if savings_type == 'irregular' and period not in [30, 110]:
            raise ValidationError("Irregular savings can only be 30 or 110 days.")

class DepositForm(forms.ModelForm):
    class Meta:
        model = Deposit
        fields = ['plan', 'pocket', 'amount']
        widgets = {
            'plan': forms.Select(attrs={'class': 'form-control'}),
            'pocket': forms.Select(attrs={'class': 'form-control'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control'}),
        }

class WithdrawalForm(forms.ModelForm):
    class Meta:
        model = Withdrawal
        fields = ['user', 'pocket', 'amount']
        widgets = {
            'user': forms.Select(attrs={'class': 'form-control'}),
            'pocket': forms.Select(attrs={'class': 'form-control'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control'}),
        }
    def __init__(self,*args, **kwargs ):
        # Get the user from kwargs if passed (useful when you want to filter by current user)
        self.request_user = kwargs.pop('user', None)
        self.current_user = kwargs.pop('current_user', None)
        super().__init__(*args, **kwargs)
        
        # Filter users if needed (example: show only active users)
        if 'user' in self.fields:
            self.fields['user'].queryset = User.objects.filter(is_active=True, is_superuser=False).exclude(pk=self.current_user.pk)
            # Or if you want to show only the current user

class TransferForm(forms.ModelForm):
    class Meta:
        model = Transfer
        fields = ['send_user', 'receive_user', 'amount']
        widgets = {
            'send_user': forms.Select(attrs={'class': 'form-control'}),
            'receive_user': forms.Select(attrs={'class': 'form-control'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control'}),
        }