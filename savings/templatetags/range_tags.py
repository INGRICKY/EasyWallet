from django import template
from django.db.models import Sum, FloatField
from django.db.models.functions import Cast
from savings.views import get_plan_day_statuses, sync_plan_balance

register = template.Library()

@register.filter(name='dictformat')
def dictformat(queryset, key_attr):
    
    return {getattr(item, key_attr): item for item in queryset}

@register.filter(name='get_item')
def get_item(dictionary, key):
    
    return dictionary.get(key)

@register.filter(name='get_range')
def get_range(value):
   
    return range(1, value + 1)

@register.filter(name='get_pay_plan')
def get_pay_plan(plan):
    sync_plan_balance(plan)
    return get_plan_day_statuses(plan)

# @register.filter(name='get_pay_plan')
# def get_pay_plan(plan):
#     # context = {}
#     # deps = plan.deposits.all()
#     # total_amount = sum(dep.amount for dep in deps)
#     # pay_per_day = total_amount / 5 if total_amount else 0
    
#     # context['Paye'] = pay_per_day
#     # return context

#     payments = {}
#     for deposit in plan.deposits.all():
#         day = deposit.day
#         if day not in payments:
#             payments[day] = 0
#         payments[day] += deposit.amount
#     return payments






