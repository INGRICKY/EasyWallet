from django.urls import path, reverse, include
from .views import *

urlpatterns = [
    path('deposit',deposit_view, name="deposit"),
    
]
