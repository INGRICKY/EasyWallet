from django.contrib import admin

# Register your models here.
# vim: set fileencoding=utf-8 :
from django.contrib import admin

import agent.models as models


class AgentInfoAdmin(admin.ModelAdmin):

    list_display = ('id', 'user', 'proof', 'status', 'created_at')
    list_filter = ('user', 'created_at', 'id', 'proof', 'status')
    date_hierarchy = 'created_at'


def _register(model, admin_class):
    admin.site.register(model, admin_class)


_register(models.AgentInfo, AgentInfoAdmin)
