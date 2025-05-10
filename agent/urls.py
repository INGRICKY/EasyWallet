from django.urls import path, reverse, include
from .views import *

urlpatterns = [
    path('',agent_space_view, name="agent_space"),  
    path('profile',profile, name="agent_profile"),
    path('transactions',transactions_view, name="agent_transactions"),
    path('notifications',notifications_view, name="agent_notifications"),    
]
