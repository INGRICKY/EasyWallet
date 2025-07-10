from django.db import models
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils import timezone
from datetime import timedelta
from itertools import chain
import datetime
import uuid
from django.db.models import Sum
from decimal import Decimal
User = get_user_model()
class Status(models.TextChoices):
    PENDING ='PENDING',("Pending")
    WAITING_VALIDATION = 'WAITING_VALIDATION', ("Waiting validation")
    CANCEL = 'CANCEL', ("Cancel")
    COMPLETE = 'COMPLETE', ("Complete")

class TansactionType(models.TextChoices):
    WITHDRAWAL ='WITHDRAWAL',("Withdrawal")
    DEPOSIT = 'DEPOSIT', ("Deposit")
    TRANSFER = 'TRANSFER', ("Transfer")
    FUNDPOCKET = 'FUNDPOCKET', ("Fund Pocket")
    AGENT_REQUEST = 'AGENT_REQUEST', ("Agent Request")
        

PERIOD_CHOICES = [
    (30, '30 days'),
    (110, '110 days'),
    (100, '100 days'),
    ]    
SAVINGS_TYPE_CHOICES = [
        ('regular', 'Regular Savings'),
        ('irregular', 'Irregular Savings'),
    ]
class PocketAdmin(models.Model):
    user = models.OneToOneField(
        User, 
        on_delete=models.CASCADE, 
        related_name='user_admin_pockets'
    )
    amount = models.FloatField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Pocket {self.id} - {self.user} - {self.amount}"
    
    def to_dict(self):
        opts = self._meta
        data = {}
        for f in chain(opts.concrete_fields, opts.private_fields):
            if not isinstance(f.value_from_object(self), (models.ImageField.attr_class, models.FileField.attr_class)):
                data[f.name] =  f.value_from_object(self).isoformat() if isinstance(f.value_from_object(self), (datetime.date, datetime.datetime))  else f.value_from_object(self)
            
        for f in opts.many_to_many:
            data[f.name] = [i.id for i in f.value_from_object(self)]
        return data

class Pocket(models.Model):
    admin_user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='admin'
    )
    agent = models.OneToOneField(
        User, 
        on_delete=models.CASCADE, 
        related_name='user_pocket'
    )
    amount = models.FloatField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Pocket {self.id} - {self.agent} - {self.amount}"
    
    def to_dict(self):
        opts = self._meta
        data = {}
        for f in chain(opts.concrete_fields, opts.private_fields):
            if not isinstance(f.value_from_object(self), (models.ImageField.attr_class, models.FileField.attr_class)):
                data[f.name] =  f.value_from_object(self).isoformat() if isinstance(f.value_from_object(self), (datetime.date, datetime.datetime))  else f.value_from_object(self)
            
        for f in opts.many_to_many:
            data[f.name] = [i.id for i in f.value_from_object(self)]
        return data

class SavingPlans(models.Model):
   
    AMOUNT_CHOICES = [(i, str(i)) for i in range(5, 1001, 5)] 
    
    user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='savings_plans'
    )
    savings_type = models.CharField(
        max_length=20, 
        choices=SAVINGS_TYPE_CHOICES
    )
    period = models.PositiveIntegerField(
        choices=PERIOD_CHOICES,
        help_text="Period in days",
        default=30  # optional: you can set a default value
    )
    amount = models.IntegerField(
        choices=AMOUNT_CHOICES,
        default=5
    )
    created_at = models.DateTimeField(auto_now_add=True)
    end_at = models.DateTimeField(blank=True,null=True)
    start_at = models.DateTimeField(blank=True,null=True)
    is_active = models.BooleanField(default=False)
    is_end = models.BooleanField(default=False)
    balance = models.FloatField(default=0)

    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Plan {self.pk}, {self.amount}/{self.period} {self.get_savings_type_display()} - {self.user}"
    
    def adjust_balance(self,amount,type):
        self.balance += amount
        self.save()
        
    def save(self, *args, **kwargs):
        self.full_clean()
        if not self.pk:  # Only set end_at when creating
            self.end_at = timezone.now() + timedelta(days=self.period)
        super().save(*args, **kwargs)

    def to_dict(self):
        opts = self._meta
        data = {}
        for f in chain(opts.concrete_fields, opts.private_fields):
            if not isinstance(f.value_from_object(self), (models.ImageField.attr_class, models.FileField.attr_class)):
                data[f.name] =  f.value_from_object(self).isoformat() if isinstance(f.value_from_object(self), (datetime.date, datetime.datetime))  else f.value_from_object(self)
            
        for f in opts.many_to_many:
            data[f.name] = [i.id for i in f.value_from_object(self)]
        return data
    
    @property
    def get_deposits_amount(self):
        deposits_amount = Deposit.objects.filter(plan=self.pk).aggregate(total=Sum('amount'))['total']
        return deposits_amount


class Deposit(models.Model):
    AMOUNT_CHOICES = [(i, str(i)) for i in range(5, 1001, 5)]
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
    amount = models.IntegerField(
        choices=AMOUNT_CHOICES,
    )
    payment_times = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
        
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Deposit {self.id} - {self.amount} - {self.plan}"
    
    def to_dict(self):
        opts = self._meta
        data = {}
        for f in chain(opts.concrete_fields, opts.private_fields):
            if not isinstance(f.value_from_object(self), (models.ImageField.attr_class, models.FileField.attr_class)):
                data[f.name] =  f.value_from_object(self).isoformat() if isinstance(f.value_from_object(self), (datetime.date, datetime.datetime))  else f.value_from_object(self)
            
        for f in opts.many_to_many:
            data[f.name] = [i.id for i in f.value_from_object(self)]
        return data
    
    def save(self,*args, **kwargs):
        super(Deposit, self).save(*args, **kwargs)
        account = SavingAccount.objects.get(user=self.plan.user.pk)
        pocket_admin = PocketAdmin.objects.all().first()
        deposits = Deposit.objects.filter(plan=self.plan)
        
        if self.pocket.amount >= self.amount * self.payment_times :
            self.pocket.amount -=  self.amount * self.payment_times
            self.pocket.save()
            self.plan.balance += self.amount * self.payment_times
            self.plan.save()
            
            is_first_deposit = not Deposit.objects.filter(plan=self.plan).exclude(pk=self.pk).exists()
            
            deposit_amount=0

            
            for d in  deposits:
                deposit_amount += d.amount * d.payment_times
            deposit_amount += self.amount * self.payment_times 
            
            percentage = (self.amount * self.payment_times * 100) / (self.plan.amount * self.plan.period)
            fee = UserFee.objects.filter(plan=self.plan.pk).first()

            if fee:
                gain_for_agent = round(((fee.amount/2) * percentage) / 100,3)
                
                self.pocket.amount += gain_for_agent
                pocket_admin.amount -= gain_for_agent
                self.pocket.save()
                pocket_admin.save()

            if is_first_deposit:
                self.plan.start_at = self.created_at
                self.plan.end_at = self.created_at + timedelta(self.plan.period)
                self.plan.is_active = True
                self.plan.save()
            
            if self.plan.get_deposits_amount == self.plan.amount * self.plan.period:
                account.amount = self.plan.balance
                account.save()

                self.plan.is_end = True
                self.plan.save()
                raise ValidationError("you pay all the required amount for this plan")    
        else:
            # This should never happen if clean() is called properly
            raise ValidationError("Insufficient funds detected during save.")    
    
class Withdrawal(models.Model):
    plan = models.ForeignKey(
        SavingPlans, 
        on_delete=models.CASCADE, 
        related_name='withdrawal'
    )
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
    amount = models.FloatField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
        
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Withdrawal {self.id} - {self.amount} - {self.user}"
    
    def to_dict(self):
        opts = self._meta
        data = {}
        for f in chain(opts.concrete_fields, opts.private_fields):
            if not isinstance(f.value_from_object(self), (models.ImageField.attr_class, models.FileField.attr_class)):
                data[f.name] =  f.value_from_object(self).isoformat() if isinstance(f.value_from_object(self), (datetime.date, datetime.datetime))  else f.value_from_object(self)
            
        for f in opts.many_to_many:
            data[f.name] = [i.id for i in f.value_from_object(self)]
        return data
    
    def save(self,*args, **kwargs):
        super(Withdrawal, self).save(*args, **kwargs)
        account = SavingAccount.objects.get(user=self.user.pk)
        pocket_admin = PocketAdmin.objects.all().first()
        fee = self.amount * 1.05
        if timezone.now() < self.plan.end_at:
            if account.amount >= self.amount * 1.05:
                pocket_admin.amount += fee * 0.6
                pocket_admin.save()
                self.pocket.amount += self.amount + fee * 0.4
                self.pocket.save()
                account.amount -= self.amount * 1.05
                account.save()
            
            elif self.plan.balance >= self.amount * 1.05 :
                pocket_admin.amount += fee * 0.6
                pocket_admin.save()
                self.pocket.amount += self.amount + fee * 0.4
                self.pocket.save()
                self.plan.balance -= self.amount * 1.05
                self.plan.save()
            else:
                # This should never happen if clean() is called properly
                raise ValidationError("Insufficient funds detected during save.")   
        elif timezone.now() >= self.plan.end_at:
            if self.plan.savings_type == SAVINGS_TYPE_CHOICES['regular']:
                if self.plan.amount * self.plan.period == 2750:
                    account.amount -= 250
                    account.save()
                    pocket_admin.amount += 250
                    pocket_admin.save()

                elif self.plan.amount * self.plan.period == 5500:
                    account.amount -= 250
                    account.save()
                    pocket_admin.amount += 250
                    pocket_admin.save()

                elif self.plan.amount * self.plan.period == 11000:
                    account.amount -= 500
                    account.save()
                    pocket_admin.amount += 500
                    pocket_admin.save()

                elif self.plan.amount * self.plan.period == 27500:
                    account.amount -= 500
                    account.save()
                    pocket_admin.amount += 500
                    pocket_admin.save()

                elif self.plan.amount * self.plan.period == 55000:
                    account.amount -= 1000
                    account.save()
                    pocket_admin.amount += 1000
                    pocket_admin.save()

                elif self.plan.amount * self.plan.period == 110000:
                    account.amount -= 2000
                    account.save()
                    pocket_admin.amount += 2000
                    pocket_admin.save()
                else :
                    raise ValidationError("Insufficient funds detected during save.")   

            if self.plan.savings_type == SAVINGS_TYPE_CHOICES['irregular']:

                # plan 100 jours
                if self.plan.period/2 * (self.plan.amount + self.plan.period * self.plan.amount ) == 25250:
                    account.amount -= 250
                    account.save()
                    pocket_admin.amount += 250
                    pocket_admin.save()

                elif self.plan.period/2 * (self.plan.amount + self.plan.period * self.plan.amount ) == 50500:
                    account.amount -= 500
                    account.save()
                    pocket_admin.amount += 500
                    pocket_admin.save()

                elif self.plan.period/2 * (self.plan.amount + self.plan.period * self.plan.amount ) == 101000:
                    account.amount -= 1000
                    account.save()
                    pocket_admin.amount += 1000
                    pocket_admin.save()
                
                elif self.plan.period/2 * (self.plan.amount + self.plan.period * self.plan.amount ) == 126250:
                    account.amount -= 1250
                    account.save()
                    pocket_admin.amount += 1250
                    pocket_admin.save()

                elif self.plan.period/2 * (self.plan.amount + self.plan.period * self.plan.amount ) == 151500:
                    account.amount -= 1500
                    account.save()
                    pocket_admin.amount += 1500
                    pocket_admin.save()
                
                elif self.plan.period/2 * (self.plan.amount + self.plan.period * self.plan.amount ) == 202000:
                    account.amount -= 2000
                    account.save()
                    pocket_admin.amount += 2000
                    pocket_admin.save()

                elif self.plan.period/2 * (self.plan.amount + self.plan.period * self.plan.amount ) == 252500:
                    account.amount -= 2500
                    account.save()
                    pocket_admin.amount += 2500
                    pocket_admin.save()

                elif self.plan.period/2 * (self.plan.amount + self.plan.period * self.plan.amount ) == 151500:
                    account.amount -= 1500
                    account.save()
                    pocket_admin.amount += 1500
                    pocket_admin.save()

                # plan 30 jours
                elif self.plan.period/2 * (self.plan.amount + self.plan.period * self.plan.amount ) == 151500:
                    account.amount -= 250
                    account.save()
                    pocket_admin.amount += 250
                    pocket_admin.save()

                elif self.plan.period/2 * (self.plan.amount + self.plan.period * self.plan.amount ) == 23250:
                    account.amount -= 250
                    account.save()
                    pocket_admin.amount += 250
                    pocket_admin.save()

                elif self.plan.period/2 * (self.plan.amount + self.plan.period * self.plan.amount ) == 46500:
                    account.amount -= 500
                    account.save()
                    pocket_admin.amount += 500
                    pocket_admin.save()

                elif self.plan.period/2 * (self.plan.amount + self.plan.period * self.plan.amount ) == 69750:
                    account.amount -= 750
                    account.save()
                    pocket_admin.amount += 750
                    pocket_admin.save()

                elif self.plan.period/2 * (self.plan.amount + self.plan.period * self.plan.amount ) == 93000:
                    account.amount -= 1000
                    account.save()
                    pocket_admin.amount += 1000
                    pocket_admin.save()

                elif self.plan.period/2 * (self.plan.amount + self.plan.period * self.plan.amount ) == 116250:
                    account.amount -= 1250
                    account.save()
                    pocket_admin.amount += 1250
                    pocket_admin.save()

                elif self.plan.period/2 * (self.plan.amount + self.plan.period * self.plan.amount ) == 232500:
                    account.amount -= 2500
                    account.save()
                    pocket_admin.amount += 2500
                    pocket_admin.save()
                else :
                    raise ValidationError("Insufficient funds detected during save.")   
                    



    
class Transfer(models.Model):
    plan = models.ForeignKey(
        SavingPlans, 
        on_delete=models.CASCADE, 
        related_name='transfer'
    )
    send_user = models.ForeignKey(
        User, 
        on_delete=models.SET_NULL, 
        null=True, 
        related_name='send_user_transfer'
    )
    receive_user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='receive_user_transfer'
    )
    amount = models.FloatField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    
        
    class Meta:
        ordering = ['-created_at']

    def to_dict(self):
        opts = self._meta
        data = {}
        for f in chain(opts.concrete_fields, opts.private_fields):
            if not isinstance(f.value_from_object(self), (models.ImageField.attr_class, models.FileField.attr_class)):
                data[f.name] =  f.value_from_object(self).isoformat() if isinstance(f.value_from_object(self), (datetime.date, datetime.datetime))  else f.value_from_object(self)
            
        for f in opts.many_to_many:
            data[f.name] = [i.id for i in f.value_from_object(self)]
        return data
    
    def save(self,*args, **kwargs):
        super(Transfer, self).save(*args, **kwargs)
        account_send_user = SavingAccount.objects.get(user=self.send_user.pk)
        account_receive_user = SavingAccount.objects.get(user=self.receive_user.pk)
        pocket_admin = PocketAdmin.objects.all().first()

        if self.plan.balance >= (self.amount * 1.03):
            
            pocket_admin.amount = self.amount * 0.03
            pocket_admin.save()
            self.plan.balance -= (self.amount * 1.03)
            self.plan.save()
            account_receive_user.amount += self.amount
            account_receive_user.save()

        elif account_send_user.amount >= (self.amount * 1.03) :
            pocket_admin.amount = self.amount * 0.03
            pocket_admin.save()

            account_send_user.amount -= self.amount * 1.03
            account_send_user.save()
             
            account_receive_user.amount += self.amount
            account_receive_user.save()
        else:
            # This should never happen if clean() is called properly
            raise ValidationError("Insufficient funds detected during save.")  
        
class Transaction(models.Model):
    TRANSACTION_TYPES = [
        ('withdrawal', 'Regular Savings'),
        ('', 'Irregular Savings'),
    ]
    user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='transaction'
    )
    type = models.CharField(
        max_length=100, 
        choices=TansactionType.choices
    )
    order_id = models.CharField(("Order id"), max_length=50,default=uuid.uuid4,unique=True)
    meta_data = models.JSONField(("Meta data"),null=True,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    status = models.CharField(('Status'),max_length=25,choices=Status.choices,default=Status.PENDING,blank=False)

class SavingAccount(models.Model):
    user = models.OneToOneField(
        User, 
        on_delete=models.CASCADE, 
        related_name='account'
    )
    amount = models.FloatField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class UserFee(models.Model):
    agent = models.ForeignKey(
        User, 
        on_delete=models.SET_NULL, 
        null=True, 
        related_name='agent_fee'
    )
    plan = models.OneToOneField(
        SavingPlans, 
        on_delete=models.CASCADE, 
        related_name='user_fee'
    )
    amount = models.FloatField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self,*args, **kwargs):
        super(UserFee, self).save(*args, **kwargs)
        admin_pocket = PocketAdmin.objects.all().first()
        admin_pocket.amount += self.amount
        admin_pocket.save()