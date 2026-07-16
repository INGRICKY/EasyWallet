from django.urls import path, include
from .views import *

urlpatterns = [
    path('', include('allauth.urls')),
    path('profile',profile, name="profile"),
    path('edit_profile/', edit_profile, name='edit_profile'),
    
    path('change-password/', change_password, name='change_password'),
    path('transactions',transactions_view, name="transactions"),
    path('search/', global_search_view, name='global_search'),
    path('notifications',notifications_view, name="notifications"),
    path('subscriptions/', subscriptions_view, name='subscriptions'),
    path('chat/', chat_view, name='chat'),
    path('chat/messages/<int:user_id>/', chat_messages_api, name='chat_messages_api'),
    path('chat/send/', chat_send_api, name='chat_send_api'),
    path('documents/', site_documents_view, name='site_documents'),
    path('agent-space',agent_space_view, name="agent_space"),
    path('admin-space',admin_space_view, name="admin_space"),
]
