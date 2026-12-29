from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .middleware import ACTIVE_ENTERPRISE_SESSION_KEY
from .models import Enterprise, EnterpriseMembership


@login_required
@require_POST
def enterprise_switch(request):
    try:
        enterprise_id = int(request.POST.get("enterprise_id", ""))
    except (TypeError, ValueError):
        raise PermissionDenied("Antrepriz sa a pa disponib.")

    enterprise = Enterprise.objects.filter(pk=enterprise_id, is_active=True).first()
    if enterprise is None:
        raise PermissionDenied("Antrepriz sa a pa disponib.")

    is_member = EnterpriseMembership.objects.filter(
        enterprise=enterprise,
        user=request.user,
        is_active=True,
    ).exists()
    if not request.user.is_superuser and not is_member:
        raise PermissionDenied("Ou pa gen akse nan antrepriz sa a.")

    request.session[ACTIVE_ENTERPRISE_SESSION_KEY] = enterprise.pk
    next_url = request.POST.get("next") or "/"
    if not url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        next_url = "/"
    return redirect(next_url)

