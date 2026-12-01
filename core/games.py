"""Сыныптағы ойындар: мұғалім ойын түрін таңдайды, сұрақтарды карточка тақырыбына ЖИ жасайды.

Сұрақтар банкі (Card.content["game"]) барлық ойынға ортақ:
    {"categories": [{"name": "Қосынды", "icon": "➕",
                     "questions": [{"question", "options" (3), "correct_index", "explanation", "check"}, ...3]}, ...6]}
Бір санаттағы 3 сұрақ — параллель (түрі бірдей, сандары әртүрлі): топтар бір уақытта әділ, бірақ әртүрлі сұрақ алады.
Ойындардың өзі (арқан тартыс, топтық жарыс, спиннер) браузерде жүреді: static/core/games.js.
"""

import random

CATEGORIES = 6
PER_CATEGORY = 3
OPTIONS = 3

# Ойын түрлері: жаңа ойын қосу үшін осында жазып, games.js-ке оның Alpine компонентін қосу жеткілікті
KINDS = {
    "tug": {
        "title": "Арқан тартыс",
        "emoji": "🪢",
        "teams": (2, 2),
        "default_teams": 2,
        "about": "Екі топ тақтада қатар шешеді: әр дұрыс жауап арқанды өз жағына тартады. Арқанды бірінші болып өз сызығына жеткізген топ жеңеді.",
        "color": "from-rose-400 to-sky-500",
        "phone_about": "Оқушылар QR арқылы кіреді, жүйе екі топқа тең бөледі. Әркім өз қарқынымен шешеді: әр дұрыс жауап арқанды өз тобына тартады, проекторда бәрі көрінеді.",
    },
    "race": {
        "title": "Топтық жарыс",
        "emoji": "🏁",
        "teams": (2, 4),
        "default_teams": 3,
        "about": "Әр раундта барлық топ бір уақытта өз есебін шешеді (түрі бірдей, сандары әртүрлі). Дұрыс жауап +10, қате −5 ұпай.",
        "color": "from-amber-400 to-orange-500",
        "phone_about": "Оқушылар QR арқылы кіреді, жүйе топтарға тең бөледі. Әр раундта әркімнің телефонына өз тобының сұрағы шығады; раунд ұпайы — топта дұрыс жауап бергендердің үлесі.",
    },
    "spinner": {
        "title": "Спиннер",
        "emoji": "🎡",
        "teams": (1, 4),
        "default_teams": 2,
        "about": "Топтар кезекпен дөңгелекті айналдырады: тілше тоқтаған санаттан сұрақ түседі. Қиын санат көп ұпай береді, бонус секторы да бар.",
        "color": "from-violet-500 to-fuchsia-500",
        "phone_about": "Мұғалім дөңгелекті проекторда айналдырады, сұрақ кезектегі топ мүшелерінің телефонына шығады (20 секунд). Топ сектор ұпайын дұрыс жауап бергендердің үлесіне қарай алады.",
    },
}

TEAMS = [
    {"name": "Қырандар", "emoji": "🦅", "color": "sky"},
    {"name": "Барыстар", "emoji": "🐆", "color": "amber"},
    {"name": "Тұлпарлар", "emoji": "🐎", "color": "fuchsia"},
    {"name": "Сұңқарлар", "emoji": "🦉", "color": "emerald"},
]
TUG_COLORS = ("sky", "rose")

# Топ түстерінің Tailwind кластары (толық жазылады — Tailwind оларды осы файлдан тауып алады)
TEAM_STYLES = {
    "sky": {"solid": "bg-sky-500", "soft": "bg-sky-50", "ring": "ring-sky-300", "text": "text-sky-700"},
    "rose": {"solid": "bg-rose-500", "soft": "bg-rose-50", "ring": "ring-rose-300", "text": "text-rose-700"},
    "amber": {"solid": "bg-amber-500", "soft": "bg-amber-50", "ring": "ring-amber-300", "text": "text-amber-700"},
    "fuchsia": {"solid": "bg-fuchsia-500", "soft": "bg-fuchsia-50", "ring": "ring-fuchsia-300", "text": "text-fuchsia-700"},
    "emerald": {"solid": "bg-emerald-500", "soft": "bg-emerald-50", "ring": "ring-emerald-300", "text": "text-emerald-700"},
    "indigo": {"solid": "bg-indigo-500", "soft": "bg-indigo-50", "ring": "ring-indigo-300", "text": "text-indigo-700"},
}


def _text(value, limit):
    return " ".join(str(value or "").split())[:limit]


def clean_bank(raw, shuffle=False):
    """Сұрақтар банкін тексеріп тазалайды. Қайтарады: (bank немесе None, қателер тізімі).

    shuffle=True — дұрыс нұсқаның орнын кездейсоқ ауыстырады (ЖИ көбіне бір орынға қояды).
    """
    errors = []
    categories = []
    for c, category in enumerate((raw or {}).get("categories") or [], 1):
        if not isinstance(category, dict):
            continue
        questions = []
        for q, item in enumerate(category.get("questions") or [], 1):
            if not isinstance(item, dict):
                continue
            text = _text(item.get("question"), 400)
            options = [_text(o, 120) for o in (item.get("options") or [])][:OPTIONS]
            try:
                correct = int(item.get("correct_index"))
            except (TypeError, ValueError):
                correct = -1
            if not text and not any(options):
                continue
            where = f"{c}-санаттың {q}-сұрағы"
            if not text:
                errors.append(f"{where}: мәтіні бос.")
            if len(options) < OPTIONS or any(not o for o in options):
                errors.append(f"{where}: {OPTIONS} нұсқаның бәрін толтырыңыз.")
            elif len(set(options)) != OPTIONS:
                errors.append(f"{where}: нұсқалар қайталанбауы керек.")
            if not 0 <= correct < OPTIONS:
                errors.append(f"{where}: дұрыс жауапты белгілеңіз.")
                correct = 0
            check = item.get("check") if isinstance(item.get("check"), dict) else None
            if check and not str(check.get("expression") or "").strip():
                check = None
            question = {
                "question": text,
                "options": options,
                "correct_index": correct,
                "explanation": _text(item.get("explanation"), 400),
                "check": {"expression": _text(check.get("expression"), 300), "expected": check.get("expected")} if check else None,
            }
            if shuffle and len(options) == OPTIONS:
                order = list(range(OPTIONS))
                random.shuffle(order)
                question["options"] = [options[i] for i in order]
                question["correct_index"] = order.index(correct)
            questions.append(question)
        if questions:
            categories.append(
                {
                    "name": _text(category.get("name"), 40) or f"{c}-санат",
                    "icon": _text(category.get("icon"), 8) or "⭐",
                    "questions": questions[:6],
                }
            )
    if not categories:
        return None, ["Кемінде бір санат пен сұрақ керек."]
    return {"categories": categories[:8]}, errors


def question_count(bank):
    return sum(len(c["questions"]) for c in (bank or {}).get("categories") or [])


def numeric_problems(bank):
    """checker.py тапқан сандық сәйкессіздіктер (ЖИ-ге түзетуге жіберіледі)."""
    from . import checker

    problems = []
    for c, category in enumerate(bank.get("categories") or [], 1):
        for q, question in enumerate(category.get("questions") or [], 1):
            status, message = checker.check_question(question)
            if status == checker.MISMATCH:
                problems.append(f"{c}-санаттың {q}-сұрағы: {message}. Нұсқаларды, correct_index пен check өрісін түзет.")
    return problems


def teams_for(kind, count, names):
    """Ойынға қатысатын топтар: санын ойын түріне қарай шектейді, бос аттарға әдепкісін қояды."""
    low, high = KINDS[kind]["teams"]
    try:
        count = int(count)
    except (TypeError, ValueError):
        count = KINDS[kind]["default_teams"]
    count = min(high, max(low, count))
    teams = []
    for i in range(count):
        base = TEAMS[i] if count > 1 else {"name": "Бүкіл сынып", "emoji": "🎓", "color": "indigo"}
        name = _text(names[i] if i < len(names) else "", 30) or base["name"]
        if count == 1 and name == TEAMS[0]["name"]:  # бір топ болса — әдепкі атауы «Бүкіл сынып»
            name = base["name"]
        color = TUG_COLORS[i] if kind == "tug" else base["color"]
        teams.append({"name": name, "emoji": base["emoji"], "color": color, "style": TEAM_STYLES[color]})
    return teams
