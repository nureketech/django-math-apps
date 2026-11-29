"""Тірі викторина: мұғалім проекторда сұрақтарды бір-бірлеп ашады, оқушылар телефоннан жарыса жауап береді.

Күйлер: lobby (оқушылар қосылуда) → question (сұрақ ашық) → reveal (дұрыс жауап, бағандар, үздіктер)
→ келесі сұрақ … → finished. Нақты уақыт WebSocket-сыз: мұғалім мен оқушы беті күйді 1–1,5 с сайын сұрайды.

Дұрыс жауап сұрақ жабылғанша (reveal) оқушыға ешқашан жіберілмейді.
"""

from django.db import transaction
from django.utils import timezone

from .models import Assignment, Attempt

State = Assignment.LiveState

FULL_POINTS = 1000  # бірден берілген дұрыс жауап
TIME_LIMIT = 20  # сек: осыдан кейінгі дұрыс жауап — жартысы (500)
LEADERBOARD_SIZE = 10


def points_for(elapsed_seconds):
    """Дұрыс жауаптың ұпайы: 1000 (бірден) → 500 (20 с және одан кейін), 10-ға дөңгелектенеді."""
    fraction = min(max(elapsed_seconds, 0.0), TIME_LIMIT) / TIME_LIMIT
    return int(round(FULL_POINTS * (1 - fraction / 2) / 10) * 10)


def elapsed(assignment):
    if not assignment.live_started_at:
        return 0.0
    return max(0.0, (timezone.now() - assignment.live_started_at).total_seconds())


def _choice(attempt, index):
    answers = attempt.answers or []
    return answers[index] if index < len(answers) else None


def _public_question(question):
    """Оқушыға көрсетілетін бөлігі: дұрыс жауапсыз."""
    return {"text": question.get("question", ""), "options": question.get("options") or [], "level": question.get("level", "")}


def leaderboard(attempts, limit=LEADERBOARD_SIZE):
    """Ұпай бойынша реттелген тізім; бірдей ұпайдағылардың орны бірдей."""
    rows = sorted(attempts, key=lambda a: (-a.points, -a.score, a.created_at))
    board = []
    for i, attempt in enumerate(rows):
        rank = board[-1]["rank"] if board and board[-1]["points"] == attempt.points else i + 1
        board.append({"id": attempt.pk, "name": attempt.student_name, "points": attempt.points, "correct": attempt.score, "rank": rank})
    return board[:limit] if limit else board


def rank_of(attempt, attempts):
    return 1 + sum(1 for other in attempts if other.points > attempt.points)


def host_state(assignment):
    """Мұғалімнің проектор экранына: барлық ақпарат (дұрыс жауап тек reveal-да)."""
    questions = assignment.questions
    total = len(questions)
    state = assignment.live_state
    index = assignment.live_index
    attempts = list(assignment.attempts.all())
    data = {
        "state": state,
        "index": index,
        "total": total,
        "players": len(attempts),
        "names": [a.student_name for a in sorted(attempts, key=lambda a: a.created_at)][-80:],
    }
    if state in (State.QUESTION, State.REVEAL) and index < total:
        question = questions[index]
        choices = [_choice(a, index) for a in attempts]
        data["question"] = _public_question(question)
        data["answered"] = sum(1 for c in choices if c is not None)
        data["elapsed"] = round(elapsed(assignment), 1)
        if state == State.REVEAL:
            counts = [0] * len(data["question"]["options"])
            for c in choices:
                if c is not None and 0 <= c < len(counts):
                    counts[c] += 1
            data["counts"] = counts
            data["correct_index"] = question.get("correct_index")
            data["explanation"] = question.get("explanation", "")
    if state in (State.REVEAL, State.FINISHED):
        data["leaderboard"] = leaderboard(attempts)
    if state == State.FINISHED:
        data["average"] = round(sum(100 * a.score for a in attempts) / (total * len(attempts))) if attempts and total else 0
    return data


def player_state(assignment, attempt):
    """Оқушының телефонына: тек өз жауабы мен нәтижесі."""
    questions = assignment.questions
    total = len(questions)
    state = assignment.live_state
    index = assignment.live_index
    data = {"state": state, "index": index, "total": total, "name": attempt.student_name}
    if state in (State.QUESTION, State.REVEAL) and index < total:
        question = questions[index]
        choice = _choice(attempt, index)
        data["question"] = _public_question(question)
        data["choice"] = choice
        if state == State.REVEAL:
            earned = attempt.answer_points or []
            data["result"] = {
                "correct": choice is not None and choice == question.get("correct_index"),
                "correct_index": question.get("correct_index"),
                "explanation": question.get("explanation", ""),
                "points": earned[index] if index < len(earned) and earned[index] else 0,
            }
    if state in (State.REVEAL, State.FINISHED):
        attempts = list(assignment.attempts.only("id", "points"))
        data["points"] = attempt.points
        data["correct_total"] = attempt.score
        data["rank"] = rank_of(attempt, attempts)
        data["players"] = len(attempts)
    return data


def record_answer(assignment, attempt, index, choice):
    """Оқушы жауабы. Тек ашық сұраққа, бірінші жауап қана. Қайтарады: (сақталды ма, қате мәтіні)."""
    questions = assignment.questions
    if assignment.live_state != State.QUESTION or index != assignment.live_index:
        return False, "Бұл сұрақ жабылды."
    if not 0 <= index < len(questions) or not 0 <= choice < len(questions[index].get("options") or []):
        return False, "Жауап дұрыс жіберілмеді."
    seconds = elapsed(assignment)
    with transaction.atomic():
        attempt = Attempt.objects.select_for_update().get(pk=attempt.pk)
        n = len(questions)
        answers = (list(attempt.answers or []) + [None] * n)[:n]
        earned = (list(attempt.answer_points or []) + [0] * n)[:n]
        if answers[index] is not None:
            return True, ""  # бірінші жауап қана есептеледі
        answers[index] = choice
        correct = choice == questions[index].get("correct_index")
        earned[index] = points_for(seconds) if correct else 0
        attempt.answers = answers
        attempt.answer_points = earned
        attempt.score = sum(1 for i, q in enumerate(questions) if answers[i] == q.get("correct_index"))
        attempt.points = sum(p or 0 for p in earned)
        attempt.max_score = n
        attempt.save(update_fields=["answers", "answer_points", "score", "points", "max_score"])
    return True, ""


def control(assignment, action, from_state, from_index):
    """Мұғалімнің әрекеті. Екі рет басылса бір сұрақ өткізіліп кетпеуі үшін ағымдағы күй тексеріледі."""
    if from_state != assignment.live_state or from_index != assignment.live_index:
        return assignment  # бет ескірген: ештеңе өзгертпейміз, жаңа күй қайтарылады
    total = len(assignment.questions)
    now = timezone.now()
    state = assignment.live_state
    if action == "start" and state == State.LOBBY and total:
        assignment.live_state, assignment.live_index, assignment.live_started_at = State.QUESTION, 0, now
    elif action == "reveal" and state == State.QUESTION:
        assignment.live_state = State.REVEAL
    elif action == "next" and state == State.REVEAL:
        if assignment.live_index + 1 < total:
            assignment.live_state = State.QUESTION
            assignment.live_index += 1
            assignment.live_started_at = now
        else:
            return finish(assignment)
    elif action == "finish" and state != State.FINISHED:
        return finish(assignment)
    else:
        return assignment
    assignment.save(update_fields=["live_state", "live_index", "live_started_at"])
    return assignment


def finish(assignment):
    """Викторинаны аяқтау: барлық тапсыру аяқталды деп белгіленеді (нәтижелер мен CSV-де көрінеді)."""
    total = len(assignment.questions)
    with transaction.atomic():
        assignment.live_state = State.FINISHED
        assignment.save(update_fields=["live_state"])
        for attempt in assignment.attempts.filter(finished_at__isnull=True):
            attempt.max_score = total
            attempt.finish()
            attempt.save(update_fields=["max_score", "finished_at", "duration_sec"])
    return assignment
