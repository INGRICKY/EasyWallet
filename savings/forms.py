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
        # Customize the amount field to show dollar signs
        self.fields['amount'].choices = [(i, f"${i}") for i in range(5, 1001, 5)]

    def clean(self):
        cleaned_data = super().clean()
        period = cleaned_data.get('period')
        savings_type = cleaned_data.get('savings_type')
        amount = cleaned_data.get('amount')
        
        if savings_type == 'regular' and period !=110 :
            self.add_error('period', f"regular type require 110 days only") 

        if savings_type == 'regular' and amount < 25 :
            self.add_error('amount', f"Amount must be greater or equal to 25 ") 
       

class DepositForm(forms.ModelForm):
    fees = forms.IntegerField(
        required=False,
        widget=forms.NumberInput(attrs={'class': 'form-control'}),
        help_text="Frais d'activations"
    )
    class Meta:
        model = Deposit
        fields = ['plan','amount','payment_times']
        widgets = {
            'plan': forms.Select(attrs={'class': 'form-control'}),
        }
    def __init__(self, *args, **kwargs):
        self.current_user = kwargs.pop('current_user', None)
        super().__init__(*args, **kwargs)
        
        plans = self.fields['plan'].queryset= SavingPlans.objects.exclude(user=self.current_user.pk)
        max_plan_amounts={p.amount for p in plans}
        self.fields['amount'].choices = [(i, f"{i} SUC") for i in max_plan_amounts]

    def clean(self):
        cleaned_data = super().clean()
        amount = cleaned_data.get('amount')
        form_fees= cleaned_data.get('fees')
        plan = SavingPlans.objects.get(pk=cleaned_data.get('plan').pk)
        deposits = Deposit.objects.filter(plan=plan.pk)
        total = 0
        for d in deposits:
            total += d.amount * d.payment_times
        
        if total == plan.amount * plan.period :
            self.add_error('amount', f"You reach the plan final amount")
        # last_deposit = Deposit.objects.filter(plan=plan.pk).last()
        fees = math.ceil((plan.amount * plan.period * 500)/ 50500) * 2

        if plan.savings_type:
            if amount != plan.amount:
                self.add_error('amount', f"Amount must be {plan.amount}")

        if not plan.is_active:
            if form_fees != fees:
                self.add_error('fees', f"the required fee is {fees}")
            # else:
            #      self.add_error('fees', f"Your plan is not activate yet, please pay the fees before")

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