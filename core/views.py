from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone

from .forms import RegisterForm
from .models import Assignment, Card, GenerationLog, TeacherProfile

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


def generations_today(user):
    start = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    return GenerationLog.objects.filter(teacher=user, created_at__gte=start).count()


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
            "generations_today": generations_today(request.user),
            "daily_limit": settings.DAILY_GENERATION_LIMIT,
        },
    )
