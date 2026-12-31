"""Render-only URL configuration, with a database readiness check."""
from django.db import DatabaseError, connection
from django.http import HttpResponse
from django.urls import path
from django.views.decorators.http import require_GET

from .urls import urlpatterns as application_patterns


@require_GET
def healthz(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        return HttpResponse("unavailable", status=503, content_type="text/plain")
    return HttpResponse("ok", content_type="text/plain")


urlpatterns = [path("healthz/", healthz, name="render-healthz"), *application_patterns]
# urlconf error handlers are not inherited by list concatenation.
from .urls import handler400, handler403, handler404, handler500  # noqa: E402,F401
