from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone
from datetime import timedelta
from django.contrib.auth import get_user_model
User = get_user_model()
import math
from .models import (
    PocketAdmin, Pocket, SavingPlans, Deposit, 
    Withdrawal, Transfer, UserFee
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
        fields = ['amount', 'savings_type', 'period']
        widgets = {
            'savings_type': forms.Select(attrs={'class': 'form-control'}),
            'period': forms.Select(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)  # Get the user from kwargs
        super().__init__(*args, **kwargs)
     

    def clean(self):
        cleaned_data = super().clean()
        period = cleaned_data.get('period')
        savings_type = cleaned_data.get('savings_type')
        amount = cleaned_data.get('amount')
        
        if savings_type == 'regular' and period !=110 :
            self.add_error('period', f"regular type require 110 days only") 

       

class DepositForm(forms.ModelForm):
    fees = forms.IntegerField(
        required=False,
        widget=forms.HiddenInput(),  # Make it hidden since Vue.js handles it
        help_text="Frais d'activations"
    )
    
    class Meta:
        model = Deposit
        fields = ['plan', 'amount', 'payment_times']
        widgets = {
            'plan': forms.HiddenInput(),  # Handle selection in Vue.js
            'amount': forms.HiddenInput(),  # Handle selection in Vue.js
            'payment_times': forms.HiddenInput(),  # Handle selection in Vue.js
        }
    
    def __init__(self, *args, **kwargs):
        self.current_user = kwargs.pop('current_user', None)
        super().__init__(*args, **kwargs)
        
        # No need to filter queryset here since Vue.js handles plan selection
        # But we need to ensure the plan belongs to the user
        if self.current_user:
            # Keep an empty queryset, validation will handle it
            self.fields['plan'].queryset = SavingPlans.objects.none()
    
    def clean_plan(self):
        """Basic plan validation - ensure it exists and belongs to user"""
        plan_id = self.data.get('plan') or self.initial.get('plan')
        
        if not plan_id:
            raise forms.ValidationError("Plan is required")
        
        try:
            plan = SavingPlans.objects.get(pk=plan_id)
        except SavingPlans.DoesNotExist:
            raise forms.ValidationError("Selected plan does not exist")
        
        # Verify ownership
        if self.current_user and plan.agent != self.current_user:
            raise forms.ValidationError("You can only deposit into your own plans")
        
        return plan
    
    def clean(self):
        """Minimal server-side validation since Vue.js handles most"""
        cleaned_data = super().clean()
        plan = cleaned_data.get('plan')
        
        if not plan:
            # No plan means other validations don't matter
            return cleaned_data
        
        # Basic safety check - ensure total deposits don't exceed plan total
        deposits = Deposit.objects.filter(plan=plan)
        total_deposited = sum(d.amount * d.payment_times for d in deposits)
        plan_total = plan.amount * plan.period
        
        if total_deposited >= plan_total:
            self.add_error(None, "This plan has already been completed")
        
        return cleaned_data

class WithdrawalForm(forms.ModelForm):
    class Meta:
        model = Withdrawal
        fields = ['plan','user','amount']
        widgets = {
            'plan': forms.Select(attrs={'class': 'form-control'}),
            'user': forms.Select(attrs={'class': 'form-control'}),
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
        fields = ['plan', 'receive_user', 'amount']
        widgets = {
            'plan': forms.Select(attrs={'class': 'form-control'}),
            'receive_user': forms.Select(attrs={'class': 'form-control'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control'}),
        }
    def __init__(self,*args, **kwargs ):
        self.current_user = kwargs.pop('current_user', None)
        super().__init__(*args, **kwargs)
        
        # Filter users if needed (example: show only active users)
        # if 'receive_user' in self.fields:
        #     self.fields['receive_user'].queryset = User.objects.filter(is_active=True, is_superuser=False).exclude(pk=self.current_user.pk)

        if 'plan' in self.fields:
            self.fields['plan'].queryset = SavingPlans.objects.filter(user=self.current_user.pk)
            # Or if you want to show only the current user


class UserFeeForm(forms.ModelForm):
    class Meta:
        model = UserFee
        exclude = []
        widgets = {
            'receive_user': forms.Select(attrs={'class': 'form-control'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control'}),
        }