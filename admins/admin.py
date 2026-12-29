from django.contrib import admin

from .models import HomeBanner
from enterprises.models import Enterprise, EnterpriseMembership, EnterpriseSettings


@admin.register(HomeBanner)
class HomeBannerAdmin(admin.ModelAdmin):
    list_display = ('title', 'enterprise', 'order', 'is_active', 'created_at')
    list_filter = ('enterprise', 'is_active', 'created_at')
    search_fields = ('title', 'subtitle', 'description')


@admin.register(Enterprise)
class EnterpriseAdmin(admin.ModelAdmin):
    list_display = ("display_name", "slug", "currency", "is_active", "is_default")
    list_filter = ("is_active", "is_default", "currency")
    search_fields = ("legal_name", "display_name", "slug", "support_email")


@admin.register(EnterpriseMembership)
class EnterpriseMembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "enterprise", "role", "is_active")
    list_filter = ("enterprise", "role", "is_active")
    search_fields = ("user__email", "enterprise__display_name")


@admin.register(EnterpriseSettings)
class EnterpriseSettingsAdmin(admin.ModelAdmin):
    list_display = ("site_name", "enterprise", "appearance_mode", "updated_at")
    list_filter = ("appearance_mode",)
