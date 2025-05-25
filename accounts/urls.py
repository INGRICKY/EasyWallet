from django.urls import path, reverse, include
from .views import *

urlpatterns = [
    path('', include('allauth.urls')),
    path('profile',profile, name="profile"),
    path('edit_profile/', edit_profile, name='edit_profile'),
    
    path('change-password/', change_password, name='change_password'),
    path('transactions',transactions_view, name="transactions"),
    path('notifications',notifications_view, name="notifications"),    
    path('agent-space',agent_space_view, name="agent_space"),  
    path('admin-space',admin_space_view, name="admin_space"),  
]
