from django.urls import path, reverse, include
from .views import *

urlpatterns = [
    path('',agent_space_view, name="agent_space"),  
    path('profile',profile, name="agent_profile"),
    path('transactions',transactions_view, name="agent_transactions"),
    path('notifications',notifications_view, name="agent_notifications"),    

    path('agent-info/create/', create_agent_info, name='create_agent_info'),
    path('agent-info/update/', update_agent_info, name='update_agent_info'),
    path('agent-info/', agent_info_detail, name='agent_info_detail'),
]
