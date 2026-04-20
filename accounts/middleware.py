from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect
from django.urls import Resolver404, resolve, reverse
from django.utils.translation import check_for_language
from django.utils.translation import get_language_from_path
from django.utils.translation import activate

from admins.models import SiteSettings
from .models import ProfileType


class UserTypeMiddleware:
    protected_routes = {
        "home": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "home"},
        "profile": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN]},
        "edit_profile": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN]},
        "change_password": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN]},
        "transactions": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "transactions"},
        "notifications": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "notifications"},
        "chat": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "chat"},
        "chat_messages_api": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "chat"},
        "chat_send_api": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "chat"},
        "site_documents": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "documents"},
        "agent_space": {"roles": [ProfileType.AGENT, ProfileType.SUPERADMIN], "section": "agent_space"},
        "agent_profile": {"roles": [ProfileType.AGENT, ProfileType.SUPERADMIN], "section": "agent_space"},
        "agent_transactions": {"roles": [ProfileType.AGENT, ProfileType.SUPERADMIN], "section": "transactions"},
        "agent_notifications": {"roles": [ProfileType.AGENT, ProfileType.SUPERADMIN], "section": "notifications"},
        "create_agent_info": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.SUPERADMIN]},
        "update_agent_info": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.SUPERADMIN]},
        "agent_info_detail": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.SUPERADMIN]},
        "admin_space": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_space"},
        "user_list": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_users"},
        "admin_user_detail": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_users"},
        "agent_list": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_agents"},
        "pocket_list": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_pockets"},
        "create_pocket": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_pockets"},
        "fund_pocket": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_pockets"},
        "pocket_admin_list": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_pockets"},
        "pocket_admin_create": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_pockets"},
        "pocket_admin_update": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_pockets"},
        "pocket_admin_delete": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_pockets"},
        "pocket_create": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_pockets"},
        "pocket_update": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_pockets"},
        "pocket_delete": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_pockets"},
        "transaction_list": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_transactions"},
        "manage_plan_configurations": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_plans"},
        "manage_home_banners": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_settings"},
        "delete_home_banner": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_settings"},
        "site_settings": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_settings"},
        "report_list": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_reports"},
        "admin_notifications": {"roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_space"},
        "saving_plans_list": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "home"},
        "saving_plans_create": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "home"},
        "saving_plans_update": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "home"},
        "saving_plans_delete": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "home"},
        "withdrawal_create": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "withdrawals"},
        "api_agent_lookup": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "withdrawals"},
        "api_withdrawable_days": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "withdrawals"},
        "transfer_list": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "transactions"},
        "transfer_create": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "transactions"},
        "transfer_update": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "transactions"},
        "transfer_delete": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "transactions"},
        "api_available_plans": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "transactions"},
        "api_plan_detail": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "transactions"},
        "api_plan_deposits": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "transactions"},
        "deposit_create": {"roles": [ProfileType.AGENT, ProfileType.SUPERADMIN], "section": "agent_space"},
        "pay_plan_book": {"roles": [ProfileType.AGENT, ProfileType.SUPERADMIN], "section": "agent_space"},
        "api_deposit_users": {"roles": [ProfileType.AGENT, ProfileType.SUPERADMIN], "section": "agent_space"},
        "api_user_plans": {"roles": [ProfileType.AGENT, ProfileType.SUPERADMIN], "section": "agent_space"},
        "deposit_list": {"roles": [ProfileType.AGENT, ProfileType.SUPERADMIN], "section": "agent_space"},
        "deposit_update": {"roles": [ProfileType.AGENT, ProfileType.SUPERADMIN], "section": "agent_space"},
        "deposit_delete": {"roles": [ProfileType.AGENT, ProfileType.SUPERADMIN], "section": "agent_space"},
        "withdrawal_list": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "withdrawals"},
        "withdrawal_update": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "withdrawals"},
        "withdrawal_delete": {"roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "withdrawals"},
    }
    protected_paths = (
        {"path": "/home", "roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "home"},
        {"path": "/accounts/transactions", "roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "transactions"},
        {"path": "/accounts/notifications", "roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "notifications"},
        {"path": "/accounts/chat", "roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "chat"},
        {"path": "/accounts/documents", "roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "documents"},
        {"path": "/savings/withdrawal/create", "roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "withdrawals"},
        {"path": "/savings/withdrawal", "roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "withdrawals"},
        {"path": "/savings/transfer", "roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "transactions"},
        {"path": "/savings/deposit", "roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "transactions"},
        {"path": "/savings/saving-plans", "roles": [ProfileType.USER, ProfileType.AGENT, ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "home"},
        {"path": "/agent/", "roles": [ProfileType.AGENT, ProfileType.SUPERADMIN], "section": "agent_space"},
        {"path": "/accounts/admin-space", "roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_space"},
        {"path": "/admins/user", "roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_users"},
        {"path": "/admins/agent", "roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_agents"},
        {"path": "/admins/pocket", "roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_pockets"},
        {"path": "/admins/create_pocket", "roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_pockets"},
        {"path": "/admins/fund_pocket", "roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_pockets"},
        {"path": "/admins/transaction", "roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_transactions"},
        {"path": "/admins/report", "roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_reports"},
        {"path": "/admins/settings", "roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_settings"},
        {"path": "/admins/home-banners", "roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_settings"},
        {"path": "/admins/plans", "roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_plans"},
        {"path": "/admins/notifications", "roles": [ProfileType.ADMIN, ProfileType.SUPERADMIN], "section": "admin_space"},
    )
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

    def __init__(self, get_response):
        self.get_response = get_response

    def _normalize_path(self, path):
        language = get_language_from_path(path)
        if language:
            prefix = f'/{language}'
            if path == prefix:
                return '/'
            if path.startswith(prefix + '/'):
                return path[len(prefix):]
        return path

    def _matches_protected_path(self, current_path, protected_path):
        if current_path == protected_path:
            return True
        if protected_path.endswith('/'):
            return current_path.startswith(protected_path)
        return current_path.startswith(protected_path + '/')

    def _fallback_redirect(self, user):
        profile = getattr(user, "profile", None)
        for section in getattr(profile, "effective_access_sections", []):
            route_name = self.section_route_map.get(section)
            if route_name:
                return reverse(route_name)

        profile_type = getattr(profile, "type", None)
        if profile_type in {ProfileType.ADMIN, ProfileType.SUPERADMIN}:
            return reverse("admin_space")
        if profile_type == ProfileType.AGENT:
            return reverse("agent_space")
        return reverse("profile")

    def _set_login_error_and_redirect(self, request, message_text, current_path):
        logout(request)
        request.session["login_error"] = message_text
        return redirect(reverse("account_login") + f"?next={current_path}")

    def _apply_language_preference(self, request):
        language_from_path = get_language_from_path(request.path_info)
        selected_language = language_from_path or ""

        if not selected_language:
            cookie_language = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME, "") or ""
            if cookie_language and check_for_language(cookie_language):
                selected_language = cookie_language

        if not selected_language and getattr(request, "user", None) and request.user.is_authenticated:
            selected_language = getattr(getattr(request.user, "profile", None), "preferred_language", "") or ""

        if not selected_language:
            selected_language = SiteSettings.get_solo().default_language or settings.LANGUAGE_CODE

        activate(selected_language)
        request.LANGUAGE_CODE = selected_language

        if getattr(request, "user", None) and request.user.is_authenticated:
            profile = getattr(request.user, "profile", None)
            if profile and profile.preferred_language != selected_language:
                profile.preferred_language = selected_language
                profile.save(update_fields=["preferred_language"])

    def __call__(self, request):
        self._apply_language_preference(request)

        if request.user.is_authenticated:
            current_path = self._normalize_path(request.path_info)
            profile = getattr(request.user, "profile", None)
            route_name = ""
            try:
                route_name = resolve(request.path_info).view_name or ""
            except Resolver404:
                route_name = getattr(getattr(request, "resolver_match", None), "view_name", "")

            if profile is None:
                return redirect(reverse("account_login"))

            if profile.is_blocked or not request.user.is_active:
                return self._set_login_error_and_redirect(
                    request,
                    "Votre compte est temporairement bloque. Veuillez contacter l'administration.",
                    current_path,
                )

            route_rule = self.protected_routes.get(route_name)
            if route_rule:
                if profile.type not in route_rule["roles"]:
                    return self._set_login_error_and_redirect(
                        request,
                        "Vous ne disposez pas des privileges requis. Veuillez vous connecter avec le type de compte approprie.",
                        current_path,
                    )

                required_section = route_rule.get("section")
                if required_section and required_section not in profile.effective_access_sections:
                    messages.error(
                        request,
                        "Votre compte n'a pas acces a cette page. Veuillez contacter un administrateur.",
                    )
                    return redirect(self._fallback_redirect(request.user))
            else:
                for rule in self.protected_paths:
                    if not self._matches_protected_path(current_path, rule["path"]):
                        continue

                    if profile.type not in rule["roles"]:
                        return self._set_login_error_and_redirect(
                            request,
                            "Vous ne disposez pas des privileges requis. Veuillez vous connecter avec le type de compte approprie.",
                            current_path,
                        )

                    required_section = rule.get("section")
                    if required_section and required_section not in profile.effective_access_sections:
                        messages.error(
                            request,
                            "Votre compte n'a pas acces a cette page. Veuillez contacter un administrateur.",
                        )
                        return redirect(self._fallback_redirect(request.user))

                    break
        else:
            route_name = getattr(getattr(request, "resolver_match", None), "view_name", "")
            if route_name != "account_login":
                request.session.pop("login_error", None)

        return self.get_response(request)
