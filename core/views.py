from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from . import ai, checker
from .forms import CardCreateForm, RegisterForm
from .models import Assignment, Card, TeacherProfile

User = get_user_model()

# Басты беттегі 3 демо карточка (ТЗ, 10-бөлім)
DEMO_CARDS = [
    {
        "grade": 6,
        "topic": "Пайыз",
        "situation": "Дүкендегі жеңілдік: 8000 теңгелік куртка 25% арзандады.",
        "visual": "Бағаналы диаграмма",
        "icon": "chart-bar",
        "url": None,
    },
    {
        "grade": 8,
        "topic": "Сызықтық функция",
        "situation": "Шымкенттегі такси: отыру 400 ₸, әр километр 150 ₸.",
        "visual": "Функция графигі",
        "icon": "presentation-chart-bar",
        "url": None,
    },
    {
        "grade": 8,
        "topic": "Пифагор теоремасы",
        "situation": "5 м баспалдақ қабырғадан 3 м қашықтықта тұр. Қандай биіктікке жетеді?",
        "visual": "Геометриялық сызба",
        "icon": "calculator",
        "url": None,
    },
]


def home(request):
    return render(request, "core/home.html", {"demo_cards": DEMO_CARDS})


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            user = User.objects.create_user(username=data["email"], email=data["email"], password=data["password1"])
            TeacherProfile.objects.create(
                user=user, full_name=data["full_name"], school=data["school"], city=data["city"]
            )
        login(request, user)
        messages.success(request, "Қош келдіңіз! Аккаунт жасалды.")
        return redirect("dashboard")
    return render(request, "registration/register.html", {"form": form})


@login_required
def dashboard(request):
    cards = list(Card.objects.filter(author=request.user))
    assignments = Assignment.objects.filter(teacher=request.user).select_related("card")[:20]
    return render(
        request,
        "core/dashboard.html",
        {
            "cards": cards,
            "approved_count": sum(1 for c in cards if c.is_approved),
            "assignments": assignments,
            "generations_today": ai.generations_today(request.user),
            "daily_limit": settings.DAILY_GENERATION_LIMIT,
        },
    )


def apply_check(card):
    """Жауапты тексеріп, нәтижені карточкаға жазады (сақтамайды)."""
    result = checker.check_card(card.content)
    card.answer_check = result["overall"]
    card.content = {**card.content, "checks": result}
    return result


@login_required
@require_http_methods(["GET", "POST"])
def card_new(request):
    form = CardCreateForm(request.POST or None)
    used = ai.generations_today(request.user)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            card_out, log = ai.generate_card(
                teacher=request.user,
                source_text=data["source_text"],
                grade=data["grade"],
                language=data["language"],
                n_questions=data["n_questions"],
                difficulty=data["difficulty"],
            )
        except ai.GenerationError as exc:
            messages.error(request, exc.user_message)
        else:
            card = Card(
                author=request.user,
                title=card_out.title[:200],
                grade=data["grade"],
                section=card_out.section,
                topic=card_out.topic[:200],
                language=data["language"],
                difficulty=data["difficulty"],
                source_text=data["source_text"],
                source_ref=data["source_ref"],
                content=ai.card_content(card_out),
            )
            apply_check(card)
            card.save()
            log.card = card
            log.save(update_fields=["card"])
            if card.answer_check == Card.AnswerCheck.MISMATCH:
                messages.warning(request, "Карточка дайын, бірақ жауапты тексеріңіз: сандар сәйкес келмеді.")
            else:
                messages.success(request, "Карточка дайын! Тексеріп, бекітіңіз.")
            return redirect("card_detail", pk=card.pk)
    return render(
        request,
        "core/card_new.html",
        {"form": form, "generations_today": used, "daily_limit": settings.DAILY_GENERATION_LIMIT},
    )


@login_required
def card_detail(request, pk):
    card = get_object_or_404(Card, pk=pk, author=request.user)
    return render(request, "core/card_detail.html", {"card": card, "checks": card.content.get("checks") or {}})
