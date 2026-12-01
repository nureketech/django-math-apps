"""Телефонмен ойнайтын арқан тартыс.

Мұғалім проекторда ойын ашады (Assignment, mode=game), оқушылар QR не код арқылы кіреді.
Жүйе оқушыларды кірген ретімен екі топқа тең бөледі. Ойын басталғанда әр оқушы телефонынан
сұрақтарды өз қарқынымен шешеді: әр дұрыс жауап арқанды өз тобына тартады.

Әділдік: тартылыс — топтағы бір оқушыға шаққандағы дұрыс жауап (дұрыс жауаптар саны / топтағы оқушы саны).
Топтардың орта көрсеткіші арасындағы айырма WIN-ге жетсе, сол топ жеңеді. Мұғалім ойынды кез келген
сәтте аяқтай алады; барлық оқушы барлық сұрақты шешіп болса да ойын аяқталады.
Қате жауаптан кейін COOLDOWN секунд күту — кездейсоқ басып шығуға жол бермейді.

Сұрақтар ойын басталарда карточканың ойын банкінен көшіріледі (Assignment.game["bank"]),
әр оқушыға олардың реті әртүрлі (көршісінен көшіре алмайды). Жауаптар сұрақтың өз нөмірімен
сақталады (Attempt.answers[i]), сондықтан «Нәтижелер» беті мен CSV әдеттегідей жұмыс істейді.
Дұрыс жауап оқушы жауап бергенге дейін телефонға ешқашан жіберілмейді.
"""

import random
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from . import games
from .models import Assignment, Attempt

State = Assignment.LiveState

COOLDOWN = 3  # сек
WIN_CHOICES = {"short": 1.5, "medium": 2.5, "long": 4.0}
DEFAULT_WIN = "medium"
LEADERS = 3


def create(card, teacher, class_label, names, length=DEFAULT_WIN):
    """Карточканың ойын банкінен жаңа ойын ашады."""
    bank = card.content.get("game")
    teams = games.teams_for("tug", 2, names)
    return Assignment.objects.create(
        card=card,
        teacher=teacher,
        class_label=class_label or "Сынып",
        mode=Assignment.Mode.GAME,
        game={"kind": "tug", "teams": teams, "bank": bank, "win": WIN_CHOICES.get(length, WIN_CHOICES[DEFAULT_WIN]), "winner": None},
    )


def game_questions(assignment):
    """Сұрақтар тізімі (санаттар ретімен): әр сұраққа санат атауы level ретінде қосылады."""
    flat = []
    for category in (assignment.game or {}).get("bank", {}).get("categories") or []:
        for question in category.get("questions") or []:
            flat.append({**question, "level": f"{category.get('icon', '')} {category.get('name', '')}".strip()})
    return flat


def order_for(attempt, n):
    """Оқушыға сұрақтардың өз реті (attempt.pk бойынша тұрақты)."""
    order = list(range(n))
    random.Random(f"tug-{attempt.pk}").shuffle(order)
    return order


def answered_count(attempt):
    return sum(1 for a in (attempt.answers or []) if a is not None)


def assign_team(assignment):
    """Ең аз оқушысы бар топ (тең болса — біріншісі)."""
    counts = [0, 0]
    for team in assignment.attempts.values_list("team", flat=True):
        if team in (0, 1):
            counts[team] += 1
    return 0 if counts[0] <= counts[1] else 1


def team_stats(assignment, attempts):
    teams = assignment.game.get("teams") or []
    stats = []
    for i, team in enumerate(teams):
        members = [a for a in attempts if a.team == i]
        correct = sum(a.score for a in members)
        answered = sum(answered_count(a) for a in members)
        leaders = sorted(members, key=lambda a: (-a.score, a.created_at))[:LEADERS]
        stats.append(
            {
                **team,
                "count": len(members),
                "names": [a.student_name for a in sorted(members, key=lambda a: a.created_at)],
                "correct": correct,
                "answered": answered,
                "avg": round(correct / len(members), 2) if members else 0,
                "leaders": [{"name": a.student_name, "correct": a.score} for a in leaders if a.score],
            }
        )
    return stats


def position(assignment, stats):
    """Арқанның орны: теріс — 1-топ жағына, оң — 2-топ жағына; ±win — жеңіс."""
    win = assignment.game.get("win") or WIN_CHOICES[DEFAULT_WIN]
    if len(stats) < 2:
        return 0
    return round(max(-win, min(win, stats[1]["avg"] - stats[0]["avg"])), 2)


def _finish(assignment, pos):
    """Ойынды аяқтайды (шақырушы транзакция ішінде, assignment құлыпталған)."""
    if assignment.live_state == State.FINISHED:
        return
    assignment.live_state = State.FINISHED
    assignment.game = {**assignment.game, "winner": None if pos == 0 else (0 if pos < 0 else 1)}
    assignment.save(update_fields=["live_state", "game"])
    assignment.attempts.filter(finished_at__isnull=True).update(finished_at=timezone.now())


def _all_done(attempts, total):
    return bool(attempts) and total > 0 and all(answered_count(a) >= total for a in attempts)


def host_state(assignment):
    attempts = list(assignment.attempts.all())
    stats = team_stats(assignment, attempts)
    total = len(game_questions(assignment))
    return {
        "state": assignment.live_state,
        "teams": stats,
        "pos": position(assignment, stats),
        "win": assignment.game.get("win"),
        "winner": assignment.game.get("winner"),
        "players": len(attempts),
        "total": total,
        "done": sum(1 for a in attempts if answered_count(a) >= total),
    }


def _public(question, index):
    return {"index": index, "text": question.get("question", ""), "options": question.get("options") or [], "category": question.get("level", "")}


def player_state(assignment, attempt):
    """Оқушының телефонына: өз тобы, арқанның орны, келесі сұрақ (дұрыс жауабынсыз)."""
    questions = game_questions(assignment)
    total = len(questions)
    teams = assignment.game.get("teams") or []
    attempts = list(assignment.attempts.only("id", "team", "score"))
    sizes = [sum(1 for a in attempts if a.team == i) for i in range(len(teams))]
    sums = [sum(a.score for a in attempts if a.team == i) for i in range(len(teams))]
    avgs = [round(sums[i] / sizes[i], 2) if sizes[i] else 0 for i in range(len(teams))]
    win = assignment.game.get("win") or WIN_CHOICES[DEFAULT_WIN]
    pos = round(max(-win, min(win, avgs[1] - avgs[0])), 2) if len(avgs) == 2 else 0
    done = answered_count(attempt)
    data = {
        "state": assignment.live_state,
        "name": attempt.student_name,
        "team": attempt.team,
        "teams": [{"name": t["name"], "emoji": t["emoji"], "color": t["color"], "style": t["style"]} for t in teams],
        "sizes": sizes,
        "pos": pos,
        "win": win,
        "winner": assignment.game.get("winner"),
        "answered": done,
        "correct": attempt.score,
        "total": total,
        "question": None,
        "locked": 0,
    }
    if assignment.live_state == State.QUESTION and done < total:
        index = order_for(attempt, total)[done]
        data["question"] = _public(questions[index], index)
        data["number"] = done + 1
        if attempt.locked_until and attempt.locked_until > timezone.now():
            data["locked"] = round((attempt.locked_until - timezone.now()).total_seconds(), 1)
    return data


def record_answer(assignment, attempt, index, choice):
    """Оқушы жауабы. Қайтарады: (нәтиже dict, қате мәтіні)."""
    questions = game_questions(assignment)
    total = len(questions)
    with transaction.atomic():
        assignment = Assignment.objects.select_for_update().get(pk=assignment.pk)
        attempt = Attempt.objects.select_for_update().get(pk=attempt.pk)
        if assignment.live_state != State.QUESTION:
            return None, "Ойын әлі басталған жоқ." if assignment.live_state == State.LOBBY else "Ойын аяқталды."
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
        answers = list(attempt.answers or []) + [None] * max(0, total - len(attempt.answers or []))
        answers[index] = choice
        correct = choice == questions[index].get("correct_index")
        attempt.answers = answers
        attempt.score += 1 if correct else 0
        attempt.locked_until = None if correct else now + timedelta(seconds=COOLDOWN)
        attempt.save(update_fields=["answers", "score", "locked_until"])

        attempts = list(assignment.attempts.all())
        stats = team_stats(assignment, attempts)
        pos = position(assignment, stats)
        if abs(pos) >= assignment.game.get("win", WIN_CHOICES[DEFAULT_WIN]) or _all_done(attempts, total):
            _finish(assignment, pos)
    return {
        "correct": correct,
        "correct_index": questions[index].get("correct_index"),
        "explanation": questions[index].get("explanation", ""),
        "cooldown": 0 if correct else COOLDOWN,
    }, None


def control(assignment, action):
    """Мұғалімнің батырмалары: start (бастау), finish (аяқтау)."""
    with transaction.atomic():
        assignment = Assignment.objects.select_for_update().get(pk=assignment.pk)
        if action == "start" and assignment.live_state == State.LOBBY:
            assignment.live_state = State.QUESTION
            assignment.live_started_at = timezone.now()
            assignment.save(update_fields=["live_state", "live_started_at"])
        elif action == "finish" and assignment.live_state != State.FINISHED:
            stats = team_stats(assignment, list(assignment.attempts.all()))
            _finish(assignment, position(assignment, stats))
    return assignment
