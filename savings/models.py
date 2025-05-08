from django.db import models
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils import timezone
from datetime import timedelta
import uuid
User = get_user_model()
class Status(models.TextChoices):
        WAITING_VALIDATION = 'WAITING_VALIDATION', ("Waiting validation")
        CANCEL = 'CANCEL', ("Cancel")
        COMPLETE = 'COMPLETE', ("Complete")
        
class PocketAdmin(models.Model):
    user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='user_admin_pockets'
    )
    amount = models.DecimalField(max_digits=100, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Pocket {self.id} - {self.user} - {self.amount}"

class Pocket(models.Model):
    admin_user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='admin'
    )
    agent = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='user_pockets'
    )
    amount = models.DecimalField(max_digits=100, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Pocket {self.id} - {self.user} - {self.amount}"

class SavingPlans(models.Model):
    SAVINGS_TYPE_CHOICES = [
        ('regular', 'Regular Savings'),
        ('irregular', 'Irregular Savings'),
    ]
    
    user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='savings_plans'
    )
    savings_type = models.CharField(
        max_length=20, 
        choices=SAVINGS_TYPE_CHOICES
    )
    period = models.PositiveIntegerField(help_text="Period in days")
    created_at = models.DateTimeField(auto_now_add=True)
    end_at = models.DateTimeField()
    start_at = models.DateTimeField()
    is_active = models.BooleanField(default=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Plan {self.id} - {self.get_savings_type_display()} - {self.user}"
      
    def clean(self):
        if self.savings_type == 'regular' and self.period != 110:
            raise ValidationError("Regular savings must have a 110-day period.")
        
        if self.savings_type == 'irregular' and self.period not in [30, 110]:
            raise ValidationError("Irregular savings can only be 30 or 110 days.")
    
    def save(self, *args, **kwargs):
        self.full_clean()
        if not self.pk:  # Only set end_at when creating
            self.end_at = timezone.now() + timedelta(days=self.period)
        super().save(*args, **kwargs)

class Deposit(models.Model):
    plan = models.ForeignKey(
        SavingPlans, 
        on_delete=models.CASCADE, 
        related_name='deposits'
    )
    pocket = models.ForeignKey(
        Pocket, 
        on_delete=models.CASCADE,  
        related_name='plan_deposits'
    )
    amount = models.DecimalField(max_digits=100, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
        
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Deposit {self.id} - {self.amount} - {self.plan}"
    
class Withdrawal(models.Model):
    agent = models.ForeignKey(
        User, 
        on_delete=models.SET_NULL, 
        null=True, 
        related_name='agent_withdrawals'
    )
    user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='user_withdrawals'
    )
    pocket = models.ForeignKey(
        Pocket, 
        on_delete=models.CASCADE,  
        related_name='pocket_withdrawals'
    )
    amount = models.DecimalField(max_digits=100, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
        
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Withdrawal {self.id} - {self.amount} - {self.user}"
    
class Transfer(models.Model):
    send_user = models.ForeignKey(
        User, 
        on_delete=models.SET_NULL, 
        null=True, 
        related_name='agent_transfer'
    )
    receive_user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='user_transfer'
    )
    amount = models.DecimalField(max_digits=100, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
        
    class Meta:
        ordering = ['-created_at']

class Transaction(models.Model):
    user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='transaction'
    )
    order_id = models.CharField(("Order id"), max_length=50,default=uuid.uuid4,unique=True)
    meta_data = models.JSONField(("Meta data"),null=True,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    status = models.CharField(('Status'),max_length=25,choices=Status.choices,default=Status.WAITING_VALIDATION,blank=False)