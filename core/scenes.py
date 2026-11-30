"""Өмірлік мысалдың суреті — «сахна»: орта (фон) + эмодзи заттар + өлшемі жазылған сызықтар.

ЖИ әр мысалға сахна береді (ai.Scene), мұғалім оны өңдей алады (forms.clean_see),
ал мұнда ол серверде SVG болып салынады: экранда, басып шығаруда және PDF-те бірдей көрінеді.

Сахнаның JSON-ы:
    {"backdrop": "field",
     "items": [{"emoji": "🏃", "label": "Ойыншы", "x": 12, "y": 18, "size": "m"}, ...],
     "lines": [{"start": 0, "end": 1, "label": "9 м", "style": "solid"}, ...],
     "right_angle": 1}
x, y — 0–100 (x солдан оңға, y төменнен жоғары), start/end — items ішіндегі нөмір (0-ден),
right_angle — тік бұрыш тұрған заттың нөмірі немесе -1.
"""

import math
import re
import uuid

from django.utils.html import escape
from django.utils.safestring import mark_safe

BACKDROPS = ("outdoor", "field", "street", "site", "room", "water", "night", "paper")
LINE_STYLES = ("solid", "dashed", "arrow")
SIZES = {"s": 20, "m": 30, "l": 42}  # эмодзидің px өлшемі
MAX_ITEMS = 6
MAX_LINES = 5
MAX_EMOJI = 8  # код нүктесі: 👨‍👩‍👧 сияқты құрама эмодзиге де жетеді

W, H = 320, 190
LEFT, RIGHT, TOP, BOTTOM = 26, 294, 24, 160  # x: 0..100 → LEFT..RIGHT, y: 0..100 → BOTTOM..TOP

EMOJI_FONT = "Apple Color Emoji,Segoe UI Emoji,Noto Color Emoji,sans-serif"
INK = "#312e81"
LETTERS = re.compile(r"[A-Za-zА-Яа-яЁёӘәҒғҚқҢңӨөҰұҮүҺһІі]{2,}")


# ---------------------------------------------------------------- Тазалау және тексеру


def _short(value, limit):
    return " ".join(str(value or "").split())[:limit]


def _coord(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 50
    if math.isnan(number):
        return 50
    number = min(100.0, max(0.0, number))
    return int(number) if number.is_integer() else round(number, 1)


def _index(value):
    if isinstance(value, bool):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def clean_scene(raw):
    """Кез келген (ЖИ, мұғалім, ескі) сахнаны қауіпсіз түрге келтіреді; жарамсыз болса None."""
    if not isinstance(raw, dict):
        return None
    items = []
    for item in raw.get("items") or []:
        if not isinstance(item, dict):
            continue
        items.append(
            {
                "emoji": str(item.get("emoji") or "").strip()[:MAX_EMOJI],
                "label": _short(item.get("label"), 24),
                "x": _coord(item.get("x")),
                "y": _coord(item.get("y")),
                "size": item.get("size") if item.get("size") in SIZES else "m",
            }
        )
        if len(items) == MAX_ITEMS:
            break
    if not items:
        return None
    lines = []
    for line in raw.get("lines") or []:
        if not isinstance(line, dict):
            continue
        start, end = _index(line.get("start")), _index(line.get("end"))
        if start is None or end is None or start == end or max(start, end) >= len(items):
            continue
        style = line.get("style") if line.get("style") in LINE_STYLES else "solid"
        lines.append({"start": start, "end": end, "label": _short(line.get("label"), 20), "style": style})
        if len(lines) == MAX_LINES:
            break
    corner = _index(raw.get("right_angle"))
    return {
        "backdrop": raw.get("backdrop") if raw.get("backdrop") in BACKDROPS else "paper",
        "items": items,
        "lines": lines,
        "right_angle": corner if corner is not None and corner < len(items) else -1,
    }


NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def _numbers(text):
    """Мәтіндегі сандар: «1 000» → 1000, «2,5» → 2.5."""
    text = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}\b)", "", text or "")
    return {float(n.replace(",", ".")) for n in NUMBER.findall(text)}


def scene_problems(scene, text=None):
    """ЖИ-ге түзетуге жіберілетін қателер (scene — ai.Scene.model_dump(), text — мысалдың атауы мен мәтіні)."""
    problems = []
    items, lines = scene["items"], scene["lines"]
    if text is not None:
        known = _numbers(text)
        strange = [line["label"] for line in lines if _numbers(line["label"]) - known]
        if strange:
            problems.append(f"lines: «{strange[0]}» — бұл сан мысал мәтінінде жоқ; суретке тек мәтіндегі сандарды жаз немесе санды мәтінге қос.")
    for line in lines:
        if max(line["start"], line["end"]) >= len(items):
            problems.append(f"lines: {line['start']}–{line['end']} сызығының заты items ішінде жоқ (нөмір 0-ден басталады).")
        elif line["start"] == line["end"]:
            problems.append("lines: сызықтың басы мен соңы әртүрлі зат болуы керек.")
    corner = scene["right_angle"]
    if corner < -1 or corner >= len(items):
        problems.append("right_angle: мұндай нөмірлі зат жоқ (тік бұрыш болмаса -1).")
    elif corner >= 0:
        legs = _legs(items, lines, corner)
        if len(legs) < 2:
            problems.append("right_angle: тік бұрыш тұрған затқа екі сызық келуі керек.")
        elif _right_pair(legs) is None:
            problems.append("right_angle: тік бұрыштағы екі сызық перпендикуляр болсын — біреуі көлденең (y бірдей), біреуі тік (x бірдей).")
        else:
            problems += _hypotenuse_problems(lines, corner, len(items))
    if any(len(item["emoji"]) > MAX_EMOJI or LETTERS.search(item["emoji"]) for item in items):
        problems.append("items.emoji: тек бір эмодзи жаз (сөз емес); сөзді label-ге жаз.")
    for i, a in enumerate(items):
        if any(math.hypot(a["x"] - b["x"], a["y"] - b["y"]) < 6 for b in items[i + 1 :]):
            problems.append("items: заттар бір-бірінің үстіне түспесін — x, y арасы кемінде 10 болсын.")
            break
    return problems


# ---------------------------------------------------------------- Салу (SVG)


def _clouds():
    return (
        '<g fill="#fff" opacity=".9"><ellipse cx="58" cy="32" rx="22" ry="7"/><ellipse cx="72" cy="27" rx="13" ry="8"/>'
        '<ellipse cx="252" cy="42" rx="18" ry="6"/><ellipse cx="263" cy="38" rx="10" ry="6"/></g>'
    )


def _sky(p, top="#bfe3fb", bottom="#eef8ff"):
    return (
        f'<defs><linearGradient id="{p}-sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{top}"/>'
        f'<stop offset="1" stop-color="{bottom}"/></linearGradient></defs><rect width="{W}" height="{H}" fill="url(#{p}-sky)"/>'
    )


def _backdrop(kind, p):
    if kind == "outdoor":
        return (
            _sky(p) + _clouds() + '<path d="M0 148 Q80 136 160 146 T320 144 V190 H0 Z" fill="#7fcf86"/>'
            '<path d="M0 162 Q90 152 180 160 T320 158 V190 H0 Z" fill="#62b96a"/>'
        )
    if kind == "field":
        stripes = "".join(f'<rect x="{x}" width="40" height="{H}"/>' for x in range(0, W, 80))
        return (
            f'<rect width="{W}" height="{H}" fill="#4caf58"/><g fill="#58bd64">{stripes}</g>'
            '<g fill="none" stroke="#fff" stroke-opacity=".6" stroke-width="2"><rect x="8" y="8" width="304" height="174" rx="2"/>'
            '<line x1="160" y1="8" x2="160" y2="182"/><circle cx="160" cy="95" r="22"/>'
            '<rect x="8" y="58" width="34" height="74"/><rect x="278" y="58" width="34" height="74"/></g>'
        )
    if kind == "street":
        return (
            _sky(p) + _clouds() + '<g fill="#cbd5e1"><rect x="10" y="92" width="34" height="50"/><rect x="48" y="72" width="26" height="70"/>'
            '<rect x="232" y="84" width="30" height="58"/><rect x="266" y="64" width="42" height="78"/></g>'
            '<rect y="138" width="320" height="6" fill="#a3aebd"/><rect y="144" width="320" height="46" fill="#64748b"/>'
            '<line x1="0" y1="167" x2="320" y2="167" stroke="#fff" stroke-width="3" stroke-dasharray="16 12" opacity=".85"/>'
        )
    if kind == "site":
        return (
            _sky(p) + _clouds() + '<g stroke="#f59e0b" stroke-width="3" fill="none" opacity=".55">'
            '<path d="M262 146 V30 M262 34 H170 M262 34 H300 M262 34 L230 60"/><path d="M190 34 V58"/></g>'
            '<rect y="146" width="320" height="44" fill="#c99a6b"/><path d="M0 146 H320" stroke="#a87b50" stroke-width="2"/>'
        )
    if kind == "room":
        planks = "".join(f'<line x1="{x}" y1="150" x2="{x - 14}" y2="190"/>' for x in range(30, W + 20, 46))
        return (
            '<rect width="320" height="150" fill="#fbf1de"/><g opacity=".55"><rect x="222" y="18" width="66" height="50" rx="4" fill="#dbeafe" stroke="#e7d3ad" stroke-width="5"/>'
            '<line x1="255" y1="18" x2="255" y2="68" stroke="#e7d3ad" stroke-width="3"/></g>'
            '<rect y="150" width="320" height="40" fill="#d8a56f"/><rect y="146" width="320" height="5" fill="#c08a52"/>'
            f'<g stroke="#c08a52" stroke-width="1.5">{planks}</g>'
        )
    if kind == "water":
        return (
            _sky(p) + _clouds() + '<rect y="122" width="320" height="68" fill="#4f9bf0"/>'
            '<g fill="none" stroke="#fff" stroke-opacity=".55" stroke-width="2"><path d="M14 140 q12 -6 24 0 t24 0"/>'
            '<path d="M150 158 q12 -6 24 0 t24 0 t24 0"/><path d="M250 136 q10 -5 20 0 t20 0"/><path d="M60 176 q12 -6 24 0 t24 0"/></g>'
        )
    if kind == "night":
        stars = "".join(
            f'<circle cx="{x}" cy="{y}" r="{r}"/>'
            for x, y, r in ((24, 30, 1.4), (70, 62, 1), (118, 22, 1.6), (176, 48, 1), (214, 18, 1.2), (300, 70, 1.5), (40, 120, 1), (150, 150, 1.2), (270, 140, 1), (96, 170, 1.4))
        )
        return (
            _sky(p, "#1e1b4b", "#3b3486") + f'<g fill="#fff" opacity=".85">{stars}</g>'
            '<circle cx="276" cy="34" r="14" fill="#fde68a"/><circle cx="283" cy="29" r="12" fill="#2a2566"/>'
        )
    grid = "".join(f'<line x1="{x}" y1="0" x2="{x}" y2="{H}"/>' for x in range(20, W, 20))
    grid += "".join(f'<line x1="0" y1="{y}" x2="{W}" y2="{y}"/>' for y in range(10, H, 20))
    return f'<rect width="{W}" height="{H}" fill="#fff"/><g stroke="#e8ecf8" stroke-width="1">{grid}</g>'


def _xy(item):
    return (LEFT + item["x"] / 100 * (RIGHT - LEFT), BOTTOM - item["y"] / 100 * (BOTTOM - TOP))


def _legs(items, lines, corner):
    """corner затынан шығатын сызықтардың бағыттары (суреттегі пиксельмен, бірлік вектор)."""
    vx, vy = _xy(items[corner])
    legs = []
    for line in lines:
        if corner not in (line["start"], line["end"]) or max(line["start"], line["end"]) >= len(items):
            continue
        ox, oy = _xy(items[line["end"] if line["start"] == corner else line["start"]])
        length = math.hypot(ox - vx, oy - vy)
        if length > 1:
            legs.append(((ox - vx) / length, (oy - vy) / length))
    return legs


def _right_pair(legs):
    """Шамамен перпендикуляр (75°–105°) екі бағыт немесе None."""
    return next(((u, v) for i, u in enumerate(legs) for v in legs[i + 1 :] if abs(u[0] * v[0] + u[1] * v[1]) < 0.26), None)


def _number(label):
    match = re.match(r"\s*(\d+(?:[.,]\d+)?)", label or "")
    return float(match.group(1).replace(",", ".")) if match else None


def _hypotenuse_problems(lines, corner, n):
    """Тік бұрышқа қарсы сызық (гипотенуза) ең ұзын болуы керек: катетке «?», гипотенузаға кіші сан жазылмасын."""
    valid = [line for line in lines if max(line["start"], line["end"]) < n]
    legs = [line for line in valid if corner in (line["start"], line["end"])]
    ends = {line["end"] if line["start"] == corner else line["start"] for line in legs}
    hyp = next((line for line in valid if {line["start"], line["end"]} == ends and len(ends) == 2), None)
    if not hyp:
        return []
    hyp_value = _number(hyp["label"])
    leg_values = [_number(line["label"]) for line in legs]
    if hyp_value is not None and any(v is not None and v >= hyp_value for v in leg_values):
        return ["lines: гипотенуза (тік бұрышқа қарсы сызық) ең ұзын қабырға — сандарды дұрыс сызыққа жаз."]
    if hyp_value is not None and any(line["label"].strip() == "?" for line in legs) and all(v is None for v in leg_values):
        return ["lines: екі катеттің біреуі белгілі болуы керек — сандарды дұрыс сызыққа жаз."]
    return []


def _radius(item):
    return SIZES[item["size"]] * 0.5 if item["emoji"] else 0


def _width(text, size):
    return sum(size * (0.36 if ch in "1il.,:;|!' " else 0.62) for ch in text) + 12


class _Labels:
    """Жазуларды бір-бірінің үстіне түсірмей орналастырады (ақ «таблетка» ішінде)."""

    def __init__(self):
        self.boxes = []
        self.svg = []

    def free(self, box):
        x0, y0, x1, y1 = box
        return all(x1 < a or x0 > c or y1 < b or y0 > d for a, b, c, d in self.boxes)

    @staticmethod
    def extent(text, size=12):
        return _width(text, size), size + 8

    def place(self, text, candidates, size=12, weight=700, color="#4c1d95", optional=False):
        """Бос орынға қояды; орын жоқ болса — optional жазу түспейді, әйтпесе соңғы нұсқаға қойылады."""
        w, h = self.extent(text, size)
        box = None
        for cx, cy in candidates:
            cx = min(W - w / 2 - 3, max(w / 2 + 3, cx))
            cy = min(H - h / 2 - 3, max(h / 2 + 3, cy))
            box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
            if self.free(box):
                break
        else:
            if optional:
                return
        self.boxes.append(box)
        x0, y0 = box[0], box[1]
        self.svg.append(
            f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w:.1f}" height="{h}" rx="{h / 2}" fill="#fff" fill-opacity=".94" stroke="#ddd6fe"/>'
            f'<text x="{x0 + w / 2:.1f}" y="{y0 + h / 2:.1f}" text-anchor="middle" dominant-baseline="central" '
            f'font-size="{size}" font-weight="{weight}" fill="{color}">{escape(text)}</text>'
        )


def render_scene(raw, title="", css=""):
    """Сахнаның SVG-і (бос болса — бос жол)."""
    scene = clean_scene(raw)
    if not scene:
        return ""
    p = "sc" + uuid.uuid4().hex[:8]
    items, lines = scene["items"], scene["lines"]
    pos = [_xy(item) for item in items]
    cx = sum(x for x, _ in pos) / len(pos)
    cy = sum(y for _, y in pos) / len(pos)
    parts = [_backdrop(scene["backdrop"], p)]
    parts.append(
        f'<defs><marker id="{p}-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" '
        f'orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 Z" fill="{INK}"/></marker></defs>'
    )

    # Сызықтар: ұштары эмодзидің шетінде тоқтайды, жуан ақ «жиегі» кез келген фонда көрінеді
    segments = []
    for line in lines:
        (x1, y1), (x2, y2) = pos[line["start"]], pos[line["end"]]
        length = math.hypot(x2 - x1, y2 - y1) or 1
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        r1 = _radius(items[line["start"]]) + (2 if items[line["start"]]["emoji"] else 0)
        r2 = _radius(items[line["end"]]) + (4 if line["style"] == "arrow" else 2 if items[line["end"]]["emoji"] else 0)
        if r1 + r2 >= length - 4:
            r1 = r2 = 0
        a = (x1 + ux * r1, y1 + uy * r1)
        b = (x2 - ux * r2, y2 - uy * r2)
        segments.append((line, (x1, y1), (x2, y2)))
        d = f'M{a[0]:.1f} {a[1]:.1f} L{b[0]:.1f} {b[1]:.1f}'
        dash = ' stroke-dasharray="7 5"' if line["style"] == "dashed" else ""
        arrow = f' marker-end="url(#{p}-arrow)"' if line["style"] == "arrow" else ""
        parts.append(f'<path d="{d}" stroke="#fff" stroke-opacity=".9" stroke-width="6" stroke-linecap="round" fill="none"/>')
        parts.append(f'<path d="{d}" stroke="{INK}" stroke-width="2.5" stroke-linecap="round" fill="none"{dash}{arrow}/>')

    # Тік бұрыш белгісі (екі сызық шынымен перпендикуляр болса ғана)
    corner = scene["right_angle"]
    corner_box = corner_out = None
    if corner >= 0:
        vx, vy = pos[corner]
        pair = _right_pair(_legs(items, lines, corner))
        if pair:
            (ux, uy), (wx, wy) = pair
            s = _radius(items[corner]) + 11
            q1, q2, q3 = (vx + ux * s, vy + uy * s), (vx + (ux + wx) * s, vy + (uy + wy) * s), (vx + wx * s, vy + wy * s)
            xs, ys = (vx, q1[0], q2[0], q3[0]), (vy, q1[1], q2[1], q3[1])
            corner_box = (min(xs), min(ys), max(xs), max(ys))
            dx, dy = -(ux + wx), -(uy + wy)  # бұрыштың сыртына қарай
            norm = math.hypot(dx, dy) or 1
            corner_out = (dx / norm, dy / norm)
            parts.append(
                f'<path d="M{vx:.1f} {vy:.1f} L{q1[0]:.1f} {q1[1]:.1f} L{q2[0]:.1f} {q2[1]:.1f} L{q3[0]:.1f} {q3[1]:.1f} Z" '
                f'fill="#10b981" fill-opacity=".22"/><path d="M{q1[0]:.1f} {q1[1]:.1f} L{q2[0]:.1f} {q2[1]:.1f} L{q3[0]:.1f} {q3[1]:.1f}" '
                f'stroke="#059669" stroke-width="2" fill="none"/>'
            )

    # Заттар (эмодзи немесе жай нүкте)
    for item, (x, y) in zip(items, pos):
        if item["emoji"]:
            parts.append(
                f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="middle" dominant-baseline="central" font-size="{SIZES[item["size"]]}" '
                f'font-family="{EMOJI_FONT}" class="scene-emoji">{escape(item["emoji"])}</text>'
            )
        else:
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="#7c3aed" stroke="#fff" stroke-width="2"/>')

    # Жазулар соңынан — ешнәрсенің астында қалмайды
    labels = _Labels()
    for item, (x, y) in zip(items, pos):  # заттардың өзін де «бос емес» орын деп белгілейміз
        r = max(_radius(item), 6)
        labels.boxes.append((x - r, y - r, x + r, y + r))
    if corner_box:
        labels.boxes.append(corner_box)
    for line, (x1, y1), (x2, y2) in segments:
        if not line["label"]:
            continue
        w, h = labels.extent(line["label"])
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        length = math.hypot(x2 - x1, y2 - y1) or 1
        nx, ny = -(y2 - y1) / length, (x2 - x1) / length
        if (mx - cx) * nx + (my - cy) * ny < 0 or (abs(mx - cx) < 1 and abs(my - cy) < 1 and ny > 0):
            nx, ny = -nx, -ny
        k = 5 + abs(nx) * w / 2 + abs(ny) * h / 2  # таблетка сызыққа тимейтін ара
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        labels.place(
            line["label"],
            [(mx + nx * k, my + ny * k), (mx + nx * k + ux * 22, my + ny * k + uy * 22), (mx + nx * k - ux * 22, my + ny * k - uy * 22),
             (mx - nx * k, my - ny * k), (mx, my)],
        )
    for i, (item, (x, y)) in enumerate(zip(items, pos)):
        if not item["label"]:
            continue
        w, h = labels.extent(item["label"], 11)
        r = max(_radius(item), 5)
        candidates = [(x, y + r + h / 2 + 2), (x, y - r - h / 2 - 2), (x + r + w / 2 + 4, y), (x - r - w / 2 - 4, y)]
        if i == corner and corner_out:
            ox, oy = corner_out
            candidates.insert(0, (x + ox * (r + abs(ox) * w / 2 + abs(oy) * h / 2 + 4), y + oy * (r + abs(ox) * w / 2 + abs(oy) * h / 2 + 4)))
        labels.place(item["label"], candidates, size=11, weight=600, color="#0f172a", optional=True)
    parts += labels.svg

    name = escape(title or "")
    return mark_safe(
        f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{name}" '
        f'class="scene {escape(css)}">{f"<title>{name}</title>" if name else ""}{"".join(parts)}</svg>'
    )
