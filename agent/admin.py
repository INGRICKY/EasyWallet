from django.contrib import admin

# Register your models here.
# vim: set fileencoding=utf-8 :
from django.contrib import admin

import agent.models as models


class AgentInfoAdmin(admin.ModelAdmin):

    list_display = ('id', 'user', 'status', 'created_at')
    list_filter = ('user', 'created_at', 'id', 'status')
    date_hierarchy = 'created_at'


def _register(model, admin_class):
    if model in admin.site._registry:
        admin.site.unregister(model)
    admin.site.register(model, admin_class)


_register(models.AgentInfo, AgentInfoAdmin)
