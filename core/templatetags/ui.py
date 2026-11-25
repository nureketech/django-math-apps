"""Шаблондарға арналған шағын көмекшілер."""

from functools import lru_cache
from pathlib import Path

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()

ICON_DIR = Path(__file__).resolve().parent.parent / "templates" / "core" / "icons"


@lru_cache(maxsize=256)
def _icon_svg(name):
    path = ICON_DIR / f"{name}.svg"
    if not path.is_file() or path.parent != ICON_DIR:
        return ""
    return path.read_text(encoding="utf-8").strip()


@register.simple_tag
def icon(name, css="size-5"):
    """Heroicons белгішесін SVG түрінде кірістіреді: {% icon "sparkles" "size-6 text-indigo-600" %}."""
    svg = _icon_svg(str(name))
    if not svg:
        return ""
    return mark_safe(svg.replace("<svg ", f'<svg class="{escape(css)} shrink-0" ', 1))


@register.filter
def field_class(field):
    """Қатесі бар өріске қызыл жиек қосады."""
    css = field.field.widget.attrs.get("class", "")
    if field.errors:
        css = f"{css} input-error"
    return field.as_widget(attrs={"class": css, "aria-invalid": "true" if field.errors else "false"})
