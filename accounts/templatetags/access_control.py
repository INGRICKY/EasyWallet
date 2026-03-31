from django import template


register = template.Library()


@register.filter
def has_section(accessible_sections, section_name):
    if not accessible_sections:
        return False
    return section_name in accessible_sections
