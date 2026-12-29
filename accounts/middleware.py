from django.shortcuts import redirect
from django.urls import resolve, Resolver404, reverse


ROUTE_SECTION_MAP = {
    "home": "home",
    "subscriptions": "subscriptions",
    "transactions": "transactions",
    "notifications": "notifications",
    "chat": "chat",
    "chat_messages_api": "chat",
    "chat_send_api": "chat",
    "site_documents": "documents",
    "agent_space": "agent_space",
    "deposit_create": "agent_space",
    "device_dashboard": "devices",
    "device_preference_api": "devices",
    "device_passbook_job_create": "devices",
    "device_job_update": "devices",
    "device_passbook_job_confirm": "devices",
}

LOGIN_REDIRECT_ROUTES = {"deposit_create"}


class SectionAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            route_name = getattr(getattr(request, "resolver_match", None), "url_name", None)
            if route_name is None:
                try:
                    route_name = resolve(request.path_info).url_name
                except Resolver404:
                    route_name = None

            required_section = ROUTE_SECTION_MAP.get(route_name)
            if required_section:
                profile = getattr(user, "profile", None)
                accessible_sections = set(getattr(profile, "effective_access_sections", []) or [])
                if required_section not in accessible_sections:
                    if route_name in LOGIN_REDIRECT_ROUTES:
                        return redirect(reverse("account_login"))
                    return redirect(reverse("home"))

        return self.get_response(request)
