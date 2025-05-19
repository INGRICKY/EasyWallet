from django.urls import path, reverse, include
from .views import *
from django.urls import path
from . import views

urlpatterns = [
    # PocketAdmin URLs
    path('pocket-admin/', views.pocket_admin_list, name='pocket_admin_list'),
    path('pocket-admin/create/', views.pocket_admin_create, name='pocket_admin_create'),
    path('pocket-admin/update/<int:pk>/', views.pocket_admin_update, name='pocket_admin_update'),
    path('pocket-admin/delete/<int:pk>/', views.pocket_admin_delete, name='pocket_admin_delete'),
    
    # Pocket URLs
    path('pocket/', views.pocket_list, name='pocket_list'),
    path('pocket/create/', views.pocket_create, name='pocket_create'),
    path('pocket/update/<int:pk>/', views.pocket_update, name='pocket_update'),
    path('pocket/delete/<int:pk>/', views.pocket_delete, name='pocket_delete'),
    

    # DISPLAY list
    path('pocket/', views.pocket_list, name='pocket_list'),
     path('user/', views.user_list, name='user_list'),
     path('agent/', views.agent_list, name='agent_list'),
    path('transaction/', views.transaction_list, name='transaction_list'),
    
    # SavingPlans URLs
    path('saving-plans/', views.saving_plans_list, name='saving_plans_list'),
    path('saving-plans/create/', views.saving_plans_create, name='saving_plans_create'),
    path('saving-plans/update/<int:pk>/', views.saving_plans_update, name='saving_plans_update'),
    path('saving-plans/delete/<int:pk>/', views.saving_plans_delete, name='saving_plans_delete'),
    
    # Deposit URLs
    path('deposit/', views.deposit_list, name='deposit_list'),
    path('deposit/create/', views.deposit_create, name='deposit_create'),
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
]

