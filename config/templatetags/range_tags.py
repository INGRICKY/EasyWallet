from django import template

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
    for d in plan.period:
        for dep in deps:
            context[f"Jour {d}"]=dep.amount
    print(context)
    return context