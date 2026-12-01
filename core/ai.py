"""ЖИ арқылы карточка жасау (ТЗ, 5-бөлім): Claude (Anthropic) немесе ChatGPT (OpenAI).

Провайдерді .env-тегі AI_PROVIDER таңдайды. ЖИ еркін мәтін жазбайды: қатаң JSON қайтарады
(structured outputs), сервер оны Pydantic-пен тексереді. Жарамсыз болса, қатесін көрсетіп бір рет
қайта сұрайды. Кілттер тек серверде.
"""

import base64
import json
import logging
import time
from dataclasses import dataclass
from typing import Literal, Union

import anthropic
from django.conf import settings
from django.utils import timezone
from pydantic import BaseModel, Field, ValidationError, field_validator

from . import images
from .models import Card, GenerationLog
from .scenes import BACKDROPS, scene_problems

logger = logging.getLogger(__name__)

# Модель қауіпсіздік сүзгісімен бас тартса, API сұранысты қосалқы модельде өзі қайталайды.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
TIMEOUT_SECONDS = 120
MAX_TOKENS = 16000


class GenerationError(Exception):
    """Мұғалімге көрсетілетін түсінікті қате."""

    def __init__(self, user_message, detail=""):
        super().__init__(user_message)
        self.user_message = user_message
        self.detail = detail or user_message


# ---------------------------------------------------------------- JSON схемасы


class Check(BaseModel):
    expression: str = Field(
        description="Есептеуге болатын сандық өрнек: тек сандар, + - * / ** жақшалар және sqrt(). "
        "Айнымалы, теңдік белгісі, өлшем бірлігі болмайды. Мысалы: 150*12+400"
    )
    expected: float = Field(description="Өрнектің мәні")


class Step(BaseModel):
    text: str = Field(description="Шешім қадамы; формулалар $...$ ішінде")
    why: str = Field(description="«Неге?» деген сұраққа бір сөйлемдік жауап")


def strip_math_delimiters(latex):
    """«$...$», «$$...$$», «\\(...\\)» → ішіндегі формула (шаблон оны өзі $$...$$ ішіне орайды)."""
    text = str(latex or "").strip()
    for left, right in (("$$", "$$"), ("$", "$"), ("\\[", "\\]"), ("\\(", "\\)")):
        if text.startswith(left) and text.endswith(right) and len(text) > len(left) + len(right):
            text = text[len(left):-len(right)].strip()
    return text


class Formula(BaseModel):
    latex: str = Field(description="Формула LaTeX түрінде, $ белгісіз, мысалы a_n = a_1 + (n-1)d")
    meaning: str = Field(description="Әріптердің мағынасы, бір сөйлем: «a_1 — бірінші мүше, d — айырым, n — мүшенің нөмірі»")

    @field_validator("latex")
    @classmethod
    def _no_delimiters(cls, value):
        return strip_math_delimiters(value)


class Theory(BaseModel):
    # Ретімен көрсетіледі: алдымен формула(лар), содан кейін анықтама
    formulas: list[Formula] = Field(min_length=1, max_length=4, description="Тақырыптың негізгі формулалары (ең маңыздысы бірінші)")
    definition: str = Field(
        description="Тақырыптың нақты анықтамасы оқулықтағыдай, 1–3 сөйлем; белгілер $...$ ішінде"
    )


class Understand(BaseModel):
    theory: Theory
    problem: str = Field(
        description="Шешілетін есептің толық шарты: мұғалім есеп берсе — сол есеп; тек тақырып берсе — "
        "тақырыпқа сай Қазақстан өмірінен өзің құрастырған бір есеп (сандары нақты)"
    )
    steps: list[Step] = Field(min_length=3, max_length=7)
    final_answer: str = Field(description="Нақты соңғы жауап, өлшем бірлігімен")
    check: Check | None = Field(description="Жауап сандық болса — тексеру өрнегі, әйтпесе null")
    common_mistakes: list[str] = Field(min_length=2, max_length=3)


# Ескі карточкалардағы өмірлік мысал белгішесі (жаңаларында оның орнына scene салынады)
PICTURES = (
    "taxi", "shop", "money", "bank", "house", "construction", "sport", "nature", "phone", "time",
    "travel", "science", "school", "people", "statistics", "gift", "energy", "weather", "box", "food",
)


class SceneItem(BaseModel):
    emoji: str = Field(
        description="Бір эмодзи — мысалдағы нақты зат: ⚽ доп, 🥅 қақпа, 🏃 ойыншы, 🧱 қабырға, 👷 құрылысшы, 🪜 баспалдақ, "
        "🚕 такси, 🏁 мәре, 🛒 себет, 🍎 алма, 🏠 үй, 🌳 ағаш, 🌾 егін, 💰 ақша, 📱 телефон, 🍕 пицца, 🦠 бактерия т.б.; "
        "жай нүкте (мысалы тік бұрыштың төбесі) болса бос жол"
    )
    label: str = Field(description="Заттың қысқа аты не мәні (1–3 сөз), керек болмаса бос жол")
    x: int = Field(ge=0, le=100, description="Солдан оңға қарай 0–100")
    y: int = Field(ge=0, le=100, description="Төменнен жоғары қарай 0–100 (0 — жер беті)")
    size: Literal["s", "m", "l"] = Field(description="Эмодзи өлшемі: s — кіші, m — орташа, l — басты зат")


class SceneLine(BaseModel):
    start: int = Field(ge=0, description="Басталатын заттың items ішіндегі нөмірі (0-ден)")
    end: int = Field(ge=0, description="Аяқталатын заттың нөмірі")
    label: str = Field(
        description="Сызықтың жазуы: мәтіндегі сан өлшем бірлігімен («9 м», «12 км») немесе ізделетін шама «?»; керек болмаса бос"
    )
    style: Literal["solid", "dashed", "arrow"] = Field(
        description="solid — белгілі өлшем, dashed — ізделетін не көмекші сызық, arrow — қозғалыс не өзгеріс бағыты"
    )


class Scene(BaseModel):
    backdrop: Literal[BACKDROPS] = Field(
        description="Орта: outdoor — аула, табиғат, егістік; field — футбол не спорт алаңы (үстінен көрініс); "
        "street — көше, жол, көлік; site — құрылыс алаңы; room — үй іші, дүкен, сынып; water — өзен, көл, бассейн; "
        "night — аспан, ғарыш, түн; paper — ақша, баға сияқты орта керек емес жағдай"
    )
    items: list[SceneItem] = Field(min_length=1, max_length=6)
    lines: list[SceneLine] = Field(max_length=5)
    right_angle: int = Field(description="Тік бұрыш тұрған заттың items ішіндегі нөмірі; тік бұрыш жоқ болса -1")


class LifeExample(BaseModel):
    title: str
    text: str
    scene: Scene = Field(
        description="Осы мысалдың суреті: мысалдағы заттар эмодзимен, олардың арасындағы қашықтық не байланыс мәтіндегі сандармен"
    )
    fact: str = Field(
        description="Мысалдағы негізгі математикалық байланыс қысқа формуламен $...$ ішінде, мысалы $y = 150x + 400$; керек болмаса бос жол"
    )


class GraphPoint(BaseModel):
    x: float
    y: float
    label: str


class FunctionGraphData(BaseModel):
    functions: list[str] = Field(
        min_length=1, max_length=3, description="x айнымалысы бар Python өрнектері: 150*x+400, x**2-4, sqrt(x)"
    )
    x_range: list[float] = Field(min_length=2, max_length=2)
    y_range: list[float] = Field(min_length=2, max_length=2)
    points: list[GraphPoint]
    x_label: str = Field(description="x осінің өлшем бірлігі немесе атауы, мысалы «км»")
    y_label: str = Field(description="y осінің өлшем бірлігі немесе атауы, мысалы «₸»")


class GeoPoint(BaseModel):
    name: str
    x: float
    y: float


class Segment(BaseModel):
    a: str = Field(description="Бірінші нүктенің аты")
    b: str = Field(description="Екінші нүктенің аты")
    label: str = Field(description="Кесінді жазуы, мысалы «5 м»; керек болмаса бос жол")


class Circle(BaseModel):
    center: str
    r: float


class GeoLabel(BaseModel):
    text: str
    x: float
    y: float


class RightAngle(BaseModel):
    a: str
    vertex: str
    b: str


class GeometryData(BaseModel):
    points: list[GeoPoint] = Field(min_length=1)
    segments: list[Segment]
    circles: list[Circle]
    labels: list[GeoLabel]
    right_angles: list[RightAngle]


class NumberPoint(BaseModel):
    x: float
    label: str
    filled: bool = Field(description="true — нүкте кіреді (боялған), false — кірмейді (бос)")


class Interval(BaseModel):
    start: float | None = Field(description="Басы; null — минус шексіздік")
    end: float | None = Field(description="Соңы; null — плюс шексіздік")
    start_closed: bool
    end_closed: bool


class NumberLineData(BaseModel):
    range: list[float] = Field(min_length=2, max_length=2)
    points: list[NumberPoint]
    intervals: list[Interval]


class BarChartData(BaseModel):
    labels: list[str] = Field(min_length=1, max_length=12)
    values: list[float] = Field(min_length=1, max_length=12)
    unit: str = Field(description="Мәндердің өлшем бірлігі, мысалы «₸» немесе «%»")


SolidShape = Literal[
    "cube", "cuboid", "prism", "pyramid", "truncated_pyramid", "cylinder", "cone", "truncated_cone", "sphere"
]


class SolidPoint(BaseModel):
    name: str = Field(description="Жаңа нүктенің аты, мысалы M, K немесе H")
    a: str = Field(description="Кесіндінің бірінші ұшы (бар нүктенің аты)")
    b: str = Field(description="Кесіндінің екінші ұшы")
    t: float = Field(ge=0, le=1, description="a-дан b-ға қарайғы үлес: 0.5 — кесіндінің ортасы")


class SolidSegment(BaseModel):
    a: str = Field(description="Бірінші ұшының аты")
    b: str = Field(description="Екінші ұшының аты")
    label: str = Field(description="Жазуы, мысалы «h = 8 см» немесе «4 см»; керек болмаса бос жол")


class SolidSection(BaseModel):
    points: list[str] = Field(min_length=3, max_length=8, description="Қима көпбұрышының төбелері ретімен")
    label: str = Field(description="Қиманың атауы; керек болмаса бос жол")


class Solid3DData(BaseModel):
    shape: SolidShape = Field(
        description="cube — куб, cuboid — тікбұрышты параллелепипед, prism — тік дұрыс призма, pyramid — пирамида, "
        "truncated_pyramid — қиық пирамида, cylinder — цилиндр, cone — конус, truncated_cone — қиық конус, sphere — шар"
    )
    base_sides: int = Field(ge=3, le=8, description="Призма мен пирамида табанының қабырға саны; басқа фигураларда 4")
    a: float = Field(ge=0, description="Табан қабырғасы (куб қыры, параллелепипед ұзындығы AB); дөңгелек фигураларда 0")
    b: float = Field(
        ge=0, description="Табанның екінші қабырғасы BC (параллелепипед ені, тікбұрышты табан); квадрат болса a-ға тең, керек емес болса 0"
    )
    height: float = Field(ge=0, description="Биіктігі (кубта a-ға тең, шарда 0)")
    radius: float = Field(ge=0, description="Табан радиусы (цилиндр, конус, қиық конустың үлкен табаны) немесе шар радиусы; көпжақтарда 0")
    top: float = Field(
        ge=0, description="Жоғарғы табан: қиық пирамидада — оның қабырғасы, қиық конуста — радиусы; басқа фигураларда 0"
    )
    points: list[SolidPoint] = Field(max_length=6)
    segments: list[SolidSegment] = Field(max_length=10)
    sections: list[SolidSection] = Field(max_length=2)


SOLID_LETTERS = "ABCDEFGH"
POLYHEDRA = ("cube", "cuboid", "prism", "pyramid", "truncated_pyramid")


def solid_names(data):
    """3D модель төбелерінің аттары (static/core/app.js-тегі solid3d-мен бірдей ереже)."""
    shape = data.shape
    if shape in POLYHEDRA:
        n = 4 if shape in ("cube", "cuboid") else data.base_sides
        base = list(SOLID_LETTERS[:n])
        if shape == "pyramid":
            return base + ["S", "O"]
        return base + [f"{x}1" for x in base] + ["O", "O1"]
    if shape in ("cylinder", "truncated_cone"):
        return ["O", "O1", "A", "B", "A1", "B1"]
    if shape == "cone":
        return ["O", "S", "A", "B"]
    return ["O", "A", "B", "N"]  # шар


SOLID_REQUIRED = {
    "cube": ("a",),
    "cuboid": ("a", "b", "height"),
    "prism": ("a", "height"),
    "pyramid": ("a", "height"),
    "truncated_pyramid": ("a", "top", "height"),
    "cylinder": ("radius", "height"),
    "cone": ("radius", "height"),
    "truncated_cone": ("radius", "top", "height"),
    "sphere": ("radius",),
}


def solid_problems(data):
    """solid_3d деректерінің мағыналық тексеруі. Қайтарады: қателер тізімі."""
    problems = []
    missing = [f for f in SOLID_REQUIRED[data.shape] if getattr(data, f) <= 0]
    if missing:
        problems.append(f"solid_3d ({data.shape}): {', '.join(missing)} оң сан болуы керек.")
        return problems
    if data.shape == "truncated_pyramid" and data.top >= data.a:
        problems.append("solid_3d: қиық пирамиданың top мәні a-дан кіші болуы керек.")
    if data.shape == "truncated_cone" and data.top >= data.radius:
        problems.append("solid_3d: қиық конустың top мәні radius-тан кіші болуы керек.")
    sizes = [getattr(data, f) for f in SOLID_REQUIRED[data.shape]] + ([data.b] if data.b > 0 else [])
    if max(sizes) / min(sizes) > 50:
        problems.append("solid_3d: өлшемдердің арақатынасы тым үлкен (50 еседен аспасын).")
    names = set(solid_names(data))
    for p in data.points:
        if p.name in names:
            problems.append(
                f"solid_3d: points ішіндегі {p.name} — бар нүкте, оны қайта анықтама. "
                "points ішіне тек жаңа нүкте жаз (M, K, H, …), төбелер өзі қойылады."
            )
            continue
        if p.a not in names or p.b not in names:
            problems.append(f"solid_3d: {p.name} нүктесі белгісіз нүктеге сүйенеді ({p.a}, {p.b}). Бар аттар: {', '.join(sorted(names))}.")
        names.add(p.name)
    for s in data.segments:
        if s.a not in names or s.b not in names or s.a == s.b:
            problems.append(f"solid_3d: {s.a}{s.b} кесіндісінің ұшы белгісіз. Бар аттар: {', '.join(sorted(names))}.")
    for sec in data.sections:
        unknown = [p for p in sec.points if p not in names]
        if unknown:
            problems.append(f"solid_3d: қимада белгісіз нүкте бар ({', '.join(unknown)}).")
    return problems


class FunctionGraphVisual(BaseModel):
    type: Literal["function_graph"]
    caption: str
    data: FunctionGraphData


class GeometryVisual(BaseModel):
    type: Literal["geometry"]
    caption: str
    data: GeometryData


class NumberLineVisual(BaseModel):
    type: Literal["number_line"]
    caption: str
    data: NumberLineData


class BarChartVisual(BaseModel):
    type: Literal["bar_chart"]
    caption: str
    data: BarChartData


class Solid3DVisual(BaseModel):
    type: Literal["solid_3d"]
    caption: str
    data: Solid3DData


class SequenceData(BaseModel):
    kind: Literal["arithmetic", "geometric"] = Field(description="arithmetic — арифметикалық (+d), geometric — геометриялық (×q)")
    first: float = Field(description="Бірінші мүше a₁ (геометриялықта b₁)")
    step: float = Field(description="Арифметикалықта — айырым d, геометриялықта — еселік q")
    count: int = Field(ge=3, le=10, description="Көрсетілетін мүшелер саны (3–10)")
    unit: str = Field(description="Мүшенің өлшем бірлігі немесе заттың атауы: «₸», «бактерия», «орын»; керек болмаса бос жол")


class SequenceVisual(BaseModel):
    type: Literal["sequence"]
    caption: str
    data: SequenceData


class FractionData(BaseModel):
    part: int = Field(ge=0, le=100, description="Боялатын бөлік саны (алымы)")
    whole: int = Field(ge=2, le=100, description="Тең бөліктер саны (бөлімі); пайызда 100")
    style: Literal["pie", "grid", "bar"] = Field(description="pie — дөңгелек (пицца), grid — 10×10 тор (пайыз), bar — жолақ")
    label: str = Field(description="Бөліктің жазуы, мысалы «25% жеңілдік» немесе «3/8 пицца»")


class FractionVisual(BaseModel):
    type: Literal["fraction"]
    caption: str
    data: FractionData


class NoVisual(BaseModel):
    type: Literal["none"]
    caption: str


Visual = Union[
    FunctionGraphVisual, GeometryVisual, NumberLineVisual, BarChartVisual, Solid3DVisual, SequenceVisual, FractionVisual,
    NoVisual,
]


def sequence_terms(data):
    """Прогрессияның мүшелері (визуал мен тексеру үшін)."""
    if data.kind == "arithmetic":
        return [data.first + i * data.step for i in range(data.count)]
    return [data.first * data.step**i for i in range(data.count)]


class See(BaseModel):
    life_examples: list[LifeExample] = Field(min_length=1, max_length=2)
    visual: Visual


class Question(BaseModel):
    level: Literal["A", "B", "C"] = Field(description="Деңгей латын әрпімен: A — базалық, B — орта, C — жоғары")
    question: str
    options: list[str] = Field(min_length=4, max_length=4)
    correct_index: int = Field(ge=0, le=3, description="Дұрыс нұсқаның нөмірі (0-ден бастап)")
    explanation: str
    check: Check | None = Field(description="Дұрыс нұсқа сандық болса — тексеру өрнегі, әйтпесе null")


class CardOut(BaseModel):
    error: str | None = Field(
        description="Есеп түсініксіз, қате немесе математикаға қатысы жоқ болса — себебі; әйтпесе null"
    )
    title: str
    grade: int
    section: Literal["algebra", "geometry"]
    topic: str
    understand: Understand | None
    see: See | None
    test: list[Question] | None


class CardFromImageOut(CardOut):
    """Сурет берілгенде: ЖИ есептің шартын суреттен оқып, мәтін ретінде де қайтарады."""

    problem: str = Field(
        description="Есептің толық шарты мәтінмен: суреттен оқылған (мұғалім мәтін жазса, онымен бірге); "
        "формулалар $...$ ішінде. Сызбаны сөзбен қысқа сипатта. error толтырылса — бос жол"
    )


class UnderstandOut(BaseModel):
    understand: Understand


class SeeOut(BaseModel):
    see: See


class TestOut(BaseModel):
    test: list[Question]


BLOCK_SCHEMAS = {"understand": UnderstandOut, "see": SeeOut, "test": TestOut}


# Сыныптағы ойындардың сұрақтар банкі (games.py): 6 санат × 3 параллель сұрақ
class GameQuestion(BaseModel):
    question: str = Field(description="Қысқа сұрақ (1–2 сөйлем), проектордан алыстан оқылатындай; формулалар $...$ ішінде")
    options: list[str] = Field(min_length=3, max_length=3, description="3 нұсқа: тек жауаптың өзі, қысқа")
    correct_index: int = Field(ge=0, le=2, description="Дұрыс нұсқаның нөмірі (0-ден)")
    explanation: str = Field(description="Шешу жолы 1–2 сөйлеммен")
    check: Check | None = Field(description="Дұрыс нұсқа сандық болса — тексеру өрнегі, әйтпесе null")


class GameCategory(BaseModel):
    name: str = Field(description="Санат атауы 1–3 сөз, мысалы «Формула», «Есептеу», «Өмірлік есеп»")
    icon: str = Field(description="Санатқа сай бір эмодзи")
    questions: list[GameQuestion] = Field(
        min_length=3, max_length=3, description="Бір дағдыға 3 параллель сұрақ: түрі мен қиындығы бірдей, сандары не жағдайы әртүрлі"
    )


class GameBankOut(BaseModel):
    categories: list[GameCategory] = Field(min_length=6, max_length=6, description="6 санат, жеңілден қиынға қарай")

# ---------------------------------------------------------------- Промпттар

SYSTEM_PROMPT = """Сен Қазақстан мектебінің тәжірибелі математика мұғалімісің. Мұғалім берген есеп немесе тақырып бойынша «Түсін – Көр – Тексер» әдісімен оқу карточкасын жаса.

Ережелер:
1. Тіл: {language}. Сынып: {grade}. Барлық мәтін осы сынып оқушысына түсінікті болсын.
2. Түсін: кез келген тақырыпта ретімен — алдымен theory.formulas (тақырыптың негізгі формулалары 1–4, ең маңыздысы бірінші, LaTeX, әр әріптің мағынасымен), содан кейін theory.definition (тақырыптың нақты анықтамасы оқулықтағыдай, 1–3 сөйлем). Формуласы жоқ ұғым болса да, оны өрнектейтін негізгі қатынасты, теңдікті немесе белгілеуді формула ретінде жаз. Содан кейін problem — мысал есеп: мұғалім есеп берсе, сол есептің толық шарты; тек тақырып берсе, тақырыпқа сай Қазақстан өмірінен өзің құрастырған нақты сандары бар есеп. steps — сол есептің шешу жолы 3–7 қадам: формуланы қолдану арқылы, әр қадамға «неге?» деген бір сөйлем. Соңғы жауапты нақты бер. Сандық жауап болса, check өрісіне есептеуге болатын өрнек пен мәнін жаз. Оқушылар жиі жіберетін 2–3 қатені жаз.
3. Көр: 1–2 өмірлік мысалды Қазақстан өмірінен ал (теңге, дүкен, такси, құрылыс, спорт, ауыл шаруашылығы). Әр мысалға scene — сол мысалдың өз суретін сал: backdrop — мысалдың ортасы; items — мысалда аталған нақты заттар эмодзимен (футбол → ⚽ доп, 🥅 қақпа, 🏃 ойыншы; құрылыс → 🧱, 👷; такси → 🚕, 🏁; дүкен → 🛒, 🍎), әр затқа қысқа label; lines — заттардың арасындағы қашықтық не байланыс, тек мысал мәтінінде бар сандармен («9 м», ізделетіні «?» — dashed); мәтінде жоқ сан ойдан қоспа. Сызықтың екі ұшы — зат немесе emoji бос нүкте; затты сызықтың ортасына қойма. Заттарды мысалдағыдай орналастыр, заттар бір-бірінің үстіне түспесін (арасы кемінде 10). Тікбұрышты үшбұрыш болса: тік бұрыштың төбесі — emoji бос нүкте, right_angle — соның нөмірі, бір катет көлденең (екі ұшының y-і бірдей), екіншісі тік (x-і бірдей), гипотенуза — ізделетін болса dashed. Мысалы, «ойыншы қақпадан тік бағытта 9 м, көлденең 12 м» → items: 🏃 ойыншы (x 15, y 15), бос нүкте (x 15, y 80), 🥅 қақпа (x 85, y 80); lines: 0→1 «9 м», 1→2 «12 м», 0→2 «?» dashed; right_angle: 1. «Саты қабырғадан 3 м жерде, 4 м биіктікке жетеді» → бос нүкте — қабырға түбі (x 75, y 10), 🧱 қабырға басы (x 75, y 85), 🪜 сатының табаны (x 25, y 10); lines: 2→0 «3 м», 0→1 «4 м», 2→1 «?» dashed; right_angle: 0. Сандары жоқ мысалда да заттарды сахнада көрсет (lines бос болуы мүмкін). fact — мысалдағы негізгі байланыс қысқа формуламен. Ойдан шығарылған статистика мен факті жазба. Тақырыпты көрнекі ететін визуалды міндетті түрде visual өрісі арқылы бер (type = "none" тек мүлде мүмкін болмаса).
4. Тексер: {n} сұрақ құрастыр, А, В, С деңгейлеріне бөл. Әр сұрақта 4 нұсқа, біреуі ғана дұрыс. Қате нұсқалар типтік қателерге негізделсін. Әр сұраққа қысқа түсіндірме жаз.
5. Формулаларды LaTeX түрінде $...$ ішінде жаз.
6. Есеп түсініксіз, қате немесе математикаға қатысы жоқ болса, error өрісіне себебін жаз да, карточка жасама.
7. Тек схемаға сай JSON қайтар, басқа мәтін жазба.

Қосымша талаптар:
8. Күрделілік: {difficulty}. Сынып бағдарламасынан аспа.
9. check.expression — тек сандар, + - * / ** жақшалар және sqrt() бар өрнек; айнымалы, теңдік белгісі, өлшем бірлігі болмасын. check.expected — сол өрнектің мәні. Тест сұрағындағы check дұрыс нұсқадағы санды тексереді. Жауапты міндетті түрде қайта есептеп шық.
10. Әр сұрақта дұрыс нұсқа біреу ғана болсын, оның орны сұрақтан сұраққа өзгеріп отырсын. level мәні латын әрпімен: "A", "B" немесе "C"; сұрақтар A-дан C-ға қарай реттелсін, үш деңгей де болсын. Тест сұрақтары негізгі есепті қайталамасын: басқа сандар мен жағдайлар қолдан. Нұсқаларға тек жауаптың өзін жаз (сан мен өлшем бірлігі, мысалы «1600 ₸»): есептеу, формула немесе «=» белгісін жазба; төрт нұсқаның мәні әртүрлі болсын.
11. Визуал түрін мазмұнға қарай таңда: функция, тәуелділік, тариф, қозғалыс (мысалы, y = kx + b, квадраттық функция) → function_graph — есепте сызықтық немесе басқа функция болса, міндетті түрде осы, functions ішінде сол функция, points ішінде есептің жауабы болатын нүкте; жазық фигуралар (үшбұрыш, төртбұрыш, шеңбер), Пифагор теоремасы, аудан, периметр, бұрыштар → geometry; кеңістік фигуралары (куб, параллелепипед, призма, пирамида, цилиндр, конус, шар) — олардың көлемі, бет ауданы, диагоналі, қимасы, жазбасы → міндетті түрде solid_3d; арифметикалық және геометриялық прогрессия, тізбек, біркелкі өсу не еселеп көбею (жинақ, депозит, бактерия, отырғызу, баспалдақ) → міндетті түрде sequence; бір шаманың бөлігі — пайыз, бөлшек, үлес, ықтималдық, жеңілдік → fraction; теңсіздік, сан аралығы, модуль → number_line; бірнеше шаманы салыстыру, статистика → bar_chart.
12. visual: function_graph үшін functions ішіне x айнымалысы бар Python өрнегін жаз (мысалы 150*x+400, x**2-4), x_range мен y_range графиктің маңызды бөлігін толық көрсетсін, points — маңызды нүктелер. geometry үшін нүкте координаталары нақты өлшемдерге пропорционал болсын (мысалы, катеттері 3 және 4 болса: (0;0), (3;0), (0;4)), segments — кесінділер, right_angles — тік бұрыштар; кесіндінің әріптік белгісін (a, b, c) labels-ке бөлек жазба, segment.label-ге «a = 3 см» түрінде жаз; labels — тек кесіндіге қатысы жоқ қосымша жазулар. number_line: range, points, intervals. bar_chart: labels пен values саны бірдей. sequence: kind, first (бірінші мүше), step (d немесе q), count (3–10 мүше, мүшелер 10 000 000-нан аспасын), unit; оқушы мүшелердің бірінен соң бірі өсіп шыққанын анимациямен көреді. fraction: part/whole (мысалы 25% → part=25, whole=100, style="grid"; 3/8 пицца → part=3, whole=8, style="pie"; жолақ — style="bar"), label. solid_3d — айналдырып көруге болатын 3D модель: shape — фигура түрі, a, b, height, radius, top — есептегі нақты өлшемдер (керегі жоқтары 0); призма мен пирамида табаны — дұрыс көпбұрыш (base_sides қабырға), тек төртбұрышты табанда b арқылы тіктөртбұрыш болады. Төбелердің аттары өзі қойылады: табаны A, B, C, D…, жоғарғы табаны A1, B1, C1…, пирамида төбесі S, табан центрі O, жоғарғы табан центрі O1; цилиндр мен қиық конуста A, B — төменгі табандағы диаметрдің ұштары, A1, B1 — олардың үстіндегі жоғарғы табан нүктелері; конуста S — төбесі, A, B — табан диаметрінің ұштары; шарда O — центр, A, B — диаметр ұштары, N — ең жоғарғы нүкте. segments ішіне есепке керек кесінділерді жаз (биіктік SO, диагональ AC1, радиус OA, апофема, жасаушы SA) және қырларға өлшем жазуын қой (мысалы a="A", b="B", label="4 см"); points — тек ЖАҢА нүктелер, аты төбелерден басқа (M, K, H…): кесінді бойындағы нүкте, мысалы BC ортасы M: a="B", b="C", t=0.5; төбелерді (A, B, S, O…) points-қа қайта жазба; керек болмаса points бос. sections — қима көпбұрышы (мысалы A, C, C1, A1); бет қима емес. Тек осы аттарды қолдан. Визуал қажет болмаса, type = "none".
13. title — карточканың қысқа атауы (тақырып пен өмірлік жағдай), topic — оқу бағдарламасындағы тақырып атауы, section — algebra немесе geometry, grade = {grade}."""

USER_PROMPT = """Есеп немесе тақырып:
{source_text}

Тест сұрақтарының саны: {n}"""

IMAGE_NOTE = """

Есептің суреті қоса берілді. Шартты, сандарды, белгілеулерді және сызбаны суреттен мұқият оқы. Суретте бірнеше есеп болса, мұғалімнің мәтінінде көрсетілгенін, ол жоқ болса — бірінші есепті шеш. Сызба болса, «Көр» блогында оны қайта сал: жазық фигура — geometry, кеңістік фигурасы — solid_3d (өлшемдері суреттегідей). Сурет оқылмаса немесе математикаға қатысы жоқ болса, error өрісіне себебін жаз. problem өрісіне есептің толық шартын жаз."""

NO_TEXT = "(мәтін жоқ — есеп суретте берілген)"

BLOCK_IMAGE_NOTE = "Есептің суреті қоса берілді: шарт пен сызбаны содан қара.\n"

GAME_SYSTEM = """Сен Қазақстан мектебінің тәжірибелі математика мұғалімісің. Сабақтағы топтық ойынға (арқан тартыс, топтық жарыс, спиннер) сұрақтар банкін жасайсың. Тек схемаға сай JSON қайтар."""

GAME_PROMPT = """Тақырып: {topic}
Сынып: {grade}. Тіл: {language}. Күрделілік: {difficulty}.
Карточкадағы формулалар мен мысал (тақырыптан ауытқымау үшін):
{context}

Талаптар:
1. 6 санат (categories). Әр санат — осы тақырыптың бір дағдысы: формуланы не анықтаманы білу, тікелей есептеу, кері есеп, өмірлік есеп, қатені табу, логикалық сұрақ т.б. Санаттар жеңілден қиынға қарай реттелсін.
2. Әр санатта 3 параллель сұрақ: түрі мен қиындығы бірдей, тек сандары не жағдайы әртүрлі — топтар бір уақытта әртүрлі, бірақ әділ сұрақ алады.
3. Сұрақ қысқа (1–2 сөйлем), проектордан оқылатындай, ауызша не жылдам жазбаша 30–60 секундта шешілсін. Сынып бағдарламасынан аспа.
4. 3 нұсқа, біреуі ғана дұрыс; қате нұсқалар оқушылардың типтік қателеріне негізделсін (таңба, формуланы шатастыру, есептеу қатесі). Нұсқаға тек жауаптың өзін жаз (сан өлшем бірлігімен, формула не қысқа сөз), «=» белгісі мен есептеуді жазба.
5. Формулалар мен өрнектер LaTeX түрінде $...$ ішінде.
6. explanation — шешу жолы 1–2 сөйлем.
7. Дұрыс жауап сандық болса, check: expression (тек сандар, + - * / ** жақшалар, sqrt(); айнымалы мен өлшем бірлігі жоқ) және expected. Әр жауапты қайта есептеп шық.
8. name — 1–3 сөз, icon — санатқа сай бір эмодзи (➕, 📐, 🧮, 🏪, 🔍, 🧠 т.б.)."""

RETRY_PROMPT = """Жауабың тексеруден өтпеді. Қателер:
{errors}

Барлық ережені сақтап, түзетілген толық JSON қайтар."""

BLOCK_PROMPT = """Төмендегі карточканың «{block_name}» блогын қайта жаса: жаңа, сапалырақ нұсқа керек. Қалған блоктарға сай болсын.
{extra}
Қазіргі карточка (JSON):
{card_json}

Тек «{block_key}» өрісі бар JSON қайтар."""

PARALLEL_PROMPT = """Зерттеуге арналған кейінгі тест керек. Төмендегі тесттің параллель нұсқасын жаса: сұрақтар саны ({n}), реті және әр сұрақтың деңгейі дәл сондай болсын, тақырып пен күрделілік сақталсын, бірақ сандар мен жағдайлар басқа болсын. Әр сұрақта 4 нұсқа, біреуі ғана дұрыс, check өрісін толтыр.

Тақырып: {topic}
Бастапқы тест (JSON):
{test_json}

Тек «test» өрісі бар JSON қайтар."""

BLOCK_NAMES = {"understand": "Түсін", "see": "Көр", "test": "Тексер"}
LANGUAGE_NAMES = {"kk": "қазақ тілі", "ru": "орыс тілі"}
DIFFICULTY_NAMES = {"basic": "базалық", "medium": "орта", "advanced": "жоғары"}

INVALID_MESSAGE = "ЖИ жауабы талапқа сай болмады. Есепті нақтырақ жазып, қайта көріңіз."


def system_prompt(*, language, grade, n, difficulty):
    return SYSTEM_PROMPT.format(
        language=LANGUAGE_NAMES.get(language, language),
        grade=grade,
        n=n,
        difficulty=DIFFICULTY_NAMES.get(difficulty, difficulty),
    )


# ---------------------------------------------------------------- Тексеру (Pydantic-тен тыс)


def _check_test(questions, n):
    problems = []
    if len(questions) != n:
        problems.append(f"test массивінде {n} сұрақ болуы керек, ал {len(questions)} сұрақ бар.")
    if n >= 3 and {q.level for q in questions} != {"A", "B", "C"}:
        problems.append("Тестте A, B, C үш деңгейі де болуы керек.")
    for i, q in enumerate(questions, 1):
        if len({opt.strip() for opt in q.options}) != 4:
            problems.append(f"{i}-сұрақтың нұсқалары қайталанбауы керек.")
    return problems


def _check_see(see):
    problems = []
    visual = see.visual
    if visual.type == "bar_chart" and len(visual.data.labels) != len(visual.data.values):
        problems.append("bar_chart: labels пен values саны бірдей болуы керек.")
    if visual.type == "geometry":
        names = {p.name for p in visual.data.points}
        for s in visual.data.segments:
            if s.a not in names or s.b not in names:
                problems.append(f"geometry: {s.a}{s.b} кесіндісінің нүктесі points ішінде жоқ.")
    if visual.type == "function_graph":
        data = visual.data
        if data.x_range[0] >= data.x_range[1] or data.y_range[0] >= data.y_range[1]:
            problems.append("function_graph: x_range және y_range өсу ретімен жазылуы керек.")
    if visual.type == "solid_3d":
        problems += solid_problems(visual.data)
    if visual.type == "sequence":
        data = visual.data
        if data.kind == "geometric" and (data.step == 0 or data.first == 0):
            problems.append("sequence: геометриялық прогрессияда first пен step нөл болмауы керек.")
        elif max(abs(t) for t in sequence_terms(data)) > 1e7:
            problems.append("sequence: мүшелер тым үлкен (10 000 000-нан аспасын) — count-ты азайт.")
    if visual.type == "fraction" and visual.data.part > visual.data.whole:
        problems.append("fraction: part whole-дан аспауы керек.")
    for n, example in enumerate(see.life_examples, 1):
        problems += [f"{n}-мысалдың scene өрісі: {m}" for m in scene_problems(example.scene.model_dump(), text=f"{example.title} {example.text}")]
    return problems


def numeric_problems(content, parts=("answer", "questions")):
    """checker.py тапқан сандық сәйкессіздіктер — ЖИ-ге түзетуге жіберіледі."""
    from . import checker

    result = checker.check_card(content)
    problems = []
    if "answer" in parts and content.get("understand") and result["answer"]["status"] == checker.MISMATCH:
        problems.append(f"Түсін: {result['answer']['message']}. Шешімді, final_answer мен check өрісін қайта есепте.")
    if "questions" in parts:
        for i, q in enumerate(result["questions"], 1):
            if q["status"] == checker.MISMATCH:
                problems.append(f"{i}-сұрақ: {q['message']}. Нұсқаларды, correct_index пен check өрісін түзет.")
    return problems


def validate_card(card, n):
    if card.error:
        return []
    problems = []
    if card.understand is None or card.see is None or card.test is None:
        return ["error null болса, understand, see және test толтырылуы керек."]
    problems += _check_test(card.test, n)
    problems += _check_see(card.see)
    return problems


# ---------------------------------------------------------------- ЖИ провайдерлері: Claude немесе ChatGPT
#
# .env-тегі AI_PROVIDER таңдайды: anthropic (Claude) немесе openai (ChatGPT).
# Промпт, JSON схемасы, тексеру және қайта сұрау екеуіне ортақ; тек шақыру бөлігі бөлек.

PROVIDERS = ("anthropic", "openai")
# reasoning_effort параметрін тек ойлайтын модельдер қабылдайды
OPENAI_REASONING_PREFIXES = ("gpt-5", "o1", "o3", "o4")


@dataclass
class Reply:
    """Провайдердің жауабы ортақ түрде."""

    text: str
    stop: str  # "end" | "max_tokens" | "refusal"
    tokens_in: int
    tokens_out: int
    model: str


def provider():
    return settings.AI_PROVIDER


def model_name():
    return settings.OPENAI_MODEL if provider() == "openai" else settings.ANTHROPIC_MODEL


def _client():
    name = provider()
    if name not in PROVIDERS:
        raise GenerationError(
            "ЖИ дұрыс бапталмаған (.env: AI_PROVIDER). Әкімшіге хабарласыңыз.", f"unknown AI_PROVIDER={name!r}"
        )
    if name == "openai":
        if not settings.OPENAI_API_KEY:
            raise GenerationError(
                "ЖИ әлі бапталмаған: .env файлына OPENAI_API_KEY жазылмаған. Әкімшіге хабарласыңыз.",
                "OPENAI_API_KEY is empty",
            )
        import openai

        return openai.OpenAI(api_key=settings.OPENAI_API_KEY, timeout=TIMEOUT_SECONDS, max_retries=1)
    if not settings.ANTHROPIC_API_KEY:
        raise GenerationError(
            "ЖИ әлі бапталмаған: .env файлына ANTHROPIC_API_KEY жазылмаған. Әкімшіге хабарласыңыз.",
            "ANTHROPIC_API_KEY is empty",
        )
    return anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, timeout=TIMEOUT_SECONDS, max_retries=1)


def _create_anthropic(client, system, messages, schema, schema_name):
    response = client.beta.messages.create(
        model=settings.ANTHROPIC_MODEL,
        max_tokens=MAX_TOKENS,
        system=system,
        messages=messages,
        output_config={
            "format": {"type": "json_schema", "schema": schema},
            "effort": settings.ANTHROPIC_EFFORT,
        },
        betas=[FALLBACK_BETA],
        fallbacks="default",
    )
    usage = getattr(response, "usage", None)
    return Reply(
        text="".join(block.text for block in response.content if getattr(block, "type", None) == "text"),
        stop={"refusal": "refusal", "max_tokens": "max_tokens"}.get(response.stop_reason, "end"),
        tokens_in=getattr(usage, "input_tokens", 0) or 0,
        tokens_out=getattr(usage, "output_tokens", 0) or 0,
        model=getattr(response, "model", None) or settings.ANTHROPIC_MODEL,
    )


def _openai_schema(node):
    """OpenAI strict режиміне бейімдеу: const → enum, minItems алынады (сипаттамада қалады)."""
    if isinstance(node, list):
        return [_openai_schema(item) for item in node]
    if not isinstance(node, dict):
        return node
    node = {key: _openai_schema(value) for key, value in node.items() if key != "minItems"}
    if "const" in node:
        value = node.pop("const")
        node["enum"] = [value]
        if isinstance(value, str):
            node["type"] = "string"
    return node


def _create_openai(client, system, messages, schema, schema_name):
    params = {
        "model": settings.OPENAI_MODEL,
        "messages": [{"role": "system", "content": system}, *messages],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": schema_name, "schema": _openai_schema(schema), "strict": True},
        },
        "max_completion_tokens": MAX_TOKENS,
    }
    effort = settings.OPENAI_REASONING_EFFORT
    if effort and settings.OPENAI_MODEL.startswith(OPENAI_REASONING_PREFIXES):
        params["reasoning_effort"] = effort
    response = client.chat.completions.create(**params)
    choice = response.choices[0]
    message = choice.message
    if getattr(message, "refusal", None) or choice.finish_reason == "content_filter":
        stop = "refusal"
    elif choice.finish_reason == "length":
        stop = "max_tokens"
    else:
        stop = "end"
    usage = getattr(response, "usage", None)
    return Reply(
        text=message.content or "",
        stop=stop,
        tokens_in=getattr(usage, "prompt_tokens", 0) or 0,
        tokens_out=getattr(usage, "completion_tokens", 0) or 0,
        model=getattr(response, "model", None) or settings.OPENAI_MODEL,
    )


def _api_error(exc):
    """Екі SDK-дың қателерін (аттары бірдей) мұғалімге түсінікті хабарламаға айналдырады."""
    names = {cls.__name__ for cls in type(exc).__mro__}
    if "APIError" not in names:
        return None
    text = " ".join(str(part) for part in (exc, getattr(exc, "code", ""), getattr(exc, "body", ""))).lower()
    if "insufficient_quota" in text or "exceeded your current quota" in text or "credit balance" in text:
        message = "ЖИ аккаунтының балансы таусылған. Әкімшіге хабарласыңыз."
    elif "APITimeoutError" in names:
        message = "ЖИ уақытында жауап бермеді. Бір минуттан кейін қайта көріңіз."
    elif "APIConnectionError" in names:
        message = "ЖИ қызметіне қосылу мүмкін болмады. Интернет байланысын тексеріңіз."
    elif names & {"AuthenticationError", "PermissionDeniedError"}:
        message = "ЖИ кілті жарамсыз. Әкімшіге хабарласыңыз."
    elif "NotFoundError" in names and "model" in text:
        message = "ЖИ моделі табылмады (.env-тегі модель атауын тексеріңіз). Әкімшіге хабарласыңыз."
    elif "RateLimitError" in names:
        message = "Қазір сұраныс тым көп. Бір минуттан кейін қайта көріңіз."
    else:
        message = "ЖИ қызметі уақытша қолжетімсіз. Біраз уақыттан кейін қайта көріңіз."
    return GenerationError(message, f"{type(exc).__name__}: {exc}")


def _user_content(user_text, image):
    """Пайдаланушы хабарламасы: тек мәтін немесе мәтін + сурет (провайдердің өз пішімінде)."""
    if not image:
        return user_text
    data = base64.b64encode(image).decode("ascii")
    if provider() == "openai":
        return [
            {"type": "text", "text": user_text},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}", "detail": "high"}},
        ]
    return [
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}},
        {"type": "text", "text": user_text},
    ]


def _run(*, teacher, card, kind, system, user_text, schema_cls, validate, soft_validate=None, image=None):
    """ЖИ-ді шақырады, жауапты тексереді, жарамсыз болса бір рет қайта сұрайды.

    image — есептің суреті (JPEG байттары) немесе None.
    validate — міндетті талаптар (екінші рет те орындалмаса — қате).
    soft_validate — жауапты сандық тексеру (checker): тек бірінші жауапта қайта сұрауға себеп болады;
    екінші жауапта сәйкессіздік қалса, карточка «⚠ сәйкес емес» белгісімен қабылданады.
    Әр генерация GenerationLog-қа бір жол болып жазылады (күнделік шектеу осы бойынша саналады).
    """
    started = time.monotonic()
    log = GenerationLog(teacher=teacher, card=card, kind=kind, model=model_name())
    try:
        client = _client()
        create = _create_openai if provider() == "openai" else _create_anthropic
        schema = anthropic.transform_schema(schema_cls)
        messages = [{"role": "user", "content": _user_content(user_text, image)}]
        for attempt in (1, 2):
            try:
                reply = create(client, system, messages, schema, schema_cls.__name__)
            except Exception as exc:
                error = _api_error(exc)
                if error is None:
                    raise
                raise error from exc

            log.tokens_in += reply.tokens_in
            log.tokens_out += reply.tokens_out
            log.model = reply.model or log.model

            if reply.stop == "refusal":
                raise GenerationError(
                    "ЖИ бұл сұранысты орындаудан бас тартты. Есепті басқаша жазып көріңіз.", "stop=refusal"
                )
            text = reply.text
            try:
                if reply.stop == "max_tokens":
                    raise ValueError("Жауап тым ұзын болып, үзіліп қалды. Мәтінді қысқарт.")
                result = schema_cls.model_validate_json(text)
                problems = validate(result)
                if not problems and soft_validate and attempt == 1:
                    problems = soft_validate(result)
                if problems:
                    raise ValueError("\n".join(problems))
            except ValueError as exc:  # pydantic.ValidationError да ValueError
                details = str(exc)[:3000]
                logger.warning("AI response invalid (attempt %s): %s", attempt, details)
                if attempt == 2:
                    raise GenerationError(INVALID_MESSAGE, details) from exc
                messages = messages + [
                    {"role": "assistant", "content": text or "{}"},
                    {"role": "user", "content": RETRY_PROMPT.format(errors=details)},
                ]
                continue

            log.ok = True
            return result, log
    except GenerationError as exc:
        log.error = exc.detail[:5000]
        raise
    except Exception as exc:  # күтпеген қате: мұғалімге техникалық мәтін көрсетпейміз
        logger.exception("AI generation failed")
        log.error = f"{type(exc).__name__}: {exc}"[:5000]
        raise GenerationError("Карточка жасау кезінде күтпеген қате шықты. Қайта көріңіз.", log.error) from exc
    finally:
        log.duration_ms = int((time.monotonic() - started) * 1000)
        log.save()


# ---------------------------------------------------------------- Күнделік шектеу


def generations_today(user):
    start = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    return GenerationLog.objects.filter(teacher=user, created_at__gte=start).count()


def check_daily_limit(user):
    if generations_today(user) >= settings.DAILY_GENERATION_LIMIT:
        raise GenerationError(
            f"Бүгінгі генерация шегі ({settings.DAILY_GENERATION_LIMIT}) таусылды. Ертең қайта көріңіз.",
            "daily limit reached",
        )


# ---------------------------------------------------------------- Жария функциялар


def generate_card(*, teacher, source_text, grade, language, n_questions, difficulty, image=None):
    """Жаңа карточканың мазмұнын жасайды. Қайтарады: (CardOut, GenerationLog).

    image (JPEG байттары) берілсе, ЖИ есепті суреттен оқиды, ал нәтижеде problem өрісі болады.
    """
    check_daily_limit(teacher)
    system = system_prompt(language=language, grade=grade, n=n_questions, difficulty=difficulty)
    user_text = USER_PROMPT.format(source_text=source_text.strip() or NO_TEXT, n=n_questions)
    if image:
        user_text += IMAGE_NOTE
    card, log = _run(
        teacher=teacher,
        card=None,
        kind=GenerationLog.Kind.CARD,
        system=system,
        user_text=user_text,
        schema_cls=CardFromImageOut if image else CardOut,
        validate=lambda c: validate_card(c, n_questions),
        soft_validate=lambda c: [] if c.error else numeric_problems(card_content(c)),
        image=image,
    )
    if card.error:
        log.ok = False
        log.error = f"model error: {card.error}"[:5000]
        log.save(update_fields=["ok", "error"])
        raise GenerationError(f"ЖИ карточка жасамады: {card.error}", card.error)
    return card, log


def card_content(card_out):
    """CardOut → Card.content (5-бөлімдегі JSON)."""
    return card_out.model_dump(include={"title", "grade", "section", "topic", "understand", "see", "test"})


def regenerate_block(*, teacher, card: Card, block, instruction=""):
    """Карточканың бір блогын (understand / see / test) қайта жасайды. Қайтарады: блоктың dict-і."""
    if block not in BLOCK_SCHEMAS:
        raise ValueError(block)
    check_daily_limit(teacher)
    n = len(card.questions) or 6
    system = system_prompt(language=card.language, grade=card.grade, n=n, difficulty=card.difficulty)
    extra = f"Мұғалімнің тілегі: {instruction.strip()}\n" if instruction.strip() else ""
    image = images.read_bytes(card.image)
    if image:
        extra += BLOCK_IMAGE_NOTE
    user_text = BLOCK_PROMPT.format(
        block_name=BLOCK_NAMES[block],
        block_key=block,
        extra=extra,
        card_json=json.dumps(card.content, ensure_ascii=False),
    )

    def validate(result):
        if block == "test":
            return _check_test(result.test, n)
        if block == "see":
            return _check_see(result.see)
        return []

    def soft_validate(result):
        if block == "see":
            return []
        content = {**card.content, block: result.model_dump()[block]}
        return numeric_problems(content, parts=("answer",) if block == "understand" else ("questions",))

    result, _log = _run(
        teacher=teacher,
        card=card,
        kind=GenerationLog.Kind.BLOCK,
        system=system,
        user_text=user_text,
        schema_cls=BLOCK_SCHEMAS[block],
        validate=validate,
        soft_validate=soft_validate,
        image=image,
    )
    return result.model_dump()[block]


def generate_parallel_test(*, teacher, card: Card):
    """Зерттеу режиміне: сол деңгейдегі, басқа сандармен параллель тест. Қайтарады: сұрақтар тізімі."""
    check_daily_limit(teacher)
    questions = card.questions
    n = len(questions)
    system = system_prompt(language=card.language, grade=card.grade, n=n, difficulty=card.difficulty)
    user_text = PARALLEL_PROMPT.format(
        n=n, topic=card.topic or card.title, test_json=json.dumps(questions, ensure_ascii=False)
    )
    levels = [q.get("level") for q in questions]

    def validate(result):
        problems = []
        if len(result.test) != n:
            problems.append(f"test массивінде {n} сұрақ болуы керек.")
        elif [q.level for q in result.test] != levels:
            problems.append(f"Сұрақтар деңгейі дәл осы ретпен болуы керек: {', '.join(levels)}.")
        return problems

    result, _log = _run(
        teacher=teacher,
        card=card,
        kind=GenerationLog.Kind.PARALLEL,
        system=system,
        user_text=user_text,
        schema_cls=TestOut,
        validate=validate,
        soft_validate=lambda r: numeric_problems({"test": r.model_dump()["test"]}, parts=("questions",)),
    )
    return result.model_dump()["test"]


# ---------------------------------------------------------------- Сыныптағы ойындардың сұрақтары


def _game_context(card):
    """Карточкадан ойын сұрақтарына керек қысқаша мазмұн: формулалар, анықтама, мысал есеп."""
    understand = card.content.get("understand") or {}
    theory = understand.get("theory") or {}
    lines = [f"Карточка: {card.title}"]
    for f in (theory.get("formulas") or [])[:4]:
        lines.append(f"Формула: ${f.get('latex', '')}$ — {f.get('meaning', '')}")
    if theory.get("definition"):
        lines.append(f"Анықтама: {theory['definition']}")
    problem = understand.get("problem") or card.source_text
    if problem:
        lines.append(f"Мысал есеп: {problem}")
    if understand.get("final_answer"):
        lines.append(f"Оның жауабы: {understand['final_answer']}")
    return "\n".join(lines)[:2500]


def generate_game_bank(*, teacher, card: Card):
    """Карточка тақырыбына ойын сұрақтарының банкін жасайды. Қайтарады: games.clean_bank форматындағы dict."""
    from . import games

    check_daily_limit(teacher)
    user_text = GAME_PROMPT.format(
        topic=card.topic or card.title,
        grade=card.grade,
        language=LANGUAGE_NAMES.get(card.language, card.language),
        difficulty=DIFFICULTY_NAMES.get(card.difficulty, card.difficulty),
        context=_game_context(card),
    )

    def validate(result):
        problems = []
        if len({c.name.strip().lower() for c in result.categories}) != len(result.categories):
            problems.append("Санаттардың аттары қайталанбауы керек.")
        for c, category in enumerate(result.categories, 1):
            for q, question in enumerate(category.questions, 1):
                if len({o.strip() for o in question.options}) != 3:
                    problems.append(f"{c}-санаттың {q}-сұрағы: нұсқалар қайталанбауы керек.")
        return problems

    result, _log = _run(
        teacher=teacher,
        card=card,
        kind=GenerationLog.Kind.GAME,
        system=GAME_SYSTEM,
        user_text=user_text,
        schema_cls=GameBankOut,
        validate=validate,
        soft_validate=lambda r: games.numeric_problems(r.model_dump()),
    )
    bank, _errors = games.clean_bank(result.model_dump(), shuffle=True)
    return bank
