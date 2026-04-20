from allauth.account.adapter import DefaultAccountAdapter
from django.conf import settings
from django.utils.http import url_has_allowed_host_and_scheme
from django.urls import reverse

from .models import ProfileType


class CustomAccountAdapter(DefaultAccountAdapter):
    section_route_map = {
        "home": "home",
        "transactions": "transactions",
        "notifications": "notifications",
        "withdrawals": "withdrawal_create",
        "chat": "chat",
        "documents": "site_documents",
        "agent_space": "agent_space",
        "admin_space": "admin_space",
        "admin_users": "user_list",
        "admin_agents": "agent_list",
        "admin_pockets": "pocket_list",
        "admin_transactions": "transaction_list",
        "admin_reports": "report_list",
        "admin_settings": "site_settings",
        "admin_plans": "manage_plan_configurations",
    }

    def get_login_redirect_url(self, request):
        next_url = request.POST.get("next") or request.GET.get("next")
        allowed_hosts = {request.get_host()} | set(settings.ALLOWED_HOSTS)
        if next_url and url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts=allowed_hosts,
        ):
            return next_url

        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return reverse("home")

        profile = getattr(user, "profile", None)
        if profile is None:
            return reverse("home")

        profile_type = getattr(profile, "type", None)
        if profile_type in {ProfileType.ADMIN, ProfileType.SUPERADMIN}:
            return reverse("admin_space")
        if profile_type == ProfileType.AGENT:
            return reverse("agent_space")

        for section in getattr(profile, "effective_access_sections", []):
            route_name = self.section_route_map.get(section)
            if route_name:
                return reverse(route_name)

        return reverse("home")
