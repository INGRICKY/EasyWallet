from django.urls import path, reverse, include
from .views import *

urlpatterns = [
    path('',welcome_page,name="welcome_page"),
    path('home/',home,name="home"),
]