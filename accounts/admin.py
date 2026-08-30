# vim: set fileencoding=utf-8 :
from django.contrib import admin

import accounts.models as models


class UserAdmin(admin.ModelAdmin):

    list_display = (
        'id',
        'password',
        'last_login',
        'is_superuser',
        'first_name',
        'last_name',
        'is_staff',
        'is_active',
        'date_joined',
        'email',
        'telephone',
        'nif_or_cin',
    )
    list_filter = (
        'last_login',
        'is_superuser',
        'is_staff',
        'is_active',
        'date_joined',
        'id',
        'password',
        'first_name',
        'last_name',
        'email',
        'telephone',
        'nif_or_cin',
    )
    raw_id_fields = ('groups',)


class UserCodeAdmin(admin.ModelAdmin):

    list_display = ('id', 'user', 'has_secret_code')
    list_filter = ('user', 'id')
    exclude = ('secret_code',)

    @admin.display(boolean=True, description='Code secret configure')
    def has_secret_code(self, obj):
        return bool(obj.secret_code)


class ProfileAdmin(admin.ModelAdmin):

    list_display = ('id', 'user', 'type')
    list_filter = ('user', 'id', 'type')


def _register(model, admin_class):
    if model in admin.site._registry:
        admin.site.unregister(model)
    admin.site.register(model, admin_class)


_register(models.User, UserAdmin)
_register(models.UserCode, UserCodeAdmin)
_register(models.Profile, ProfileAdmin)
