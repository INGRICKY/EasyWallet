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
    payment_map = {}
    if plan is None:
        return payment_map

    for day_number in range(1, int(getattr(plan, 'period', 0) or 0) + 1):
        payment_map[f"Jour {day_number}"] = 0

    deposits = getattr(plan, 'deposits', None)
    if deposits is None:
        return payment_map

    current_day = 1
    for deposit in deposits.all().order_by('created_at', 'pk'):
        payment_times = int(getattr(deposit, 'payment_times', 1) or 1)
        amount = getattr(deposit, 'amount', 0) or 0
        for _ in range(payment_times):
            if current_day > int(getattr(plan, 'period', 0) or 0):
                break
            payment_map[f"Jour {current_day}"] = amount
            current_day += 1

    return payment_map
