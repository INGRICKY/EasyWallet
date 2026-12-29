from .models import Enterprise, EnterpriseMembership


ACTIVE_ENTERPRISE_SESSION_KEY = "active_enterprise_id"


def resolve_active_enterprise(request):
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return None, None

    selected_id = request.session.get(ACTIVE_ENTERPRISE_SESSION_KEY)
    if user.is_superuser and selected_id:
        selected_enterprise = Enterprise.objects.filter(pk=selected_id, is_active=True).first()
        if selected_enterprise is not None:
            return selected_enterprise, None

    memberships = EnterpriseMembership.objects.select_related("enterprise").filter(
        user=user,
        is_active=True,
        enterprise__is_active=True,
    )
    membership = memberships.filter(enterprise_id=selected_id).first() if selected_id else None
    if membership is None:
        membership = memberships.order_by("enterprise_id", "pk").first()

    if membership is not None:
        request.session[ACTIVE_ENTERPRISE_SESSION_KEY] = membership.enterprise_id
        return membership.enterprise, membership

    if user.is_superuser:
        enterprise = Enterprise.get_default()
        request.session[ACTIVE_ENTERPRISE_SESSION_KEY] = enterprise.pk
        return enterprise, None

    profile_type = getattr(getattr(user, "profile", None), "type", None)
    has_any_membership = EnterpriseMembership.objects.filter(user=user).exists()
    if not has_any_membership:
        enterprise = Enterprise.get_default()
        role = {
            "ADMIN": EnterpriseMembership.Role.ADMIN,
            "SUPERADMIN": EnterpriseMembership.Role.ADMIN,
            "AGENT": EnterpriseMembership.Role.AGENT,
        }.get(profile_type, EnterpriseMembership.Role.CLIENT)
        membership, _ = EnterpriseMembership.objects.get_or_create(
            enterprise=enterprise,
            user=user,
            defaults={"role": role},
        )
        request.session[ACTIVE_ENTERPRISE_SESSION_KEY] = enterprise.pk
        return enterprise, membership

    request.session.pop(ACTIVE_ENTERPRISE_SESSION_KEY, None)
    return None, None


class ActiveEnterpriseMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.enterprise, request.enterprise_membership = resolve_active_enterprise(request)
        return self.get_response(request)

