from django.urls import path, reverse, include
from .views import *

urlpatterns = [
    path('', include('allauth.urls')),
    path('profile',profile, name="profile"),
    path('transactions',transactions_view, name="transactions"),
    path('notifications',notifications_view, name="notifications")
]
