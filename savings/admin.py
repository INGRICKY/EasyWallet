# vim: set fileencoding=utf-8 :
from django.contrib import admin

import savings.models as models


class PocketAdminAdmin(admin.ModelAdmin):

    list_display = ('id', 'user', 'amount', 'created_at')
    list_filter = ('user', 'created_at', 'id', 'amount')
    date_hierarchy = 'created_at'


class PocketAdmin(admin.ModelAdmin):

    list_display = ('id', 'admin_user', 'agent', 'amount', 'created_at')
    list_filter = ('admin_user', 'agent', 'created_at', 'id', 'amount')
    date_hierarchy = 'created_at'


class SavingPlansAdmin(admin.ModelAdmin):

    list_display = (
        'id',
        'user',
        'plan_configuration',
        'plan_type',
        'savings_type',
        'period',
        'amount',
        'book_price',
        'agent_gain_percentage',
        'admin_gain_percentage',
        'easywallet_to_gourde_rate',
        'created_at',
        'end_at',
        'start_at',
        'is_active',
        'is_end',
        'balance',
    )
    list_filter = (
        'user',
        'plan_configuration',
        'created_at',
        'end_at',
        'start_at',
        'is_active',
        'is_end',
        'id',
        'plan_type',
        'savings_type',
        'period',
        'amount',
    )
    date_hierarchy = 'created_at'


class PlanConfigurationAdmin(admin.ModelAdmin):

    list_display = (
        'id',
        'plan_type',
        'savings_type',
        'amount',
        'book_price',
        'duration_days',
        'agent_gain_percentage',
        'admin_gain_percentage',
        'easywallet_to_gourde_rate',
        'is_active',
        'created_at',
        'updated_at',
    )
    list_filter = (
        'savings_type',
        'is_active',
        'created_at',
        'updated_at',
    )
    search_fields = ('plan_type',)
    date_hierarchy = 'created_at'


class DepositAdmin(admin.ModelAdmin):

    list_display = (
        'id',
        'plan',
        'pocket',
        'amount',
        'payment_times',
        'created_at',
    )
    list_filter = (
        'plan',
        'pocket',
        'created_at',
        'id',
        'amount',
        'payment_times',
    )
    date_hierarchy = 'created_at'


class WithdrawalAdmin(admin.ModelAdmin):

    list_display = ('id', 'agent', 'user', 'pocket', 'amount', 'created_at')
    list_filter = ('agent', 'user', 'pocket', 'created_at', 'id', 'amount')
    date_hierarchy = 'created_at'


class TransferAdmin(admin.ModelAdmin):

    list_display = (
        'id',
        'send_user',
        'receive_user',
        'amount',
        'created_at',
    )
    list_filter = ('send_user', 'receive_user', 'created_at', 'id', 'amount')
    date_hierarchy = 'created_at'


class TransactionAdmin(admin.ModelAdmin):

    list_display = (
        'id',
        'user',
        'type',
        'order_id',
        'meta_data',
        'created_at',
        'updated_at',
        'status',
    )
    list_filter = (
        'user',
        'created_at',
        'updated_at',
        'id',
        'type',
        'order_id',
        'meta_data',
        'status',
    )
    date_hierarchy = 'created_at'


class SavingAccountAdmin(admin.ModelAdmin):

    list_display = ('id', 'user', 'amount', 'created_at', 'updated_at')
    list_filter = ('user', 'created_at', 'updated_at', 'id', 'amount')
    date_hierarchy = 'created_at'


class UserFeeAdmin(admin.ModelAdmin):

    list_display = (
        'id',
        'agent',
        'plan',
        'amount',
        'created_at',
        'updated_at',
    )
    list_filter = (
        'agent',
        'plan',
        'created_at',
        'updated_at',
        'id',
        'amount',
    )
    date_hierarchy = 'created_at'


def _register(model, admin_class):
    if model in admin.site._registry:
        admin.site.unregister(model)
    admin.site.register(model, admin_class)


_register(models.PocketAdmin, PocketAdminAdmin)
_register(models.Pocket, PocketAdmin)
_register(models.PlanConfiguration, PlanConfigurationAdmin)
_register(models.SavingPlans, SavingPlansAdmin)
_register(models.Deposit, DepositAdmin)
_register(models.Withdrawal, WithdrawalAdmin)
_register(models.Transfer, TransferAdmin)
_register(models.Transaction, TransactionAdmin)
_register(models.SavingAccount, SavingAccountAdmin)
_register(models.UserFee, UserFeeAdmin)
