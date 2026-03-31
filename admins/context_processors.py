from accounts.models import ChatMessage, ProfileType
from django.conf import settings
from django.conf.locale import LANG_INFO
from savings.models import Pocket, PocketAdmin

from .models import SiteSettings


def global_site_context(request):
    site_settings = SiteSettings.get_solo()
    user = getattr(request, "user", None)
    profile = getattr(user, "profile", None) if user and user.is_authenticated else None
    resolved_appearance_mode = (
        getattr(profile, "preferred_appearance_mode", "") or site_settings.appearance_mode
    )
    resolved_language = (
        getattr(request, "LANGUAGE_CODE", "")
        or getattr(profile, "preferred_language", "")
        or site_settings.default_language
    )
    theme_palette = {
        "primary_color": getattr(profile, "preferred_primary_color", "") or site_settings.primary_color,
        "secondary_color": getattr(profile, "preferred_secondary_color", "") or site_settings.secondary_color,
        "heading_text_color": getattr(profile, "preferred_heading_text_color", "") or site_settings.heading_text_color,
        "body_text_color": getattr(profile, "preferred_body_text_color", "") or site_settings.body_text_color,
        "muted_text_color": getattr(profile, "preferred_muted_text_color", "") or site_settings.muted_text_color,
        "sidebar_background_color": site_settings.sidebar_background_color,
        "sidebar_text_color": getattr(profile, "preferred_sidebar_text_color", "") or site_settings.sidebar_text_color,
    }
    accessible_sections = list(getattr(profile, "effective_access_sections", [])) if profile else []
    context = {
        "site_settings": site_settings,
        "resolved_appearance_mode": resolved_appearance_mode,
        "resolved_language": resolved_language,
        "theme_palette": theme_palette,
        "accessible_sections": accessible_sections,
        "available_languages": [
            (code, LANG_INFO.get(code, {}).get("name_local") or str(label))
            for code, label in settings.LANGUAGES
        ],
        "chat_unread_count": 0,
        "admin_pocket_amount": 0,
        "agent_pocket_amount": 0,
    }

    if not user or not user.is_authenticated:
        return context

    context["chat_unread_count"] = ChatMessage.objects.filter(
        recipient=user,
        is_read=False,
    ).count()

    profile = getattr(user, "profile", None)
    profile_type = getattr(profile, "type", None)

    if profile_type in {ProfileType.ADMIN, ProfileType.SUPERADMIN}:
        admin_pocket, _ = PocketAdmin.objects.get_or_create(user=user, defaults={"amount": 0})
        context["admin_pocket_amount"] = admin_pocket.amount

    if profile_type == ProfileType.AGENT:
        agent_pocket = Pocket.objects.filter(agent=user).first()
        context["agent_pocket_amount"] = agent_pocket.amount if agent_pocket else 0

    return context
