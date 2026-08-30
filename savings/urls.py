from django.urls import path
from . import views

urlpatterns = [
    # PocketAdmin URLs
    path('pocket-admin/', views.pocket_admin_list, name='pocket_admin_list'),
    path('pocket-admin/create/', views.pocket_admin_create, name='pocket_admin_create'),
    path('pocket-admin/update/<int:pk>/', views.pocket_admin_update, name='pocket_admin_update'),
    path('pocket-admin/delete/<int:pk>/', views.pocket_admin_delete, name='pocket_admin_delete'),
    
    # Pocket URLs
    path('pocket/create/', views.pocket_create, name='pocket_create'),
    path('pocket/update/<int:pk>/', views.pocket_update, name='pocket_update'),
    path('pocket/delete/<int:pk>/', views.pocket_delete, name='pocket_delete'),
    # path('pocket/', views.create_pocket, name='create_pocket'),

    
    # SavingPlans URLs
    path('saving-plans/', views.saving_plans_list, name='saving_plans_list'),
    path('saving-plans/create/', views.saving_plans_create, name='saving_plans_create'),
    path('saving-plans/<int:pk>/passbook/', views.saving_plan_passbook, name='saving_plan_passbook'),
    path('saving-plans/passbook/print-history/', views.passbook_print_history, name='passbook_print_history'),
    path('saving-plans/passbook/calibration/', views.passbook_printer_calibration, name='passbook_printer_calibration'),
    path('saving-plans/<int:pk>/passbook/confirm-print/', views.saving_plan_passbook_confirm_print, name='saving_plan_passbook_confirm_print'),
    path('saving-plans/update/<int:pk>/', views.saving_plans_update, name='saving_plans_update'),
    path('saving-plans/delete/<int:pk>/', views.saving_plans_delete, name='saving_plans_delete'),
    
    # Deposit URLs
    path('deposit/', views.deposit_list, name='deposit_list'),
    path('deposit/create/', views.deposit_create, name='deposit_create'),
    path('deposit/pay-book/', views.pay_plan_book, name='pay_plan_book'),
    path('deposit/update/<int:pk>/', views.deposit_update, name='deposit_update'),
    path('deposit/delete/<int:pk>/', views.deposit_delete, name='deposit_delete'),
    
    # Withdrawal URLs
    path('withdrawal/', views.withdrawal_list, name='withdrawal_list'),
    path('withdrawal/create/', views.withdrawal_create, name='withdrawal_create'),
    path('withdrawal/update/<int:pk>/', views.withdrawal_update, name='withdrawal_update'),
    path('withdrawal/delete/<int:pk>/', views.withdrawal_delete, name='withdrawal_delete'),
    
    # Transfer URLs
    path('transfer/', views.transfer_list, name='transfer_list'),
    path('transfer/create/', views.transfer_create, name='transfer_create'),
    path('transfer/update/<int:pk>/', views.transfer_update, name='transfer_update'),
    path('transfer/delete/<int:pk>/', views.transfer_delete, name='transfer_delete'),


    path('deposit/users/', views.api_deposit_users, name='api_deposit_users'),
    path('deposit/users/<int:user_id>/plans/', views.api_user_plans, name='api_user_plans'),
    path('available-plans/', views.api_available_plans, name='api_available_plans'),
    path('plans/<int:plan_id>/', views.api_plan_detail, name='api_plan_detail'),
    path('plans/<int:plan_id>/deposits/', views.api_plan_deposits, name='api_plan_deposits'),
    path('plans/<int:plan_id>/withdrawable-days/', views.api_withdrawable_days, name='api_withdrawable_days'),
    path('agents/lookup/', views.api_agent_lookup, name='api_agent_lookup'),
]
