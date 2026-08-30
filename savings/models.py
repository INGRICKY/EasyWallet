from django.db import models
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from datetime import timedelta
from itertools import chain
import datetime
import uuid
from django.db.models import F, Sum
User = get_user_model()


def get_or_create_system_admin_pocket():
    admin_pocket = PocketAdmin.objects.first()
    if admin_pocket is not None:
        return admin_pocket

    admin_user = User.objects.filter(
        models.Q(profile__type='SUPERADMIN') |
        models.Q(profile__type='ADMIN') |
        models.Q(is_superuser=True) |
        models.Q(is_staff=True)
    ).distinct().first()

    if admin_user is None:
        return None

    admin_pocket, _ = PocketAdmin.objects.get_or_create(
        user=admin_user,
        defaults={'amount': 0},
    )
    return admin_pocket


def credit_admin_pocket(amount, admin_user=None):
    amount = float(amount or 0)
    if amount <= 0:
        return None

    admin_pocket = None
    if admin_user is not None:
        admin_pocket, _ = PocketAdmin.objects.get_or_create(
            user=admin_user,
            defaults={'amount': 0},
        )
    else:
        admin_pocket = get_or_create_system_admin_pocket()

    if admin_pocket is None:
        raise ValidationError("No admin pocket is configured.")

    PocketAdmin.objects.filter(pk=admin_pocket.pk).update(amount=F('amount') + amount)
    admin_pocket.refresh_from_db(fields=['amount'])
    return admin_pocket


def credit_agent_pocket(agent_user, amount, admin_user=None):
    amount = float(amount or 0)
    if agent_user is None or amount <= 0:
        return None

    pocket = Pocket.objects.filter(agent=agent_user).first()
    if pocket is None:
        resolved_admin_user = admin_user
        if resolved_admin_user is None:
            admin_pocket = get_or_create_system_admin_pocket()
            resolved_admin_user = admin_pocket.user if admin_pocket is not None else None
        if resolved_admin_user is None:
            raise ValidationError("No admin user is available to create the agent pocket.")

        pocket, _ = Pocket.objects.get_or_create(
            agent=agent_user,
            defaults={'admin_user': resolved_admin_user, 'amount': 0},
        )

    Pocket.objects.filter(pk=pocket.pk).update(amount=F('amount') + amount)
    pocket.refresh_from_db(fields=['amount'])
    return pocket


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
    PAYROLL = 'PAYROLL', ("Payroll")


class PayrollStatus(models.TextChoices):
    GENERATED = 'GENERATED', ("Generated")
    PAID = 'PAID', ("Paid")


class PayrollRole(models.TextChoices):
    AGENT = 'AGENT', ("Agent")
    ADMIN = 'ADMIN', ("Admin")


class PayrollEventType(models.TextChoices):
    BOOK_ACTIVATION = 'BOOK_ACTIVATION', ("Book activation")
    DEPOSIT = 'DEPOSIT', ("Deposit")
    WITHDRAWAL = 'WITHDRAWAL', ("Withdrawal")
    TRANSFER = 'TRANSFER', ("Transfer")
        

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


class PlanConfiguration(models.Model):
    plan_type = models.CharField(max_length=150, unique=True)
    savings_type = models.CharField(max_length=20, choices=SAVINGS_TYPE_CHOICES)
    amount = models.PositiveIntegerField(help_text="Montant journalier du plan en HTG")
    book_price = models.PositiveIntegerField(default=0, help_text="Prix du carnet en HTG")
    duration_days = models.PositiveIntegerField(help_text="Duree du plan en jours")
    agent_gain_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    admin_gain_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    agent_activation_payroll_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    agent_deposit_payroll_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    agent_withdrawal_payroll_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    agent_transfer_payroll_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    admin_activation_payroll_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    admin_deposit_payroll_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    admin_withdrawal_payroll_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    admin_transfer_payroll_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    easywallet_to_gourde_rate = models.PositiveIntegerField(default=5, help_text="1 HTG = X gourdes")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["plan_type"]

    def __str__(self):
        return f"{self.plan_type} - {self.amount} HTG / {self.duration_days} jours"

    def clean(self):
        if self.amount <= 0:
            raise ValidationError({"amount": "Le montant du plan doit etre superieur a zero."})
        if self.book_price < 0:
            raise ValidationError({"book_price": "Le prix du carnet ne peut pas etre negatif."})
        if self.duration_days <= 0:
            raise ValidationError({"duration_days": "La duree du plan doit etre superieure a zero."})
        if self.agent_gain_percentage < 0 or self.agent_gain_percentage > 100:
            raise ValidationError({"agent_gain_percentage": "Le pourcentage agent doit etre entre 0 et 100."})
        if self.admin_gain_percentage < 0 or self.admin_gain_percentage > 100:
            raise ValidationError({"admin_gain_percentage": "Le pourcentage admin doit etre entre 0 et 100."})
        if (self.agent_gain_percentage + self.admin_gain_percentage) > 100:
            raise ValidationError("La somme des pourcentages agent et admin ne peut pas depasser 100%.")
        if self.easywallet_to_gourde_rate <= 0:
            raise ValidationError({"easywallet_to_gourde_rate": "La valeur d'un HTG en gourdes doit etre superieure a zero."})
        payroll_pairs = [
            ('activation', 'agent_activation_payroll_percentage', 'admin_activation_payroll_percentage', self.agent_activation_payroll_percentage, self.admin_activation_payroll_percentage),
            ('depot', 'agent_deposit_payroll_percentage', 'admin_deposit_payroll_percentage', self.agent_deposit_payroll_percentage, self.admin_deposit_payroll_percentage),
            ('retrait', 'agent_withdrawal_payroll_percentage', 'admin_withdrawal_payroll_percentage', self.agent_withdrawal_payroll_percentage, self.admin_withdrawal_payroll_percentage),
            ('virement', 'agent_transfer_payroll_percentage', 'admin_transfer_payroll_percentage', self.agent_transfer_payroll_percentage, self.admin_transfer_payroll_percentage),
        ]
        for event_label, agent_field, admin_field, agent_value, admin_value in payroll_pairs:
            if agent_value < 0 or agent_value > 100:
                raise ValidationError({agent_field: "Le pourcentage agent doit etre entre 0 et 100."})
            if admin_value < 0 or admin_value > 100:
                raise ValidationError({admin_field: "Le pourcentage admin doit etre entre 0 et 100."})
            if (agent_value + admin_value) > 100:
                raise ValidationError(f"La somme des pourcentages payroll agent/admin pour {event_label} ne peut pas depasser 100%.")

class SavingPlans(models.Model):
   
    AMOUNT_CHOICES = [(i, str(i)) for i in range(5, 1001, 5)] 
    
    user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='savings_plans'
    )
    plan_configuration = models.ForeignKey(
        PlanConfiguration,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='saving_plans'
    )
    plan_type = models.CharField(max_length=150, blank=True, default="")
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
    book_price = models.PositiveIntegerField(default=0)
    agent_gain_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    admin_gain_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    agent_activation_payroll_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    agent_deposit_payroll_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    agent_withdrawal_payroll_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    agent_transfer_payroll_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    admin_activation_payroll_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    admin_deposit_payroll_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    admin_withdrawal_payroll_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    admin_transfer_payroll_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    easywallet_to_gourde_rate = models.PositiveIntegerField(default=5)
    created_at = models.DateTimeField(auto_now_add=True)
    end_at = models.DateTimeField(blank=True,null=True)
    start_at = models.DateTimeField(blank=True,null=True)
    is_active = models.BooleanField(default=False)
    is_end = models.BooleanField(default=False)
    balance = models.FloatField(default=0)

    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        label = self.plan_type or self.get_savings_type_display()
        return f"Plan {self.pk}, {label}, {self.amount}/{self.period} - {self.user}"

    @property
    def total_target_amount(self):
        if self.savings_type == 'irregular':
            return self.amount * self.period
        return self.amount * self.period
    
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
        if self.savings_type == 'irregular':
            latest_deposit = Deposit.objects.filter(plan=self.pk).order_by('-created_at', '-pk').first()
            return latest_deposit.amount if latest_deposit else 0
        deposits = Deposit.objects.filter(plan=self.pk)
        return sum((deposit.amount or 0) * (deposit.payment_times or 0) for deposit in deposits)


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
        self.full_clean()

        if self.pk:
            return super(Withdrawal, self).save(*args, **kwargs)

        if self.plan.user_id != self.user_id:
            raise ValidationError("Le plan selectionne n'appartient pas a cet utilisateur.")

        if self.pocket.agent_id != self.agent_id:
            raise ValidationError("Le compte agent selectionne n'appartient pas a cet agent.")

        if self.amount <= 0:
            raise ValidationError("Le montant du retrait doit etre superieur a zero.")
        super(Withdrawal, self).save(*args, **kwargs)
                    



    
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
            pocket_admin.amount += self.amount * 0.03
            pocket_admin.save(update_fields=["amount"])
            self.plan.balance -= (self.amount * 1.03)
            self.plan.save()
            account_receive_user.amount += self.amount
            account_receive_user.save()

        elif account_send_user.amount >= (self.amount * 1.03) :
            pocket_admin.amount += self.amount * 0.03
            pocket_admin.save(update_fields=["amount"])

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
    sender = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sent_transactions'
    )
    recipient = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='received_transactions'
    )
    type = models.CharField(
        max_length=100, 
        choices=TansactionType.choices
    )
    transaction_code = models.CharField(max_length=32, unique=True, blank=True, null=True)
    order_id = models.CharField(("Order id"), max_length=50,default=uuid.uuid4,unique=True)
    meta_data = models.JSONField(("Meta data"),null=True,blank=True)
    risk_flags = models.JSONField(default=list, blank=True)
    risk_score = models.PositiveSmallIntegerField(default=0)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    location_accuracy = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    status = models.CharField(('Status'),max_length=25,choices=Status.choices,default=Status.PENDING,blank=False)

    class Meta:
        ordering = ['-created_at', '-pk']

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        if self.sender_id is None and self.user_id:
            self.sender_id = self.user_id
        if self.recipient_id is None and self.user_id:
            self.recipient_id = self.user_id
        super().save(*args, **kwargs)
        if is_new and not self.transaction_code:
            type_prefix = (self.type or 'TXN')[:3].upper()
            date_prefix = timezone.localtime(self.created_at).strftime('%Y%m%d') if self.created_at else timezone.now().strftime('%Y%m%d')
            self.transaction_code = f"{type_prefix}-{date_prefix}-{self.pk:06d}"
            super().save(update_fields=['transaction_code'])

    def _user_label(self, user):
        if user is None:
            return "Systeme"
        return user.get_full_name() or user.email

    @property
    def sender_display(self):
        return self._user_label(self.sender)

    @property
    def recipient_display(self):
        return self._user_label(self.recipient)

    def _employee_actor(self):
        candidates = [self.sender, self.recipient, self.user]
        for candidate in candidates:
            if candidate is None:
                continue
            profile = getattr(candidate, "profile", None)
            if profile is None:
                continue
            if getattr(profile, "employee_status", "") or getattr(profile, "type", "") == "AGENT":
                return candidate
        return None

    @property
    def employee_actor_display(self):
        employee = self._employee_actor()
        if employee is None:
            meta_data = self.meta_data or {}
            for payload_key in ("deposit_dict", "withdrawal_dict", "transfer_dict", "payroll_dict"):
                payload = meta_data.get(payload_key, {}) or {}
                fallback_label = payload.get("agent_label") or payload.get("admin_label")
                if fallback_label:
                    return fallback_label
            return "-"
        profile = getattr(employee, "profile", None)
        poste = profile.get_employee_status_display() if profile and getattr(profile, "employee_status", "") else "Employe"
        return f"{self._user_label(employee)} ({poste})"

    @property
    def amount_value(self):
        meta_data = self.meta_data or {}
        for payload_key in ("deposit_dict", "withdrawal_dict", "transfer_dict", "payroll_dict"):
            payload = meta_data.get(payload_key, {}) or {}
            amount = payload.get("batch_total_amount", payload.get("amount"))
            if amount not in (None, ""):
                try:
                    return float(amount)
                except (TypeError, ValueError):
                    continue
        return 0.0

    @property
    def amount_label(self):
        amount = self.amount_value
        if int(amount) == amount:
            amount = int(amount)
        return f"{amount} HTG"

    @property
    def history_entries(self):
        raw_history = list((self.meta_data or {}).get("history") or [])
        if not raw_history:
            raw_history = [{
                "label": "Transaction creee",
                "details": "",
                "actor": self._user_label(self.user),
                "status": self.get_status_display(),
                "at": (self.created_at or timezone.now()).isoformat(),
            }]

        history_entries = []
        for item in raw_history:
            entry_datetime = item.get("at")
            parsed_datetime = parse_datetime(entry_datetime) if isinstance(entry_datetime, str) else None
            parsed_datetime = parsed_datetime or self.updated_at or self.created_at or timezone.now()
            history_entries.append({
                "label": item.get("label", "Mise a jour"),
                "details": item.get("details", ""),
                "actor": item.get("actor", self._user_label(self.user)),
                "status": item.get("status", self.get_status_display()),
                "display_at": timezone.localtime(parsed_datetime).strftime("%Y-%m-%d %H:%M"),
            })
        return history_entries

    def append_history(self, label, actor=None, details="", status=None):
        meta_data = dict(self.meta_data or {})
        history = list(meta_data.get("history") or [])
        history.append({
            "label": label,
            "details": details,
            "actor": self._user_label(actor) if actor is not None else self._user_label(self.user),
            "status": self.get_status_display() if status is None else dict(Status.choices).get(status, status),
            "at": timezone.now().isoformat(),
        })
        meta_data["history"] = history
        self.meta_data = meta_data

        update_fields = ["meta_data", "updated_at"]
        if status is not None and self.status != status:
            self.status = status
            update_fields.append("status")
        self.save(update_fields=update_fields)


class AgentPayroll(models.Model):
    agent = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='payrolls'
    )
    admin_user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='generated_agent_payrolls'
    )
    activation_count = models.PositiveIntegerField(default=0)
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=PayrollStatus.choices, default=PayrollStatus.GENERATED)
    source_meta = models.JSONField(default=dict, blank=True)
    auto_generated = models.BooleanField(default=True)
    credited_to_agent = models.BooleanField(default=False)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-pk']

    def __str__(self):
        return f"Payroll {self.pk} - {self.agent} - {self.amount}"


class PayrollEntry(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='payroll_entries'
    )
    role = models.CharField(max_length=20, choices=PayrollRole.choices)
    event_type = models.CharField(max_length=30, choices=PayrollEventType.choices)
    plan = models.ForeignKey(
        SavingPlans,
        on_delete=models.CASCADE,
        related_name='payroll_entries'
    )
    transaction = models.ForeignKey(
        'Transaction',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='payroll_entries'
    )
    payroll = models.ForeignKey(
        'AgentPayroll',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='entries'
    )
    source_user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='generated_payroll_entries'
    )
    base_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    payroll_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    payroll_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    auto_generated = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-pk']

    def __str__(self):
        return f"{self.role} {self.event_type} - {self.user} - {self.payroll_amount}"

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
    payroll = models.ForeignKey(
        'AgentPayroll',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='user_fees'
    )
    amount = models.FloatField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self,*args, **kwargs):
        is_create = self.pk is None
        if is_create and get_or_create_system_admin_pocket() is None:
            raise ValidationError("No admin pocket is configured.")
        super(UserFee, self).save(*args, **kwargs)
        if is_create:
            credit_admin_pocket(self.amount)

class PassbookPrintedEntry(models.Model):
    """Tracks individual physical passbook lines already confirmed as printed.

    A transaction can generate several passbook lines (for example one deposit
    covering several contractual days), so transaction + entry_index is the
    stable identity of a printed line.
    """
    plan = models.ForeignKey(SavingPlans, on_delete=models.CASCADE, related_name='printed_passbook_entries')
    transaction = models.ForeignKey(Transaction, on_delete=models.CASCADE, related_name='printed_passbook_entries')
    entry_index = models.PositiveIntegerField(default=0)
    printed_at = models.DateTimeField(auto_now_add=True)
    printed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='passbook_lines_printed')

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['plan', 'transaction', 'entry_index'], name='uniq_passbook_printed_line')
        ]
        ordering = ['printed_at', 'pk']

class PassbookPrinterSettings(models.Model):
    """Per-operator calibration for physical passbook printers (values in mm)."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='passbook_printer_settings')
    page_width_mm = models.DecimalField(max_digits=6, decimal_places=2, default=148)
    page_height_mm = models.DecimalField(max_digits=6, decimal_places=2, default=105)
    top_offset_mm = models.DecimalField(max_digits=6, decimal_places=2, default=12)
    left_offset_mm = models.DecimalField(max_digits=6, decimal_places=2, default=8)
    right_margin_mm = models.DecimalField(max_digits=6, decimal_places=2, default=6)
    bottom_margin_mm = models.DecimalField(max_digits=6, decimal_places=2, default=6)
    row_height_mm = models.DecimalField(max_digits=5, decimal_places=2, default=7)
    rows_per_page = models.PositiveSmallIntegerField(default=10)
    font_size_pt = models.DecimalField(max_digits=4, decimal_places=1, default=7.5)
    show_print_header = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Calibration imprimante livret'
        verbose_name_plural = 'Calibrations imprimante livret'

    def __str__(self):
        return f"Calibration livret - {self.user}"
