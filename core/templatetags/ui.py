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
def index(sequence, i):
    """Тізімнің i-элементі (болмаса — бос): {{ checks.questions|index:forloop.counter0 }}."""
    try:
        return sequence[int(i)]
    except (IndexError, TypeError, ValueError, KeyError):
        return None


@register.filter
def letter(i):
    """Нұсқа әрпі: 0 → A, 1 → B, ..."""
    try:
        return "ABCDEFGH"[int(i)]
    except (IndexError, ValueError, TypeError):
        return "?"


@register.filter
def display_name(user):
    """Мұғалімнің аты-жөні; профилі жоқ болса (мысалы, admin) — email немесе логин."""
    from core.models import teacher_name

    return teacher_name(user) if user else ""


@register.filter
def field_class(field):
    """Қатесі бар өріске қызыл жиек қосады."""
    css = field.field.widget.attrs.get("class", "")
    if field.errors:
        css = f"{css} input-error"
    return field.as_widget(attrs={"class": css, "aria-invalid": "true" if field.errors else "false"})


# Өмірлік мысалдың суреті: ai.PICTURES кілті → белгіше және түсті фон
PICTURE_STYLE = {
    "taxi": ("truck", "from-amber-400 to-orange-500"),
    "shop": ("shopping-cart", "from-pink-400 to-rose-500"),
    "money": ("banknotes", "from-emerald-400 to-green-600"),
    "bank": ("building-library", "from-indigo-400 to-indigo-600"),
    "house": ("home", "from-sky-400 to-blue-600"),
    "construction": ("wrench", "from-orange-400 to-amber-600"),
    "sport": ("trophy", "from-yellow-400 to-amber-500"),
    "nature": ("sun", "from-lime-400 to-green-600"),
    "phone": ("device-phone-mobile", "from-violet-400 to-purple-600"),
    "time": ("clock", "from-cyan-400 to-sky-600"),
    "travel": ("map-pin", "from-rose-400 to-red-500"),
    "science": ("beaker", "from-teal-400 to-emerald-600"),
    "school": ("book-open", "from-indigo-400 to-violet-600"),
    "people": ("users", "from-fuchsia-400 to-pink-600"),
    "statistics": ("chart-bar", "from-blue-400 to-indigo-600"),
    "gift": ("gift", "from-red-400 to-rose-600"),
    "energy": ("bolt", "from-yellow-300 to-orange-500"),
    "weather": ("cloud", "from-sky-300 to-sky-500"),
    "box": ("cube", "from-amber-500 to-yellow-700"),
    "food": ("pizza", "from-orange-300 to-red-500"),
}


@register.simple_tag
def picture(key, css="size-14", icon_css="size-8"):
    """Өмірлік мысалдың суреті: {% picture ex.picture %}."""
    icon_name, gradient = PICTURE_STYLE.get(key or "", ("light-bulb", "from-slate-400 to-slate-500"))
    return mark_safe(
        f'<span class="grid {escape(css)} shrink-0 place-items-center rounded-2xl bg-gradient-to-br {gradient} '
        f'text-white shadow-sm" aria-hidden="true">{icon(icon_name, icon_css)}</span>'
    )


@register.simple_tag
def scene(data, title="", css="block h-auto w-full"):
    """Өмірлік мысалдың суреті (сахна): {% scene ex.scene ex.title %}."""
    from ..scenes import render_scene

    return render_scene(data, title=title, css=css)
