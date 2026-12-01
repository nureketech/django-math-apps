"""Телефонмен ойнайтын сынып ойындары: арқан тартыс, топтық жарыс, спиннер.

Мұғалім проекторда ойын ашады (Assignment, mode=game, game["kind"]), оқушылар QR не код арқылы кіреді.
Жүйе оқушыларды кірген ретімен топтарға тең бөледі. Күйі Assignment.live_state-те.

Арқан тартыс (tug): lobby → question → finished. Әр оқушы сұрақтарды өз қарқынымен шешеді (реті әркімге
әртүрлі). Тартылыс — топтағы бір оқушыға шаққандағы дұрыс жауап; орта көрсеткіштердің айырмасы win-ге
жетсе, сол топ жеңеді. Қате жауаптан кейін COOLDOWN секунд күту.

Топтық жарыс (race): lobby → question (раунд ашық) → reveal (жауап ашылды) → question … → finished.
Әр раунд — бір санат: әр топқа өз параллель сұрағы. Раунд ұпайы — топта дұрыс жауап бергендердің үлесі × 100.

Спиннер (spinner): lobby → reveal (кезек күтуде) → [мұғалім айналдырады] → question (кезектегі топ жауап
береді, ANSWER_SECONDS) → reveal … → finished. Секторды сервер таңдайды, телефондарға сұрақ дөңгелек
тоқтағанда (SPIN_SECONDS) шығады. Ұпай — сектор ұпайы × топта дұрыс жауап бергендердің үлесі.

Топтағы оқушы саны әртүрлі болса да әділ: барлық ұпай топ мүшелерінің санына бөлінеді.
Сұрақтар ойын ашылғанда карточканың ойын банкінен көшіріледі (Assignment.game["bank"]). Жауаптар сұрақтың
өз нөмірімен сақталады (Attempt.answers[i]), сондықтан «Нәтижелер» беті мен CSV әдеттегідей жұмыс істейді.
Дұрыс жауап оқушыға ол жауап бергенге дейін (жарыс пен спиннерде — сұрақ жабылғанша) жіберілмейді.
"""

import random
from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone

from . import games
from .models import Assignment, Attempt

State = Assignment.LiveState

KINDS = ("tug", "race", "spinner")
COOLDOWN = 3  # сек: арқан тартыста қате жауаптан кейін
WIN_CHOICES = {"short": 1.5, "medium": 2.5, "long": 4.0}
DEFAULT_WIN = "medium"
LEADERS = 3
SPIN_SECONDS = 4.5  # дөңгелек айналатын уақыт: телефонға сұрақ содан кейін шығады
ANSWER_SECONDS = 20  # спиннерде жауап беру уақыты
BONUS_POINTS = 150
SECTOR_COLORS = ["#FF595E", "#FFCA3A", "#8AC926", "#1982C4", "#9B5DE5", "#F15BB5", "#FF924C", "#00BBF9"]


# ======================================================================== Ортақ


def create(card, teacher, class_label, names, length=DEFAULT_WIN, kind="tug", team_count=None):
    """Карточканың ойын банкінен жаңа ойын ашады."""
    kind = kind if kind in KINDS else "tug"
    bank = card.content.get("game")
    teams = games.teams_for(kind, team_count if team_count is not None else games.KINDS[kind]["default_teams"], names)
    game = {"kind": kind, "teams": teams, "bank": bank, "winner": None, "scores": [0] * len(teams)}
    if kind == "tug":
        game["win"] = WIN_CHOICES.get(length, WIN_CHOICES[DEFAULT_WIN])
    elif kind == "race":
        game.update(round=0, rounds=[])
    else:
        cats = (bank or {}).get("categories") or []
        game.update(turn=0, used=[0] * len(cats), current=None, last=None, spin=None, sectors=_sectors(cats))
    return Assignment.objects.create(
        card=card,
        teacher=teacher,
        class_label=class_label or "Сынып",
        mode=Assignment.Mode.GAME,
        game=game,
    )


def kind_of(assignment):
    return (assignment.game or {}).get("kind", "tug")


def _categories(assignment):
    return ((assignment.game or {}).get("bank") or {}).get("categories") or []


def _offsets(cats):
    out, total = [], 0
    for c in cats:
        out.append(total)
        total += len(c.get("questions") or [])
    return out


def game_questions(assignment):
    """Сұрақтар тізімі (санаттар ретімен): әр сұраққа санат атауы level ретінде қосылады."""
    flat = []
    for category in _categories(assignment):
        for question in category.get("questions") or []:
            flat.append({**question, "level": f"{category.get('icon', '')} {category.get('name', '')}".strip()})
    return flat


def _answer(attempt, index):
    answers = attempt.answers or []
    return answers[index] if 0 <= index < len(answers) else None


def answered_count(attempt):
    return sum(1 for a in (attempt.answers or []) if a is not None)


def assign_team(assignment):
    """Ең аз оқушысы бар топ (тең болса — алдыңғысы)."""
    counts = [0] * len(assignment.game.get("teams") or [None, None])
    for team in assignment.attempts.values_list("team", flat=True):
        if team is not None and 0 <= team < len(counts):
            counts[team] += 1
    return counts.index(min(counts))


def _public_teams(assignment):
    return [{"name": t["name"], "emoji": t["emoji"], "color": t["color"], "style": t["style"]} for t in assignment.game.get("teams") or []]


def _roster(assignment, attempts):
    """Топтар: аты, мүшелері, жеке дұрыс жауаптары бойынша үздіктер."""
    out = []
    for i, team in enumerate(assignment.game.get("teams") or []):
        members = sorted((a for a in attempts if a.team == i), key=lambda a: a.created_at)
        leaders = sorted(members, key=lambda a: (-a.score, a.created_at))[:LEADERS]
        out.append(
            {
                **team,
                "count": len(members),
                "names": [a.student_name for a in members],
                "leaders": [{"name": a.student_name, "correct": a.score} for a in leaders if a.score],
            }
        )
    return out


def _public(question, index):
    return {"index": index, "text": question.get("question", ""), "options": question.get("options") or [], "category": question.get("level", "")}


def _reveal_info(question, choice):
    return {"choice": choice, "correct_index": question.get("correct_index"), "explanation": question.get("explanation", ""), "correct": choice is not None and choice == question.get("correct_index")}


def _winner_by_scores(scores):
    if not scores:
        return None
    best = max(scores)
    return scores.index(best) if scores.count(best) == 1 else None


def _finish(assignment, winner):
    """Ойынды аяқтайды (шақырушы транзакция ішінде, assignment құлыпталған)."""
    if assignment.live_state == State.FINISHED:
        return
    assignment.live_state = State.FINISHED
    assignment.game = {**assignment.game, "winner": winner}
    assignment.save(update_fields=["live_state", "game"])
    assignment.attempts.filter(finished_at__isnull=True).update(finished_at=timezone.now())


def _locked(assignment):
    return Assignment.objects.select_for_update().get(pk=assignment.pk)


def host_state(assignment):
    assignment = _tick(assignment)
    attempts = list(assignment.attempts.all())
    data = {
        "state": assignment.live_state,
        "kind": kind_of(assignment),
        "teams": _roster(assignment, attempts),
        "players": len(attempts),
        "winner": assignment.game.get("winner"),
        "scores": assignment.game.get("scores") or [0] * len(assignment.game.get("teams") or []),
    }
    data.update({"tug": _tug_host, "race": _race_host, "spinner": _spinner_host}[data["kind"]](assignment, attempts))
    return data


def player_state(assignment, attempt):
    """Оқушының телефонына: өз тобы, ойын күйі, өз сұрағы (дұрыс жауабынсыз)."""
    assignment = _tick(assignment)
    attempt.refresh_from_db()
    teams = assignment.game.get("teams") or []
    attempts = list(assignment.attempts.only("id", "team", "score"))
    data = {
        "state": assignment.live_state,
        "kind": kind_of(assignment),
        "name": attempt.student_name,
        "team": attempt.team,
        "teams": _public_teams(assignment),
        "sizes": [sum(1 for a in attempts if a.team == i) for i in range(len(teams))],
        "scores": assignment.game.get("scores") or [0] * len(teams),
        "winner": assignment.game.get("winner"),
        "correct": attempt.score,
        "question": None,
    }
    data.update({"tug": _tug_player, "race": _race_player, "spinner": _spinner_player}[data["kind"]](assignment, attempt, attempts))
    return data


def record_answer(assignment, attempt, index, choice):
    """Оқушы жауабы. Қайтарады: (нәтиже dict, қате мәтіні)."""
    with transaction.atomic():
        assignment = _locked(assignment)
        attempt = Attempt.objects.select_for_update().get(pk=attempt.pk)
        if assignment.live_state == State.LOBBY:
            return None, "Ойын әлі басталған жоқ."
        if assignment.live_state == State.FINISHED:
            return None, "Ойын аяқталды."
        handler = {"tug": _tug_answer, "race": _race_answer, "spinner": _spinner_answer}[kind_of(assignment)]
        return handler(assignment, attempt, index, choice)


def _save_choice(attempt, questions, index, choice):
    answers = list(attempt.answers or []) + [None] * max(0, len(questions) - len(attempt.answers or []))
    answers[index] = choice
    correct = choice == questions[index].get("correct_index")
    attempt.answers = answers
    attempt.score += 1 if correct else 0
    return correct


def control(assignment, action):
    """Мұғалімнің батырмалары: start, finish; жарыста reveal, next; спиннерде spin, reveal."""
    with transaction.atomic():
        assignment = _locked(assignment)
        kind = kind_of(assignment)
        if action == "start" and assignment.live_state == State.LOBBY:
            # спиннерде ойын «кезек күтуде» (reveal) күйінен басталады: мұғалім айналдырады
            assignment.live_state = State.REVEAL if kind == "spinner" else State.QUESTION
            assignment.live_started_at = timezone.now()
            assignment.save(update_fields=["live_state", "live_started_at"])
        elif action == "finish" and assignment.live_state != State.FINISHED:
            if kind == "tug":
                _finish(assignment, _tug_winner(assignment))
            else:
                if assignment.live_state == State.QUESTION:
                    (_race_reveal if kind == "race" else _spinner_reveal)(assignment)
                _finish(assignment, _winner_by_scores(assignment.game.get("scores") or []))
        elif kind == "race" and action == "reveal" and assignment.live_state == State.QUESTION:
            _race_reveal(assignment)
        elif kind == "race" and action == "next" and assignment.live_state == State.REVEAL:
            _race_next(assignment)
        elif kind == "spinner" and action == "spin" and assignment.live_state == State.REVEAL:
            _spinner_spin(assignment)
        elif kind == "spinner" and action == "reveal" and assignment.live_state == State.QUESTION:
            _spinner_reveal(assignment)
    return assignment


def _tick(assignment):
    """Спиннерде уақыт бітсе немесе топтың бәрі жауап берсе — сұрақты өзі жабады."""
    if kind_of(assignment) != "spinner" or assignment.live_state != State.QUESTION:
        return assignment
    if not _spinner_should_close(assignment):
        return assignment
    with transaction.atomic():
        assignment = _locked(assignment)
        if assignment.live_state == State.QUESTION and _spinner_should_close(assignment):
            _spinner_reveal(assignment)
    return assignment


# ======================================================================== Арқан тартыс


def order_for(attempt, n):
    """Оқушыға сұрақтардың өз реті (attempt.pk бойынша тұрақты)."""
    order = list(range(n))
    random.Random(f"tug-{attempt.pk}").shuffle(order)
    return order


def team_stats(assignment, attempts):
    stats = []
    for team in _roster(assignment, attempts):
        i = len(stats)
        members = [a for a in attempts if a.team == i]
        correct = sum(a.score for a in members)
        stats.append(
            {
                **team,
                "correct": correct,
                "answered": sum(answered_count(a) for a in members),
                "avg": round(correct / len(members), 2) if members else 0,
            }
        )
    return stats


def position(assignment, stats):
    """Арқанның орны: теріс — 1-топ жағына, оң — 2-топ жағына; ±win — жеңіс."""
    win = assignment.game.get("win") or WIN_CHOICES[DEFAULT_WIN]
    if len(stats) < 2:
        return 0
    return round(max(-win, min(win, stats[1]["avg"] - stats[0]["avg"])), 2)


def _tug_winner(assignment):
    pos = position(assignment, team_stats(assignment, list(assignment.attempts.all())))
    return None if pos == 0 else (0 if pos < 0 else 1)


def _tug_host(assignment, attempts):
    stats = team_stats(assignment, attempts)
    total = len(game_questions(assignment))
    return {
        "teams": stats,
        "pos": position(assignment, stats),
        "win": assignment.game.get("win"),
        "total": total,
        "done": sum(1 for a in attempts if answered_count(a) >= total),
    }


def _tug_player(assignment, attempt, attempts):
    questions = game_questions(assignment)
    total = len(questions)
    n = len(assignment.game.get("teams") or [])
    sizes = [sum(1 for a in attempts if a.team == i) for i in range(n)]
    sums = [sum(a.score for a in attempts if a.team == i) for i in range(n)]
    avgs = [round(sums[i] / sizes[i], 2) if sizes[i] else 0 for i in range(n)]
    win = assignment.game.get("win") or WIN_CHOICES[DEFAULT_WIN]
    done = answered_count(attempt)
    data = {
        "pos": round(max(-win, min(win, avgs[1] - avgs[0])), 2) if n == 2 else 0,
        "win": win,
        "answered": done,
        "total": total,
        "locked": 0,
    }
    if assignment.live_state == State.QUESTION and done < total:
        index = order_for(attempt, total)[done]
        data["question"] = _public(questions[index], index)
        data["number"] = done + 1
        if attempt.locked_until and attempt.locked_until > timezone.now():
            data["locked"] = round((attempt.locked_until - timezone.now()).total_seconds(), 1)
    return data


def _tug_answer(assignment, attempt, index, choice):
    questions = game_questions(assignment)
    total = len(questions)
    done = answered_count(attempt)
    if done >= total:
        return None, "Сұрақтар бітті."
    if index != order_for(attempt, total)[done]:
        return None, "Бұл сұрақ емес — бетті жаңартыңыз."
    if not 0 <= choice < len(questions[index].get("options") or []):
        return None, "Жауап дұрыс жіберілмеді."
    now = timezone.now()
    if attempt.locked_until and attempt.locked_until > now:
        return None, "Сәл күте тұр."
    correct = _save_choice(attempt, questions, index, choice)
    attempt.locked_until = None if correct else now + timedelta(seconds=COOLDOWN)
    attempt.save(update_fields=["answers", "score", "locked_until"])

    attempts = list(assignment.attempts.all())
    stats = team_stats(assignment, attempts)
    pos = position(assignment, stats)
    if abs(pos) >= assignment.game.get("win", WIN_CHOICES[DEFAULT_WIN]) or (attempts and all(answered_count(a) >= total for a in attempts)):
        _finish(assignment, None if pos == 0 else (0 if pos < 0 else 1))
    return {
        "correct": correct,
        "correct_index": questions[index].get("correct_index"),
        "explanation": questions[index].get("explanation", ""),
        "cooldown": 0 if correct else COOLDOWN,
    }, None


# ======================================================================== Топтық жарыс


def race_index(assignment, round_, team):
    """Раундтағы топтың сұрағының нөмірі (жалпы тізімде)."""
    cats = _categories(assignment)
    variants = len(cats[round_].get("questions") or [])
    return _offsets(cats)[round_] + team % variants


def _race_round(assignment, attempts, round_):
    questions = game_questions(assignment)
    out = []
    for i in range(len(assignment.game.get("teams") or [])):
        index = race_index(assignment, round_, i)
        members = [a for a in attempts if a.team == i]
        choices = [_answer(a, index) for a in members]
        correct = sum(1 for c in choices if c is not None and c == questions[index].get("correct_index"))
        out.append({"index": index, "members": len(members), "answered": sum(1 for c in choices if c is not None), "correct": correct})
    return out


def _race_reveal(assignment):
    round_ = assignment.game.get("round", 0)
    results = _race_round(assignment, list(assignment.attempts.all()), round_)
    scores = list(assignment.game.get("scores") or [0] * len(results))
    for i, r in enumerate(results):
        r["points"] = round(100 * r["correct"] / r["members"]) if r["members"] else 0
        scores[i] += r["points"]
    assignment.game = {**assignment.game, "scores": scores, "rounds": (assignment.game.get("rounds") or []) + [{"round": round_, "teams": results}]}
    assignment.live_state = State.REVEAL
    assignment.save(update_fields=["game", "live_state"])


def _race_next(assignment):
    round_ = assignment.game.get("round", 0)
    if round_ + 1 >= len(_categories(assignment)):
        _finish(assignment, _winner_by_scores(assignment.game.get("scores") or []))
        return
    assignment.game = {**assignment.game, "round": round_ + 1}
    assignment.live_state = State.QUESTION
    assignment.save(update_fields=["game", "live_state"])


def _race_host(assignment, attempts):
    cats = _categories(assignment)
    round_ = min(assignment.game.get("round", 0), len(cats) - 1)
    questions = game_questions(assignment)
    live = _race_round(assignment, attempts, round_)
    revealed = assignment.live_state in (State.REVEAL, State.FINISHED)
    history = assignment.game.get("rounds") or []
    last = history[-1]["teams"] if history and history[-1]["round"] == round_ else None
    columns = []
    for i, r in enumerate(live):
        q = questions[r["index"]]
        col = {"question": _public(q, r["index"]), "members": r["members"], "answered": r["answered"]}
        if revealed:
            col.update(correct=r["correct"], correct_index=q.get("correct_index"), explanation=q.get("explanation", ""), points=(last[i]["points"] if last else None))
        columns.append(col)
    return {"round": round_, "total": len(cats), "category": {"name": cats[round_].get("name"), "icon": cats[round_].get("icon")}, "columns": columns}


def _race_player(assignment, attempt, attempts):
    cats = _categories(assignment)
    round_ = min(assignment.game.get("round", 0), len(cats) - 1)
    data = {"round": round_, "total": len(cats)}
    if attempt.team is None or assignment.live_state not in (State.QUESTION, State.REVEAL):
        return data
    questions = game_questions(assignment)
    index = race_index(assignment, round_, attempt.team)
    choice = _answer(attempt, index)
    data["question"] = _public(questions[index], index)
    data["number"] = round_ + 1
    data["choice"] = choice
    if assignment.live_state == State.REVEAL:
        data["result"] = _reveal_info(questions[index], choice)
        history = assignment.game.get("rounds") or []
        if history and history[-1]["round"] == round_:
            data["team_result"] = history[-1]["teams"][attempt.team]
    return data


def _race_answer(assignment, attempt, index, choice):
    if assignment.live_state != State.QUESTION:
        return None, "Раунд жабық — келесі раундты күт."
    questions = game_questions(assignment)
    if attempt.team is None or index != race_index(assignment, assignment.game.get("round", 0), attempt.team):
        return None, "Бұл сұрақ емес — бетті жаңартыңыз."
    if not 0 <= choice < len(questions[index].get("options") or []):
        return None, "Жауап дұрыс жіберілмеді."
    if _answer(attempt, index) is not None:
        return None, "Жауап қабылданған."
    _save_choice(attempt, questions, index, choice)
    attempt.save(update_fields=["answers", "score"])
    return {"recorded": True}, None


# ======================================================================== Спиннер


def _sectors(cats):
    sectors = [
        {"category": i, "name": c.get("name", ""), "icon": c.get("icon", "⭐"), "points": min(300, 100 + 50 * (i // 2)), "color": SECTOR_COLORS[i % len(SECTOR_COLORS)], "bonus": False}
        for i, c in enumerate(cats)
    ]
    sectors.insert((len(sectors) + 1) // 2, {"category": -1, "name": "Бонус", "icon": "🎁", "points": BONUS_POINTS, "color": "#00BBF9", "bonus": True})
    return sectors


def _remaining(assignment):
    used = assignment.game.get("used") or []
    return [len(c.get("questions") or []) - (used[i] if i < len(used) else 0) for i, c in enumerate(_categories(assignment))]


def _parse(value):
    return datetime.fromisoformat(value) if value else None


def _spinner_spin(assignment):
    game = dict(assignment.game)
    remaining = _remaining(assignment)
    if not any(r > 0 for r in remaining):
        _finish(assignment, _winner_by_scores(game.get("scores") or []))
        return
    sectors = game.get("sectors") or []
    choices = [i for i, s in enumerate(sectors) if s["bonus"] or remaining[s["category"]] > 0]
    pick = random.choice(choices)
    sector = sectors[pick]
    now = timezone.now()
    spin_id = (game.get("spin") or {}).get("id", 0) + 1
    game["spin"] = {"id": spin_id, "sector": pick}
    n = len(game.get("teams") or [])
    turn = game.get("turn", 0)
    if sector["bonus"]:
        scores = list(game.get("scores") or [0] * n)
        scores[turn] += sector["points"]
        game.update(scores=scores, last={"type": "bonus", "team": turn, "sector": pick, "points": sector["points"], "shows": (now + timedelta(seconds=SPIN_SECONDS)).isoformat()}, turn=(turn + 1) % n, current=None)
        assignment.game = game
        assignment.save(update_fields=["game"])
        return
    category = sector["category"]
    used = list(game.get("used") or [0] * len(remaining))
    index = _offsets(_categories(assignment))[category] + used[category]
    used[category] += 1
    game.update(
        used=used,
        current={
            "sector": pick,
            "index": index,
            "team": turn,
            "opens": (now + timedelta(seconds=SPIN_SECONDS)).isoformat(),
            "deadline": (now + timedelta(seconds=SPIN_SECONDS + ANSWER_SECONDS)).isoformat(),
        },
    )
    assignment.game = game
    assignment.live_state = State.QUESTION
    assignment.save(update_fields=["game", "live_state"])


def _team_members(assignment, team):
    return list(assignment.attempts.filter(team=team))


def _spinner_should_close(assignment):
    current = assignment.game.get("current")
    if not current:
        return True
    if timezone.now() >= _parse(current["deadline"]):
        return True
    members = _team_members(assignment, current["team"])
    return bool(members) and all(_answer(a, current["index"]) is not None for a in members) and timezone.now() >= _parse(current["opens"])


def _spinner_reveal(assignment):
    game = dict(assignment.game)
    current = game.get("current")
    n = len(game.get("teams") or [])
    if current:
        question = game_questions(assignment)[current["index"]]
        members = _team_members(assignment, current["team"])
        choices = [_answer(a, current["index"]) for a in members]
        correct = sum(1 for c in choices if c is not None and c == question.get("correct_index"))
        sector = game["sectors"][current["sector"]]
        points = round(sector["points"] * correct / len(members)) if members else 0
        scores = list(game.get("scores") or [0] * n)
        scores[current["team"]] += points
        game.update(
            scores=scores,
            last={
                "type": "question",
                "team": current["team"],
                "sector": current["sector"],
                "index": current["index"],
                "members": len(members),
                "answered": sum(1 for c in choices if c is not None),
                "correct": correct,
                "points": points,
            },
            turn=(current["team"] + 1) % n,
            current=None,
        )
    assignment.game = game
    assignment.live_state = State.REVEAL
    assignment.save(update_fields=["game", "live_state"])
    if not any(r > 0 for r in _remaining(assignment)):
        _finish(assignment, _winner_by_scores(game.get("scores") or []))


def _seconds_until(value):
    moment = _parse(value)
    return max(0.0, round((moment - timezone.now()).total_seconds(), 1)) if moment else 0.0


def _spinner_host(assignment, attempts):
    game = assignment.game
    questions = game_questions(assignment)
    data = {"sectors": game.get("sectors") or [], "turn": game.get("turn", 0), "spin": game.get("spin"), "left": sum(max(0, r) for r in _remaining(assignment)), "current": None, "last": None}
    current = game.get("current")
    if current and assignment.live_state == State.QUESTION:
        members = [a for a in attempts if a.team == current["team"]]
        data["current"] = {
            "sector": current["sector"],
            "team": current["team"],
            "question": _public(questions[current["index"]], current["index"]),
            "opens_in": _seconds_until(current["opens"]),
            "time_left": _seconds_until(current["deadline"]),
            "members": len(members),
            "answered": sum(1 for a in members if _answer(a, current["index"]) is not None),
        }
    last = game.get("last")
    if last:
        info = dict(last)
        if last["type"] == "question":
            q = questions[last["index"]]
            info.update(question=_public(q, last["index"]), correct_index=q.get("correct_index"), explanation=q.get("explanation", ""))
        else:
            info["shows_in"] = _seconds_until(last.get("shows"))
        data["last"] = info
    return data


def _spinner_player(assignment, attempt, attempts):
    game = assignment.game
    questions = game_questions(assignment)
    data = {"turn": game.get("turn", 0), "phase": "wait"}
    current = game.get("current")
    if current and assignment.live_state == State.QUESTION:
        data["turn"] = current["team"]
        opens_in = _seconds_until(current["opens"])
        if opens_in > 0:
            data.update(phase="spinning", opens_in=opens_in)
        elif attempt.team == current["team"]:
            choice = _answer(attempt, current["index"])
            data.update(phase="answer", question=_public(questions[current["index"]], current["index"]), choice=choice, time_left=_seconds_until(current["deadline"]))
        else:
            data["phase"] = "watch"
        return data
    last = game.get("last")
    if last and assignment.live_state in (State.REVEAL, State.FINISHED):
        result = {"type": last["type"], "team": last["team"], "points": last["points"]}
        if last["type"] == "question":
            result.update(correct=last["correct"], members=last["members"])
            if attempt.team == last["team"]:
                q = questions[last["index"]]
                result["mine"] = _reveal_info(q, _answer(attempt, last["index"]))
                data["question"] = _public(q, last["index"])
        elif _seconds_until(last.get("shows")) > 0:
            data["phase"] = "spinning"
            data["opens_in"] = _seconds_until(last.get("shows"))
            return data
        data.update(phase="result", last=result)
    return data


def _spinner_answer(assignment, attempt, index, choice):
    current = assignment.game.get("current")
    if assignment.live_state != State.QUESTION or not current:
        return None, "Қазір сұрақ жоқ."
    if attempt.team != current["team"]:
        return None, "Қазір басқа топтың кезегі."
    now = timezone.now()
    if now < _parse(current["opens"]):
        return None, "Дөңгелек әлі айналып жатыр."
    if now > _parse(current["deadline"]):
        return None, "Уақыт бітті."
    questions = game_questions(assignment)
    if index != current["index"] or not 0 <= choice < len(questions[index].get("options") or []):
        return None, "Бұл сұрақ емес — бетті жаңартыңыз."
    if _answer(attempt, index) is not None:
        return None, "Жауап қабылданған."
    _save_choice(attempt, questions, index, choice)
    attempt.save(update_fields=["answers", "score"])
    members = _team_members(assignment, current["team"])
    if all(_answer(a, index) is not None for a in members):
        _spinner_reveal(assignment)
    return {"recorded": True}, None
