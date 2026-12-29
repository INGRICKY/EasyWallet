from django.urls import path

from . import views


urlpatterns = [
    path("", views.device_dashboard, name="device_dashboard"),
    path("api/preferences/", views.save_workstation_preference, name="device_preference_api"),
    path("api/passbook/<int:plan_id>/jobs/", views.create_passbook_job, name="device_passbook_job_create"),
    path("api/jobs/<uuid:job_id>/", views.update_device_job, name="device_job_update"),
    path("api/jobs/<uuid:job_id>/confirm/", views.confirm_passbook_device_job, name="device_passbook_job_confirm"),
]

