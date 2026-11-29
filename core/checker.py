"""Жауапты серверде тексеру (simpleeval). eval() қолданылмайды.

Нәтиже үш түрлі болады:
  ok        — «✓ тексерілді»: өрнек мәні де, жауаптағы сан да сәйкес;
  mismatch  — «⚠ сәйкес емес»: бір сан сәйкес келмейді;
  manual    — «қолмен тексеру қажет»: сандық тексеру жоқ немесе есептеу мүмкін емес.
"""

import math
import re
from decimal import Decimal, InvalidOperation

from simpleeval import SimpleEval

OK, MISMATCH, MANUAL = "ok", "mismatch", "manual"

MAX_EXPRESSION_LENGTH = 300

FUNCTIONS = {
    "sqrt": math.sqrt,
    "abs": abs,
    "round": round,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "ln": math.log,
    "log10": math.log10,
    "log2": math.log2,
    "exp": math.exp,
    "floor": math.floor,
    "ceil": math.ceil,
    "radians": math.radians,
    "degrees": math.degrees,
}
NAMES = {"pi": math.pi, "e": math.e}

NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")


def _common_replacements(text):
    text = str(text)
    for old, new in (
        ("−", "-"),  # U+2212 минус
        ("–", "-"),
        ("·", "*"),
        ("×", "*"),
        ("∙", "*"),
        ("⋅", "*"),
        ("÷", "/"),
        ("^", "**"),
        ("π", "pi"),
        ("\u00a0", " "),
        ("\u202f", " "),
        ("\\cdot", "*"),
        ("\\times", "*"),
        ("\\div", "/"),
        ("\\pi", "pi"),
        ("\\left", ""),
        ("\\right", ""),
    ):
        text = text.replace(old, new)
    # \frac{a}{b} → (a)/(b), \sqrt{x} → sqrt(x)
    for _ in range(3):
        text = re.sub(r"\\[dt]?frac\{([^{}]*)\}\{([^{}]*)\}", r"((\1)/(\2))", text)
        text = re.sub(r"\\sqrt\{([^{}]*)\}", r"sqrt(\1)", text)
    # √(…) және √25
    text = re.sub(r"√\s*\(", "sqrt(", text)
    text = re.sub(r"√\s*(\d+(?:[.,]\d+)?)", r"sqrt(\1)", text)
    # 2,5 → 2.5 (ондық үтір); 1 200 → 1200 (мыңдықтар)
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)
    text = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", text)
    return text


def normalize_expression(expr):
    text = _common_replacements(expr).replace("$", "").replace("{", "(").replace("}", ")")
    return text.strip()


def evaluate(expr):
    """Өрнекті қауіпсіз есептейді. Болмаса — None."""
    if not expr or len(str(expr)) > MAX_EXPRESSION_LENGTH:
        return None
    try:
        value = SimpleEval(functions=FUNCTIONS, names=NAMES).eval(normalize_expression(expr))
    except Exception:  # noqa: BLE001 — кез келген қате «есептеу мүмкін емес» дегенді білдіреді
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def extract_number(text):
    """Жауап мәтініндегі негізгі санды табады: «2200 теңге» → 2200, «x = 3/4» → 0.75."""
    if text is None:
        return None
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return float(text)
    text = _common_replacements(text).replace("$", "")
    # «y = 150*12 + 400 = 2200» — соңғы «=» белгісінен кейінгі бөлік
    if "=" in text:
        text = text.rsplit("=", 1)[1]
    if "≈" in text:
        text = text.rsplit("≈", 1)[1]
    # Бөлшек немесе түбір: (3)/(4), 3/4, sqrt(20)
    fraction = re.search(r"\(?-?\d+(?:\.\d+)?\)?\s*/\s*\(?\d+(?:\.\d+)?\)?", text)
    first_number = NUMBER_RE.search(text)
    if fraction and (not first_number or fraction.start() <= first_number.start()):
        value = evaluate(re.sub(r"[()]", "", fraction.group(0)))
        if value is not None:
            return value
    sqrt_match = re.search(r"-?\d*\s*\*?\s*sqrt\([^()]*\)", text)
    if sqrt_match and (not first_number or sqrt_match.start() <= first_number.start()):
        expr = sqrt_match.group(0).strip()
        expr = re.sub(r"^(-?\d+)\s*sqrt", r"\1*sqrt", expr)
        value = evaluate(expr)
        if value is not None:
            return value
    if first_number:
        return float(first_number.group(0))
    return None


# Жауаптағы бөлек мәндердің бөлгіштері: «AC = 5√3 см, BC = 5 см және ∠B = 60°».
# Ондық үтір (2,5) бұған дейін нүктеге айналады, сондықтан ол бөлгіш болып саналмайды.
SEPARATORS_RE = re.compile(r"[;,\n]|\s(?:және|немесе|и|или|and|or)\s", re.IGNORECASE)


def extract_numbers(text):
    """Жауаптағы барлық мәндер: әр бөлікке extract_number қолданылады.

    «AC = 5√3 см, BC = 5 см, ∠C = 90°» → [8.66…, 5.0, 90.0]. Бір мәнді жауапта — бір сан.
    """
    if text is None:
        return []
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return [float(text)]
    numbers = []
    for part in SEPARATORS_RE.split(_common_replacements(text).replace("$", "")):
        value = extract_number(part)
        if value is not None and value not in numbers:
            numbers.append(value)
    return numbers


def _decimals(value):
    """Жазылған санның ондық белгілер саны: 4.47 → 2, 2200 → 0."""
    try:
        exponent = Decimal(str(value)).normalize().as_tuple().exponent
    except (InvalidOperation, ValueError):
        return 0
    return max(0, -exponent) if isinstance(exponent, int) else 0


def numbers_match(computed, stated):
    """Есептелген мән мен жазылған сан сәйкес пе (жазылған сан дөңгелектенген болуы мүмкін)."""
    if computed is None or stated is None:
        return False
    d = _decimals(stated)
    tolerance = 0.5 * 10 ** (-d) + 1e-9 if d > 0 else 1e-9 * max(1.0, abs(stated))
    return abs(computed - stated) <= tolerance


def _fmt(value):
    return f"{value:g}" if value is not None else "?"


def check_value(check, stated_text):
    """check = {"expression", "expected"}; stated_text — жауап мәтіні немесе дұрыс нұсқа."""
    if not check or not str(check.get("expression") or "").strip():
        return MANUAL, "Сандық тексеру өрнегі жоқ"
    value = evaluate(check.get("expression"))
    if value is None:
        return MANUAL, "Өрнекті есептеу мүмкін болмады"
    expected = check.get("expected")
    try:
        expected = float(expected)
    except (TypeError, ValueError):
        return MANUAL, "Күтілетін мән сан емес"
    if not numbers_match(value, expected):
        return MISMATCH, f"Өрнек мәні {_fmt(value)}, ал күтілгені {_fmt(expected)}"
    # Жауапта бірнеше мән болуы мүмкін (AC, BC, ∠B…), ал тексеру өрнегі солардың біреуіне ғана жазылады
    stated = extract_numbers(stated_text)
    if not stated:
        return MANUAL, "Жауапта сан табылмады"
    if not any(numbers_match(value, s) or numbers_match(s, expected) for s in stated):
        if len(stated) == 1:
            return MISMATCH, f"Жауаптағы сан {_fmt(stated[0])}, ал есептелгені {_fmt(value)}"
        found = ", ".join(_fmt(s) for s in stated)
        return MISMATCH, f"Жауаптағы сандардың ({found}) ешқайсысы есептелген мәнге ({_fmt(value)}) тең емес"
    return OK, "Тексерілді"


def check_question(question):
    options = question.get("options") or []
    index = question.get("correct_index")
    if not isinstance(index, int) or not 0 <= index < len(options):
        return MISMATCH, "Дұрыс жауаптың нөмірі қате"
    status, message = check_value(question.get("check"), options[index])
    if status == OK:
        expected = float(question["check"]["expected"])
        for i, option in enumerate(options):
            if i != index and numbers_match(expected, extract_number(option)) and extract_number(option) is not None:
                return MISMATCH, f"{i + 1}-нұсқа да дұрыс жауапқа тең"
    return status, message


def check_card(content):
    """Карточканы толық тексереді. Нәтиже: {"overall", "answer", "questions"}."""
    content = content or {}
    understand = content.get("understand") or {}
    answer_status, answer_message = check_value(understand.get("check"), understand.get("final_answer"))
    questions = []
    for question in content.get("test") or []:
        status, message = check_question(question)
        questions.append({"status": status, "message": message})

    statuses = [answer_status] + [q["status"] for q in questions]
    if MISMATCH in statuses:
        overall = MISMATCH
    elif answer_status == OK:
        overall = OK
    else:
        overall = MANUAL
    return {
        "overall": overall,
        "answer": {"status": answer_status, "message": answer_message},
        "questions": questions,
    }
