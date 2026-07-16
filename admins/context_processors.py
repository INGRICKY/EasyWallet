from accounts.models import ChatMessage, ProfileType
from savings.models import Pocket, PocketAdmin

from .models import SiteSettings


def global_site_context(request):
    site_settings = SiteSettings.get_solo()
    user = getattr(request, "user", None)
    profile = getattr(user, "profile", None) if user and user.is_authenticated else None
    resolved_appearance_mode = (
        getattr(profile, "preferred_appearance_mode", "") or site_settings.appearance_mode
    )
    if resolved_appearance_mode not in {"dark", "light"}:
        resolved_appearance_mode = "dark"

    tf_palettes = {
        "dark": {
            "primary_color": "#d8a933",
            "secondary_color": "#11120f",
            "heading_text_color": "#f8fafc",
            "body_text_color": "#e5e7eb",
            "muted_text_color": "#a7adba",
            "sidebar_background_color": "#070806",
            "sidebar_text_color": "#f8fafc",
        },
        "light": {
            "primary_color": "#c49322",
            "secondary_color": "#1a1b16",
            "heading_text_color": "#171813",
            "body_text_color": "#32342b",
            "muted_text_color": "#6f7466",
            "sidebar_background_color": "#ffffff",
            "sidebar_text_color": "#171813",
        },
    }
    theme_palette = tf_palettes[resolved_appearance_mode]
    accessible_sections = list(getattr(profile, "effective_access_sections", [])) if profile else []
    context = {
        "site_settings": site_settings,
        "resolved_appearance_mode": resolved_appearance_mode,
        "theme_palette": theme_palette,
        "accessible_sections": accessible_sections,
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
