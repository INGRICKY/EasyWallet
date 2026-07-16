from django import template

register = template.Library()


@register.filter
def replace(value:str, arg:str):
    """
    Replacing filter
    Use `{{ "aaa"|replace:"a,c|b" }}`
    """
    if len(arg.split('|')) != 2:
        return value

    what, to = arg.split('|')

    whats = what.split(',')

    if len(whats) > 1:
        for what in whats:
            value = value.replace(what, to)
        return value
        
    return value.replace(what, to)
