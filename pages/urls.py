from django.urls import path, reverse, include
from .views import *

urlpatterns = [
    path('',home,name="home")
]