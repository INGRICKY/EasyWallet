from django import template
from django.db.models import Sum, FloatField
from django.db.models.functions import Cast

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
    context = {}
    deps = plan.deposits.all()
    T=0
    d=0
    
    payment_times=0
    for dep in deps:
        print(dep.amount)
        print(dep.amount)
        payment_times+=dep.payment_times

    for p in range(1, plan.period +1):
        context[f'Jour {p}'] = ''

    for pt in range(1, payment_times + 1):
        context[f'Jour {pt}'] = plan.amount
       
   
    print(context)
    return context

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






