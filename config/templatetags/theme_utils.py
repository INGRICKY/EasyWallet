from django import template


register = template.Library()


@register.filter
def hex_to_rgb(value, fallback="31, 181, 172"):
    if not value:
        return fallback

    color = str(value).strip().lstrip("#")
    if len(color) == 3:
        color = "".join(char * 2 for char in color)

    if len(color) != 6:
        return fallback

    try:
        red = int(color[0:2], 16)
        green = int(color[2:4], 16)
        blue = int(color[4:6], 16)
    except ValueError:
        return fallback

    return f"{red}, {green}, {blue}"
