from django.db.models import Q

from accounts.models import ChatMessage, ProfileType
from savings.models import PassbookPrintedEntry, Pocket, PocketAdmin, Status, TansactionType, Transaction
from .models import HomeBanner
from django.utils import timezone

from enterprises.models import Enterprise, EnterpriseSettings
from .public_branding import get_public_branding


def global_site_context(request):
    active_enterprise = getattr(request, "enterprise", None)
    user = getattr(request, "user", None)
    if active_enterprise is None and not (user and user.is_authenticated):
        enterprise, site_settings, login_banners = get_public_branding()
    else:
        enterprise = active_enterprise or Enterprise.get_default()
        site_settings = EnterpriseSettings.for_enterprise(enterprise)
        # Private/authenticated requests retain the original uncached query.
        login_banners = HomeBanner.objects.filter(enterprise=enterprise, is_active=True).filter(
            Q(publish_from__isnull=True) | Q(publish_from__lte=timezone.now()),
            Q(publish_until__isnull=True) | Q(publish_until__gte=timezone.now()),
        ).order_by("order", "-created_at")[:8]
    profile = getattr(user, "profile", None) if user and user.is_authenticated else None
    resolved_appearance_mode = (
        getattr(profile, "preferred_appearance_mode", "") or site_settings.appearance_mode
    )
    if resolved_appearance_mode not in {"dark", "light"}:
        resolved_appearance_mode = "dark"

    tf_palettes = {
        "dark": {
            "primary_color": "#00b8cc",
            "secondary_color": "#11120f",
            "heading_text_color": "#f8fafc",
            "body_text_color": "#e5e7eb",
            "muted_text_color": "#a7adba",
            "sidebar_background_color": "#070806",
            "sidebar_text_color": "#f8fafc",
        },
        "light": {
            "primary_color": "#009db0",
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
        "enterprise": enterprise,
        "has_active_enterprise": active_enterprise is not None,
        "available_enterprise_memberships": [],
        "site_settings": site_settings,
        "resolved_appearance_mode": resolved_appearance_mode,
        "theme_palette": theme_palette,
        "accessible_sections": accessible_sections,
        "chat_unread_count": 0,
        "topbar_chat_preview": [],
        "topbar_notifications_preview": [],
        "topbar_documents_preview": [],
        "topbar_print_preview": [],
        "topbar_print_count": 0,
        "admin_pocket_amount": 0,
        "agent_pocket_amount": 0,
        "login_banners": login_banners,
    }

    if not user or not user.is_authenticated:
        return context

    context["available_enterprise_memberships"] = list(
        user.enterprise_memberships.select_related("enterprise").filter(
            is_active=True,
            enterprise__is_active=True,
        ).order_by("enterprise__display_name", "pk")
    )

    context["chat_unread_count"] = ChatMessage.objects.filter(
        recipient=user,
        is_read=False,
    ).count()
    context["topbar_chat_preview"] = ChatMessage.objects.select_related("sender").filter(
        recipient=user,
        is_read=False,
    ).order_by("-created_at", "-pk")[:4]

    pending_notifications = Transaction.objects.select_related("user", "sender", "recipient").filter(
        status__in=[Status.PENDING, Status.WAITING_VALIDATION],
    )
    if getattr(profile, "type", None) not in {ProfileType.ADMIN, ProfileType.SUPERADMIN}:
        pending_notifications = pending_notifications.filter(
            Q(user=user)
            | Q(sender=user)
            | Q(recipient=user)
            | Q(meta_data__withdrawal_dict__user=user.pk)
            | Q(meta_data__transfer_dict__send_user=user.pk)
            | Q(meta_data__transfer_dict__receive_user=user.pk)
        )
    context["topbar_notifications_preview"] = pending_notifications.order_by("-created_at", "-pk")[:4]

    documents_preview = []
    can_read_enterprise_documents = active_enterprise is not None
    if can_read_enterprise_documents and site_settings.help_document:
        documents_preview.append({"label": "Guide d’utilisation", "url": site_settings.help_document.url})

    profile_type = getattr(profile, "type", None)
    policy_document = None
    policy_label = None
    if profile_type == ProfileType.USER:
        policy_document = site_settings.policy_client_document
        policy_label = "Politique client"
    elif profile_type == ProfileType.AGENT:
        policy_document = site_settings.policy_agent_document
        policy_label = "Politique agent / employé"
    elif profile_type in {ProfileType.ADMIN, ProfileType.SUPERADMIN}:
        policy_document = site_settings.policy_admin_document
        policy_label = "Politique administration"

    if can_read_enterprise_documents and policy_document:
        documents_preview.append({"label": policy_label, "url": policy_document.url})
    context["topbar_documents_preview"] = documents_preview

    printed_entries = PassbookPrintedEntry.objects.select_related(
        "plan",
        "plan__user",
        "transaction",
        "printed_by",
    )
    if getattr(profile, "type", None) not in {ProfileType.ADMIN, ProfileType.SUPERADMIN}:
        printed_entries = printed_entries.filter(plan__user=user)
    context["topbar_print_count"] = printed_entries.count()
    context["topbar_print_preview"] = printed_entries.order_by("-printed_at", "-pk")[:4]

    profile = getattr(user, "profile", None)
    profile_type = getattr(profile, "type", None)

    if profile_type in {ProfileType.ADMIN, ProfileType.SUPERADMIN}:
        admin_pocket, _ = PocketAdmin.objects.get_or_create(user=user, defaults={"amount": 0})
        context["admin_pocket_amount"] = admin_pocket.amount

    if profile_type == ProfileType.AGENT:
        agent_pocket = Pocket.objects.filter(agent=user).first()
        context["agent_pocket_amount"] = agent_pocket.amount if agent_pocket else 0

    return context
