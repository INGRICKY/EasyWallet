from django.urls import path

from . import views


urlpatterns = [
    path("switch/", views.enterprise_switch, name="enterprise_switch"),
]

