import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from . import ai, checker, forms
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


BLOCKS = ("understand", "see", "test")
BLOCK_TITLES = {"understand": "Түсін", "see": "Көр", "test": "Тексер"}


def own_card(request, pk):
    """Мұғалім тек өз карточкасын көреді: басқасы — 404."""
    return get_object_or_404(Card, pk=pk, author=request.user)


def card_context(card, **extra):
    return {"card": card, "c": card.content, "checks": card.content.get("checks") or {}, **extra}


def toast_header(response, message, level="success"):
    # ensure_ascii: HTTP тақырыбында тек ASCII болуы керек, JSON \uXXXX-ті браузер өзі ашады
    response["HX-Trigger"] = json.dumps({"toast": {"message": message, "level": level}})
    return response


def block_response(request, card, block, *, edit=False, data=None, errors=None, toast=None, level="success"):
    context = card_context(
        card,
        block=block,
        block_title=BLOCK_TITLES[block],
        edit=edit,
        data=card.content.get(block) if data is None else data,
        errors=errors or [],
        oob=not edit,
    )
    response = render(request, "core/partials/block_response.html", context)
    if toast:
        toast_header(response, toast, level)
    return response


def save_block(card, block, value):
    """Блокты сақтайды, жауапты қайта тексереді. Бекітілген карточка қайта «жоба» болады."""
    was_approved = card.is_approved
    card.content = {**card.content, block: value}
    apply_check(card)
    if was_approved:
        card.status = Card.Status.DRAFT
    card.save()
    if was_approved:
        return "Сақталды. Карточка өзгерді — қайта бекітіңіз.", "warning"
    if card.answer_check == Card.AnswerCheck.MISMATCH:
        return "Сақталды, бірақ жауап сәйкес емес — тексеріңіз.", "warning"
    return "Сақталды", "success"


@login_required
def card_detail(request, pk):
    card = own_card(request, pk)
    return render(request, "core/card_detail.html", card_context(card, blocks=BLOCKS))


@login_required
@require_http_methods(["GET", "POST"])
def card_block(request, pk, block):
    """GET — блокты көрсету (түзетуден бас тарту), POST — түзетілген блокты сақтау."""
    card = own_card(request, pk)
    if block not in BLOCKS:
        raise Http404
    if request.method == "GET":
        return block_response(request, card, block)
    try:
        data = json.loads(request.POST.get("payload") or "null")
    except json.JSONDecodeError:
        data = None
    if data is None:
        return block_response(request, card, block, edit=True, errors=["Деректер жіберілмеді."])
    clean, errors = forms.clean_block(block, data)
    if errors:
        return block_response(request, card, block, edit=True, data=data, errors=errors)
    message, level = save_block(card, block, clean)
    return block_response(request, card, block, toast=message, level=level)


@login_required
def card_block_edit(request, pk, block):
    card = own_card(request, pk)
    if block not in BLOCKS:
        raise Http404
    return block_response(request, card, block, edit=True)


@login_required
@require_POST
def card_block_regenerate(request, pk, block):
    card = own_card(request, pk)
    if block not in BLOCKS:
        raise Http404
    try:
        value = ai.regenerate_block(
            teacher=request.user, card=card, block=block, instruction=request.POST.get("instruction", "")[:300]
        )
    except ai.GenerationError as exc:
        return block_response(request, card, block, toast=exc.user_message, level="error")
    message, level = save_block(card, block, value)
    if level == "success":
        message = f"«{BLOCK_TITLES[block]}» блогы қайта жасалды"
    return block_response(request, card, block, toast=message, level=level)


@login_required
@require_POST
def card_approve(request, pk):
    card = own_card(request, pk)
    if not all(card.content.get(b) for b in BLOCKS):
        messages.error(request, "Карточка толық емес: үш блок та болуы керек.")
    else:
        card.status = Card.Status.APPROVED
        card.save(update_fields=["status", "updated_at"])
        messages.success(request, "Карточка бекітілді")
    return redirect("card_detail", pk=card.pk)


@login_required
@require_POST
def card_delete(request, pk):
    card = own_card(request, pk)
    card.delete()
    messages.success(request, "Карточка жойылды")
    return redirect("dashboard")
