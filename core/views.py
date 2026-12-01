import copy
import csv
import json
import re
import socket
import uuid
from urllib.parse import urlencode

import qrcode
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import F
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_http_methods, require_POST
from qrcode.image.svg import SvgPathImage

from . import ai, checker, forms, games, images, live, team_game
from .forms import CardCreateForm, RegisterForm
from .models import Assignment, Attempt, Card, Report, SurveyResponse, TeacherProfile
from .scenes import render_scene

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


# Платформаның мүмкіндіктері: басты бет пен «Платформа туралы» бетінде
FEATURES = [
    {"icon": "sparkles", "color": "bg-indigo-50 text-indigo-600", "title": "ЖИ карточка 1 минутта",
     "text": "Есеп немесе тақырып бойынша қадамдық шешім, өмірлік мысал, визуал және деңгейлік тест."},
    {"icon": "camera", "color": "bg-sky-50 text-sky-600", "title": "Суреттен есеп",
     "text": "Оқулықтың фотосын немесе сызбаны жүктеңіз — ЖИ шартты өзі оқиды."},
    {"icon": "cube", "color": "bg-violet-50 text-violet-600", "title": "3D фигуралар",
     "text": "Куб, пирамида, цилиндр, шар — айналдырып көруге болатын модель, көрінбейтін қырлар пунктирмен."},
    {"icon": "check-badge", "color": "bg-emerald-50 text-emerald-600", "title": "Жауапты автоматты тексеру",
     "text": "ЖИ берген сандар серверде қайта есептеледі: ✓ немесе ⚠ белгісі."},
    {"icon": "trophy", "color": "bg-rose-50 text-rose-600", "title": "Тірі викторина",
     "text": "Проекторда сұрақтар, телефоннан жарыс, бағандар мен үздіктер тізімі."},
    {"icon": "qr-code", "color": "bg-amber-50 text-amber-600", "title": "QR-кодпен сыныпқа беру",
     "text": "Оқушы тіркелмейді, тек атын жазады; нәтиже мұғалім экранында бірден."},
    {"icon": "printer", "color": "bg-slate-100 text-slate-700", "title": "Басып шығару және PDF",
     "text": "Интернеті жоқ сыныпқа A4 парақ: QR-код, бос жолдар, жауап кілті."},
    {"icon": "building-library", "color": "bg-teal-50 text-teal-600", "title": "Ортақ кітапхана",
     "text": "Әріптестердің бекіткен карточкалары: іздеу, сүзгі, «Өзіме көшіру»."},
]


def home(request):
    return render(request, "core/home.html", {"demo_cards": DEMO_CARDS, "features": FEATURES})


# ======================================================================== Ақпараттық беттер

HELP_STEPS = [
    {"title": "Тіркеліңіз", "text": "«Тіркелу» бетінде аты-жөніңізді, мектебіңізді және email-ды жазыңыз. Шақыру коды сұралса, оны әкімшіден алыңыз."},
    {"title": "Карточка жасаңыз", "text": "«Жаңа карточка» — есепті жазыңыз немесе оқулықтың фотосын жүктеңіз, сыныпты таңдаңыз. ЖИ 30–60 секундта Түсін, Көр, Тексер блоктарын жасайды."},
    {"title": "Тексеріп, бекітіңіз", "text": "Жауаптар серверде қайта есептеледі (✓ / ⚠). Кез келген блокты «Түзету» арқылы өзгертуге немесе тілегіңізді жазып «Қайта жасау» батырмасымен жаңартуға болады. Содан кейін «Бекіту»."},
    {"title": "Сыныпқа беріңіз", "text": "«Сыныпқа беру» — режимді таңдаңыз: жаттығу, алдын ала тест, кейінгі тест немесе тірі викторина. QR-кодты проекторға шығарыңыз."},
    {"title": "Нәтижені көріңіз", "text": "Нәтижелер беті әр 3 секунд сайын жаңарады: кім қай сұрақта қателесті, сыныптың орташа нәтижесі. Кестені CSV (Excel) ретінде жүктеуге болады."},
    {"title": "Сабақта көрсетіңіз", "text": "«Проектор режимі» карточканы үлкен қаріппен ашады, қадамдарды пультпен (→) бір-бірлеп көрсетесіз. Интернеті жоқ сыныпқа — «Басып шығару»."},
]

FAQ = [
    {"q": "Платформа ақылы ма?", "a": "Жоқ, мұғалімдер үшін тегін. Бір мұғалімге күніне ЖИ генерациясының шегі бар (әдепкі 30)."},
    {"q": "Оқушыға тіркелу керек пе?", "a": "Жоқ. Оқушы QR-кодты сканерлеп немесе кодты жазып, тек атын көрсетеді. Телефон нөмірі мен email сұралмайды."},
    {"q": "ЖИ қателессе ше?", "a": "ЖИ жасаған сандар серверде қайта есептеледі: сәйкес келмесе «⚠ сәйкес емес» белгісі шығады. Карточканы оқушыға тек сіз бекіткен соң беруге болады, кез келген блокты түзете аласыз."},
    {"q": "Қай сыныптарға арналған?", "a": "5–11 сыныптардың алгебра және геометрия тақырыптарына. Кеңістік фигуралары 3D модельмен көрсетіледі."},
    {"q": "Интернет нашар болса?", "a": "Сыныпта ноутбук пен телефондарды бір Wi-Fi-ға қосуға болады, ал интернет мүлде жоқ болса — карточканы алдын ала басып шығарыңыз. ЖИ генерациясы ғана интернетті қажет етеді."},
    {"q": "Оқулықтағы есепті қолдануға бола ма?", "a": "Иә, бірақ «Дереккөз» өрісіне оқулықтың атауы мен бетін жазыңыз. Кітапханаға тек таратуға құқығыңыз бар материалды жариялаңыз."},
    {"q": "Шақыру кодын қайдан аламын?", "a": "Платформа әкімшісінен немесе мектеп әкімшілігінен. «Байланыс» бетіндегі мекенжайға жазуға болады."},
    {"q": "Деректерім қайда сақталады?", "a": "Платформа серверінде. Оқушы нәтижелерін тек тапсырманы берген мұғалім көреді. Толығырақ — «Құпиялылық саясаты» бетінде."},
]


def about(request):
    return render(request, "core/pages/about.html", {"features": FEATURES})


def help_page(request):
    return render(request, "core/pages/help.html", {"teacher_steps": HELP_STEPS, "faq": FAQ})


def privacy(request):
    return render(request, "core/pages/privacy.html")


def terms(request):
    return render(request, "core/pages/terms.html")


def contact(request):
    return render(request, "core/pages/contact.html")


# Шақыру кодын тереңдетіп іздеуден (brute force) қорғаныс: бір IP-ден 15 минутта 10 қате әрекет
REGISTER_MAX_FAILS = 10
REGISTER_LOCK_SECONDS = 15 * 60


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = RegisterForm(request.POST or None)
    if request.method == "POST":
        fail_key = f"register-fail:{client_ip(request)}"
        valid = form.is_valid()
        if settings.REGISTRATION_CODES and (cache.get(fail_key) or 0) >= REGISTER_MAX_FAILS:
            form.add_error(None, "Шақыру коды тым көп рет қате терілді. 15 минуттан кейін қайта көріңіз.")
            valid = False
        elif "invite_code" in form.errors and request.POST.get("invite_code", "").strip():
            if not cache.add(fail_key, 1, REGISTER_LOCK_SECONDS):
                try:
                    cache.incr(fail_key)
                except ValueError:
                    cache.set(fail_key, 1, REGISTER_LOCK_SECONDS)
    else:
        valid = False
    if valid:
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
    form = CardCreateForm(request.POST or None, request.FILES or None)
    used = ai.generations_today(request.user)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        image = data.get("image")  # дайын JPEG (forms.clean_image) немесе None
        image_bytes = image.read() if image else None
        try:
            card_out, log = ai.generate_card(
                teacher=request.user,
                source_text=data["source_text"],
                grade=data["grade"],
                language=data["language"],
                n_questions=data["n_questions"],
                difficulty=data["difficulty"],
                image=image_bytes,
            )
        except ai.GenerationError as exc:
            messages.error(request, exc.user_message)
            if image:
                messages.info(request, "Суретті қайта таңдаңыз: қауіпсіздік үшін браузер оны сақтамайды.")
        else:
            # Суреттен оқылған шарт мәтін ретінде сақталады (кітапханада іздеу және «Есеп» бөлімі үшін)
            problem = (getattr(card_out, "problem", "") or "").strip()
            card = Card(
                author=request.user,
                title=card_out.title[:200],
                grade=data["grade"],
                section=card_out.section,
                topic=card_out.topic[:200],
                language=data["language"],
                difficulty=data["difficulty"],
                source_text=problem or data["source_text"],
                source_ref=data["source_ref"],
                content=ai.card_content(card_out),
            )
            if image:
                card.image.save(image.name, ContentFile(image_bytes), save=False)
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
        {
            "form": form,
            "generations_today": used,
            "daily_limit": settings.DAILY_GENERATION_LIMIT,
            "max_image_mb": settings.CARD_IMAGE_MAX_MB,
        },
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
def card_games(request, pk, edit_data=None, errors=None):
    """Ойындар: мұғалім ойын түрін таңдайды; сұрақтарды ЖИ карточка тақырыбына жасайды."""
    card = own_card(request, pk)
    bank = card.content.get("game")
    return render(
        request,
        "core/card_games.html",
        {
            "card": card,
            "bank": bank,
            "count": games.question_count(bank),
            "kinds": [
                {
                    "key": key,
                    **kind,
                    "choices": list(range(kind["teams"][0], kind["teams"][1] + 1)),
                    "names": [t["name"] for t in games.teams_for(key, kind["teams"][1], [])],
                }
                for key, kind in games.KINDS.items()
            ],
            "edit_data": edit_data if edit_data is not None else bank,
            "errors": errors or [],
        },
        status=400 if errors else 200,
    )


@login_required
@require_POST
def card_games_generate(request, pk):
    card = own_card(request, pk)
    try:
        bank = ai.generate_game_bank(teacher=request.user, card=card)
    except ai.GenerationError as exc:
        messages.error(request, exc.user_message)
        return redirect("card_games", pk=card.pk)
    card.content = {**card.content, "game": bank}
    card.save(update_fields=["content", "updated_at"])
    messages.success(request, f"Ойын сұрақтары дайын: {games.question_count(bank)} сұрақ. Ойын түрін таңдаңыз.")
    return redirect("card_games", pk=card.pk)


@login_required
@require_POST
def card_games_save(request, pk):
    """Мұғалім түзеткен сұрақтар банкін сақтау."""
    card = own_card(request, pk)
    try:
        raw = json.loads(request.POST.get("payload") or "{}")
    except ValueError:
        raw = {}
    bank, errors = games.clean_bank(raw if isinstance(raw, dict) else {})
    if errors or not bank:
        return card_games(request, pk, edit_data=raw, errors=errors[:8] or ["Сұрақтар бос."])
    card.content = {**card.content, "game": bank}
    card.save(update_fields=["content", "updated_at"])
    messages.success(request, "Ойын сұрақтары сақталды.")
    return redirect("card_games", pk=card.pk)


@login_required
@require_POST
def card_game_live(request, pk):
    """Телефонмен ойнайтын ойын (арқан тартыс, топтық жарыс, спиннер): жаңа ойын ашып, проектор бетіне өтеді."""
    card = own_card(request, pk)
    if not card.content.get("game"):
        messages.info(request, "Алдымен ойын сұрақтарын жасаңыз.")
        return redirect("card_games", pk=card.pk)
    assignment = team_game.create(
        card,
        request.user,
        " ".join(request.POST.get("class_label", "").split())[:50],
        request.POST.getlist("name"),
        request.POST.get("length", team_game.DEFAULT_WIN),
        kind=request.POST.get("kind", "tug"),
        team_count=request.POST.get("teams"),
    )
    return redirect("game_host", pk=assignment.pk)


@login_required
def game_host(request, pk):
    """Проектор: QR және топтар → арқан тартыс → жеңімпаз."""
    assignment = own_assignment(request, pk)
    if not assignment.is_game:
        return redirect("assignment_detail", pk=assignment.pk)
    url = student_url(request, assignment)
    return render(
        request,
        "core/game_host.html",
        {
            "assignment": assignment,
            "card": assignment.card,
            "url": url,
            "short_url": url.split("://", 1)[-1].rstrip("/"),
            "qr": qr_svg(url),
            "state": team_game.host_state(assignment),
            "kind": games.KINDS[team_game.kind_of(assignment)],
            "kind_key": team_game.kind_of(assignment),
        },
    )


@login_required
def game_host_state(request, pk):
    assignment = own_assignment(request, pk)
    if not assignment.is_game:
        raise Http404
    return JsonResponse(team_game.host_state(assignment))


@login_required
@require_POST
def game_control(request, pk):
    assignment = own_assignment(request, pk)
    if not assignment.is_game:
        return JsonResponse({"error": "Бұл тапсырма ойын емес."}, status=400)
    try:
        action = str(json.loads(request.body or b"{}")["action"])
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"error": "Сұраныс дұрыс емес."}, status=400)
    assignment = team_game.control(assignment, action)
    return JsonResponse(team_game.host_state(assignment))


@login_required
def card_game_play(request, pk, kind):
    card = own_card(request, pk)
    if kind not in games.KINDS:
        raise Http404
    bank = card.content.get("game")
    if not bank:
        messages.info(request, "Алдымен ойын сұрақтарын жасаңыз.")
        return redirect("card_games", pk=card.pk)
    teams = games.teams_for(kind, request.GET.get("teams"), request.GET.getlist("name"))
    config = {"kind": kind, "teams": teams, "bank": bank, "title": card.title}
    return render(request, "core/game_play.html", {"card": card, "kind": games.KINDS[kind], "config": config})


@login_required
@require_POST
def scene_preview(request):
    """«Көр» блогын өңдегенде өмірлік мысал суретінің алдын ала көрінісі (SVG)."""
    if len(request.body) > 20_000:
        return HttpResponse(status=413)
    try:
        payload = json.loads(request.body or b"{}")
    except ValueError:
        return HttpResponse(status=400)
    if not isinstance(payload, dict):
        return HttpResponse(status=400)
    svg = render_scene(payload.get("scene"), title=str(payload.get("title") or "")[:200])
    return HttpResponse(svg, content_type="text/html; charset=utf-8")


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
    image_name = card.image.name
    card.delete()
    images.delete_if_unused(image_name, Card)
    messages.success(request, "Карточка жойылды")
    return redirect("dashboard")


@login_required
def card_print(request, pk):
    """Басып шығаруға арналған A4 парақ: есеп, Түсін, Көр, Тексер, QR-код (браузерде «PDF ретінде сақтау»).

    Өз карточкасы немесе кітапханадағы карточка. QR-код — мұғалімнің осы карточкаға берген тапсырмасы
    (?a=<id>; әдепкіде ең соңғы ашық тапсырма; ?a=0 — QR-сыз). ?answers=1 — соңында жауап кілті,
    ?solution=0 — шешімнің орнына бос жол (оқушы өзі шығарады).
    """
    card = visible_card(request, pk)
    assignments = list(Assignment.objects.filter(card=card, teacher=request.user))
    choice = request.GET.get("a", "")
    if choice == "0":
        selected = None
    elif choice.isdigit():
        selected = next((a for a in assignments if a.pk == int(choice)), None)
    else:
        selected = next((a for a in assignments if a.is_open), None)
    show_answers = request.GET.get("answers") == "1"
    show_solution = request.GET.get("solution", "1") != "0"
    qr_url = student_url(request, selected) if selected else ""
    # «Жүктеу (PDF)» файлының аты: карточка атауы (файл атауына жарамсыз таңбаларсыз)
    pdf_name = re.sub(r'[\\/:*?"<>|\s]+', " ", card.title).strip()[:80] or "tusinmat"
    if show_answers:
        pdf_name += " (жауап кілті)"
    return render(
        request,
        "core/card_print.html",
        card_context(
            card,
            assignments=assignments,
            selected=selected,
            qr=qr_svg(qr_url) if selected else None,
            qr_url=qr_url,
            show_answers=show_answers,
            show_solution=show_solution,
            is_own=card.author_id == request.user.id,
            pdf_filename=f"{pdf_name}.pdf",
        ),
    )


@login_required
@require_POST
def card_image(request, pk):
    """Есептің суретін қосу, ауыстыру немесе өшіру. Бекітілген карточка қайта «жоба» болады."""
    card = own_card(request, pk)
    old_name = card.image.name
    if request.POST.get("action") == "remove":
        if not old_name:
            return redirect("card_detail", pk=card.pk)
        card.image = ""
        message = "Сурет өшірілді"
    else:
        form = forms.CardImageForm(request.POST, request.FILES)
        if not form.is_valid():
            messages.error(request, " ".join(form.errors["image"]))
            return redirect("card_detail", pk=card.pk)
        image = form.cleaned_data["image"]
        card.image.save(image.name, image, save=False)
        message = "Сурет ауыстырылды" if old_name else "Сурет қосылды"
    was_approved = card.is_approved
    if was_approved:
        card.status = Card.Status.DRAFT
    card.save()
    images.delete_if_unused(old_name, Card)
    if was_approved:
        messages.warning(request, f"{message}. Карточка өзгерді — қайта бекітіңіз.")
    else:
        messages.success(request, message)
    return redirect("card_detail", pk=card.pk)


# ======================================================================== Ортақ кітапхана (F9)

LIBRARY_PAGE_SIZE = 24


def library_queryset():
    """Кітапханада тек бекітілген әрі жарияланған карточкалар көрінеді."""
    return Card.objects.filter(status=Card.Status.APPROVED, is_public=True).select_related("author__profile")


def search_cards(cards, query):
    """Іздеу. SQLite кириллицаның бас/кіші әрпін ажыратады, сондықтан Python-да салыстырамыз."""
    words = query.casefold().split()
    if not words:
        return list(cards)
    found = []
    for card in cards:
        text = f"{card.title} {card.topic} {card.source_text}".casefold()
        if all(word in text for word in words):
            found.append(card)
    return found


@login_required
def library(request):
    params = request.GET
    qs = library_queryset()
    topics = sorted(set(qs.exclude(topic="").values_list("topic", flat=True)), key=str.casefold)

    grade = params.get("grade", "")
    if grade.isdigit() and 5 <= int(grade) <= 11:
        qs = qs.filter(grade=int(grade))
    else:
        grade = ""
    section = params.get("section", "") if params.get("section") in Card.Section.values else ""
    if section:
        qs = qs.filter(section=section)
    language = params.get("language", "") if params.get("language") in Card.Language.values else ""
    if language:
        qs = qs.filter(language=language)
    topic = params.get("topic", "") if params.get("topic") in topics else ""
    if topic:
        qs = qs.filter(topic=topic)
    sort = "popular" if params.get("sort") == "popular" else "new"
    qs = qs.order_by("-copies_count", "-updated_at") if sort == "popular" else qs.order_by("-updated_at")
    query = params.get("q", "").strip()[:100]

    page = Paginator(search_cards(qs, query), LIBRARY_PAGE_SIZE).get_page(params.get("page"))
    filters = {"q": query, "grade": grade, "section": section, "language": language, "topic": topic, "sort": sort}
    query_string = urlencode({k: v for k, v in filters.items() if v and not (k == "sort" and v == "new")})
    context = {
        "page": page,
        "filters": filters,
        "topics": topics,
        "query_string": query_string,
        "grades": range(5, 12),
        "sections": Card.Section.choices,
        "languages": Card.Language.choices,
        "total": page.paginator.count,
    }
    template = "core/partials/library_results.html" if request.headers.get("HX-Request") else "core/library.html"
    return render(request, template, context)


def visible_card(request, pk):
    """Кітапханадағы карточка (немесе өз карточкасы). Қалғаны — 404."""
    card = get_object_or_404(Card.objects.select_related("author__profile", "copied_from"), pk=pk)
    if card.author_id != request.user.id and not (card.is_public and card.is_approved):
        raise Http404
    return card


@login_required
def library_detail(request, pk):
    card = visible_card(request, pk)
    already_reported = card.reports.filter(reporter=request.user, resolved=False).exists()
    return render(
        request,
        "core/library_detail.html",
        card_context(card, blocks=BLOCKS, is_own=card.author_id == request.user.id, already_reported=already_reported),
    )


@login_required
@require_POST
def library_copy(request, pk):
    original = visible_card(request, pk)
    if original.author_id == request.user.id:
        messages.info(request, "Бұл — өзіңіздің карточкаңыз.")
        return redirect("card_detail", pk=original.pk)
    with transaction.atomic():
        card = Card.objects.create(
            author=request.user,
            title=original.title,
            grade=original.grade,
            section=original.section,
            topic=original.topic,
            language=original.language,
            difficulty=original.difficulty,
            source_text=original.source_text,
            source_ref=original.source_ref,
            content=copy.deepcopy(original.content),
            answer_check=original.answer_check,
            status=Card.Status.DRAFT,
            copied_from=original,
        )
        # Көшірменің суреті — бөлек файл: түпнұсқа өшсе немесе ауысса да, көшірмеде қалады
        image_bytes = images.read_bytes(original.image)
        if image_bytes:
            card.image.save(f"{uuid.uuid4().hex}.jpg", ContentFile(image_bytes), save=True)
        Card.objects.filter(pk=original.pk).update(copies_count=F("copies_count") + 1)
    messages.success(request, "Карточка көшірілді. Енді оны өзгертіп, бекітіп, сыныпқа бере аласыз.")
    return redirect("card_detail", pk=card.pk)


@login_required
@require_POST
def library_report(request, pk):
    card = visible_card(request, pk)
    reason = request.POST.get("reason", "").strip()[:1000]
    if not reason:
        messages.error(request, "Шағымның себебін жазыңыз.")
    elif card.reports.filter(reporter=request.user, resolved=False).exists():
        messages.info(request, "Сіз бұл карточкаға бұрын шағым жібергенсіз. Әкімші қарап жатыр.")
    else:
        Report.objects.create(card=card, reporter=request.user, reason=reason)
        messages.success(request, "Шағым жіберілді. Әкімші қарайды.")
    return redirect("library_detail", pk=card.pk)


@login_required
@require_POST
def card_publish(request, pk):
    card = own_card(request, pk)
    if not card.is_approved:
        messages.error(request, "Кітапханаға тек бекітілген карточка жарияланады.")
    elif request.POST.get("rights") != "on":
        messages.error(request, "Жариялау үшін «Бұл материалды таратуға құқығым бар» белгісін қойыңыз.")
    else:
        card.is_public = True
        card.rights_confirmed = True
        card.save(update_fields=["is_public", "rights_confirmed", "updated_at"])
        messages.success(request, "Карточка ортақ кітапханаға жарияланды")
    return redirect("card_detail", pk=card.pk)


@login_required
@require_POST
def card_unpublish(request, pk):
    card = own_card(request, pk)
    card.is_public = False
    card.save(update_fields=["is_public", "updated_at"])
    messages.success(request, "Карточка кітапханадан алынды")
    return redirect("card_detail", pk=card.pk)


# ======================================================================== Сыныпқа беру (F6)


def qr_svg(url):
    """Сілтемеге QR-код (SVG, сурет кітапханасыз)."""
    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=2, image_factory=SvgPathImage
    )
    qr.add_data(url)
    qr.make(fit=True)
    svg = qr.make_image().to_string(encoding="unicode")
    svg = re.sub(r'\s(width|height)="[^"]*"', "", svg, count=2)
    return mark_safe(svg.replace("<svg", '<svg class="block h-full w-full" role="img" aria-label="QR"', 1))


LOCAL_HOSTS = ("localhost", "127.0.0.1", "[::1]")


def lan_ip():
    """Компьютердің Wi-Fi/желідегі IPv4 мекенжайы (UDP connect пакет жібермейді). Болмаса — None."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
    except OSError:
        return None
    finally:
        sock.close()
    return None if ip.startswith(("127.", "0.")) else ip


def student_url(request, assignment):
    """Оқушыға сілтеме. Сайт localhost арқылы ашылса, телефон аша алатын желілік мекенжай қолданылады."""
    path = reverse("student_page", args=[assignment.code])
    host = request.get_host()  # мысалы «127.0.0.1:8000», «localhost», «[::1]:8000»
    if host.startswith("["):
        hostname, _, rest = host.partition("]")
        hostname, port = hostname + "]", rest.lstrip(":")
    else:
        hostname, _, port = host.partition(":")
    if hostname in LOCAL_HOSTS:
        ip = lan_ip()
        if ip:
            return f"{request.scheme}://{ip}{':' + port if port else ''}{path}"
    return request.build_absolute_uri(path)


def own_assignment(request, pk):
    return get_object_or_404(Assignment.objects.select_related("card", "study"), pk=pk, teacher=request.user)


@login_required
@require_http_methods(["GET", "POST"])
def card_share(request, pk):
    card = own_card(request, pk)
    if not card.is_approved:
        messages.warning(request, "Алдымен карточканы тексеріп, бекітіңіз. Бекітілмеген карточка оқушыға берілмейді.")
        return redirect("card_detail", pk=card.pk)
    form = forms.AssignmentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        assignment = Assignment.objects.create(
            card=card,
            teacher=request.user,
            class_label=form.cleaned_data["class_label"],
            mode=form.cleaned_data["mode"],
            survey_enabled=form.cleaned_data["survey_enabled"],
        )
        messages.success(request, f"Тапсырма дайын. Коды: {assignment.code}")
        return redirect("assignment_detail", pk=assignment.pk)
    assignments = card.assignments.filter(teacher=request.user)
    return render(request, "core/card_share.html", {"card": card, "form": form, "assignments": assignments})


@login_required
def assignment_detail(request, pk):
    assignment = own_assignment(request, pk)
    if assignment.is_game:  # ойынның QR-ы мен басқаруы проектор бетінде
        return redirect("game_host", pk=assignment.pk)
    url = student_url(request, assignment)
    opened_locally = request.get_host().rsplit(":", 1)[0] in LOCAL_HOSTS
    url_host = url.split("://", 1)[-1].split("/", 1)[0].rsplit(":", 1)[0]
    return render(
        request,
        "core/assignment_detail.html",
        {
            "assignment": assignment,
            "card": assignment.card,
            "url": url,
            "short_url": url.split("://", 1)[-1].rstrip("/"),
            "qr": qr_svg(url),
            # localhost арқылы ашылып, желілік мекенжай табылмаса — телефондар аша алмайды
            "local_host": url_host in LOCAL_HOSTS,
            # localhost арқылы ашылды, бірақ QR желілік мекенжаймен жасалды
            "lan_url": opened_locally and url_host not in LOCAL_HOSTS,
        },
    )


@login_required
@require_POST
def assignment_toggle(request, pk):
    assignment = own_assignment(request, pk)
    assignment.is_open = not assignment.is_open
    assignment.save(update_fields=["is_open"])
    messages.success(request, "Тапсырма ашылды" if assignment.is_open else "Тапсырма жабылды")
    return redirect(request.POST.get("next") or reverse("assignment_detail", args=[assignment.pk]))


# ======================================================================== Нәтижелер (F8)


# ======================================================================== Тірі викторина (мұғалім)


@login_required
def live_host(request, pk):
    """Проекторға арналған басқару экраны: күту бөлмесі → сұрақтар → үздіктер."""
    assignment = own_assignment(request, pk)
    if not assignment.is_live:
        return redirect("assignment_detail", pk=assignment.pk)
    url = student_url(request, assignment)
    return render(
        request,
        "core/live_host.html",
        {
            "assignment": assignment,
            "card": assignment.card,
            "url": url,
            "short_url": url.split("://", 1)[-1].rstrip("/"),
            "qr": qr_svg(url),
            "state": live.host_state(assignment),
        },
    )


@login_required
def live_host_state(request, pk):
    assignment = own_assignment(request, pk)
    return JsonResponse(live.host_state(assignment))


@login_required
@require_POST
def live_control(request, pk):
    assignment = own_assignment(request, pk)
    if not assignment.is_live:
        return JsonResponse({"error": "Бұл тапсырма тірі викторина емес."}, status=400)
    try:
        data = json.loads(request.body or b"{}")
        action, from_state, from_index = str(data["action"]), str(data["state"]), int(data["index"])
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"error": "Сұраныс дұрыс емес."}, status=400)
    live.control(assignment, action, from_state, from_index)
    return JsonResponse(live.host_state(assignment))


def results_data(assignment):
    """Нәтижелер: әр оқушының баллы және әр сұрақ бойынша дұрыс жауап %."""
    questions = assignment.questions
    n = len(questions)
    answered = [0] * n
    correct = [0] * n
    students = []
    for attempt in assignment.attempts.order_by("created_at"):
        answers = list(attempt.answers or [])
        score = done = 0
        marks = []
        for i, q in enumerate(questions):
            choice = answers[i] if i < len(answers) else None
            if choice is None:
                marks.append(None)
                continue
            ok = choice == q.get("correct_index")
            answered[i] += 1
            done += 1
            if ok:
                correct[i] += 1
                score += 1
            marks.append(ok)
        students.append(
            {
                "id": attempt.id,
                "name": attempt.student_name,
                "score": score,
                "max": n,
                "percent": round(100 * score / n) if n else 0,
                "answered": done,
                "finished": attempt.is_finished,
                "duration": attempt.duration_sec,
                "marks": marks,
            }
        )
    finished = [s for s in students if s["finished"]]
    return {
        "students": students,
        "questions": [
            {
                "n": i + 1,
                "level": q.get("level", ""),
                "answered": answered[i],
                "correct": correct[i],
                "percent": round(100 * correct[i] / answered[i]) if answered[i] else 0,
            }
            for i, q in enumerate(questions)
        ],
        "summary": {
            "joined": len(students),
            "finished": len(finished),
            "average": round(sum(s["percent"] for s in finished) / len(finished)) if finished else 0,
        },
        "is_open": assignment.is_open,
    }


@login_required
def assignment_results(request, pk):
    assignment = own_assignment(request, pk)
    return render(
        request,
        "core/assignment_results.html",
        {"assignment": assignment, "card": assignment.card, "data": results_data(assignment)},
    )


@login_required
def assignment_results_json(request, pk):
    return JsonResponse(results_data(own_assignment(request, pk)))


@login_required
def assignment_results_csv(request, pk):
    assignment = own_assignment(request, pk)
    data = results_data(assignment)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="results-{assignment.code}.csv"'
    response.write("﻿")  # BOM: Excel қазақ әріптерін дұрыс ашуы үшін
    writer = csv.writer(response, delimiter=";")
    n = len(data["questions"])
    writer.writerow(
        ["Оқушы", "Балл", "Ең жоғары балл", "Пайыз", "Уақыт (сек)", "Күйі"] + [f"{i}-сұрақ" for i in range(1, n + 1)]
    )
    for s in data["students"]:
        writer.writerow(
            [
                s["name"],
                s["score"],
                s["max"],
                s["percent"],
                s["duration"] if s["duration"] is not None else "",
                "аяқтады" if s["finished"] else "тапсырып жатыр",
            ]
            + ["" if m is None else int(m) for m in s["marks"]]
        )
    writer.writerow([])
    writer.writerow(["Сұрақ бойынша дұрыс жауап, %", "", "", "", "", ""] + [q["percent"] for q in data["questions"]])
    return response


# ======================================================================== Оқушы беті (F7)

SESSION_KEY = "attempts"


def client_ip(request):
    """Оқушының IP-і. Прокси тақырыптарына тек BEHIND_PROXY=True болса сенеміз (nginx оларды өзі қояды)."""
    if settings.BEHIND_PROXY:
        real_ip = request.META.get("HTTP_X_REAL_IP", "").strip()
        if real_ip:
            return real_ip
    return request.META.get("REMOTE_ADDR", "")


def rate_limited(request, scope, limit, window=60):
    """Қарапайым шектеу: бір оқушы (сессия) және бір IP үшін минутына N сұраныс.

    Сыныптағы барлық телефон бір Wi-Fi (бір IP) арқылы шығады, сондықтан IP шегі жоғары.
    """
    checks = [(f"rl:{scope}:ip:{client_ip(request)}", limit * 40)]
    if request.session.session_key:
        checks.append((f"rl:{scope}:s:{request.session.session_key}", limit))
    for key, max_count in checks:
        if cache.add(key, 1, window):
            continue
        try:
            if cache.incr(key) > max_count:
                return True
        except ValueError:
            cache.set(key, 1, window)
    return False


def too_many(request, as_json=False):
    message = "Сұраныс тым көп. Бір минуттан кейін қайталаңыз."
    if as_json:
        return JsonResponse({"error": message}, status=429)
    return render(request, "core/student_message.html", {"title": "Сәл күте тұрыңыз", "message": message}, status=429)


def student_assignment(code):
    return get_object_or_404(Assignment.objects.select_related("card", "study", "card__author"), code=code.upper())


def session_attempt(request, assignment):
    attempt_id = request.session.get(SESSION_KEY, {}).get(assignment.code)
    if not attempt_id:
        return None
    return Attempt.objects.filter(pk=attempt_id, assignment=assignment).first()


def remember_attempt(request, attempt):
    attempts = request.session.get(SESSION_KEY, {})
    attempts[attempt.assignment.code] = attempt.pk
    request.session[SESSION_KEY] = attempts


def answer_payload(question, choice, mode):
    """Сұраққа жауап бергеннен кейін ғана дұрыс жауап жіберіледі. Алдын ала тестте — мүлде жіберілмейді."""
    if mode == Assignment.Mode.PRE:
        return {"recorded": True}
    return {
        "correct": choice == question.get("correct_index"),
        "correct_index": question.get("correct_index"),
        "explanation": question.get("explanation", ""),
    }


def unavailable(request, assignment):
    """Тапсырманы ашуға бола ма? Болмаса — оқушыға түсінікті хабарлама."""
    if not assignment.card.is_approved and not assignment.is_game:
        return render(
            request,
            "core/student_message.html",
            {"title": "Тапсырма әлі дайын емес", "message": "Мұғалім карточканы әлі бекітпеді. Сәл кейінірек қайта ашыңыз."},
        )
    if not assignment.is_open:
        return render(
            request,
            "core/student_message.html",
            {"title": "Тапсырма жабық", "message": "Мұғалім бұл тапсырманы жапты. Сұрағыңыз болса, мұғаліміңізге айтыңыз."},
        )
    return None


def student_enter(request):
    """Оқушы кодты қолмен енгізеді: /s/?code=ABC234"""
    code = re.sub(r"[^A-Za-z0-9]", "", request.GET.get("code", "")).upper()
    if code:
        if Assignment.objects.filter(code=code).exists():
            return redirect("student_page", code=code)
        return render(request, "core/student_enter.html", {"error": "Мұндай код табылмады. Тақтадағы кодты тексеріңіз.", "code": code})
    return render(request, "core/student_enter.html")


@require_http_methods(["GET", "POST"])
def student_page(request, code):
    assignment = student_assignment(code)
    card = assignment.card
    attempt = session_attempt(request, assignment)

    # Аяқталған тапсыруды (тапсырма жабылса да) көруге болады
    if attempt and attempt.is_finished and not assignment.is_game:
        return student_result(request, assignment, attempt)
    if assignment.is_game and attempt is not None:
        return student_game(request, assignment, attempt)

    blocked = unavailable(request, assignment)
    if blocked:
        return blocked

    if (assignment.is_live or assignment.is_game) and attempt is None and assignment.live_state == Assignment.LiveState.FINISHED:
        title = "Ойын аяқталды" if assignment.is_game else "Викторина аяқталды"
        message = "Бұл ойын аяқталып қойды." if assignment.is_game else "Бұл викторина аяқталып қойды. Келесі жолы ерте қосылыңыз!"
        return render(request, "core/student_message.html", {"title": title, "message": message})

    if attempt is None:
        form = forms.StudentNameForm(request.POST or None)
        if request.method == "POST":
            if rate_limited(request, "join", 10):
                return too_many(request)
            if form.is_valid():
                with transaction.atomic():  # топқа бөлу кезінде екі оқушы бір уақытта кірсе де топтар тең болады
                    if assignment.is_game:
                        Assignment.objects.select_for_update().filter(pk=assignment.pk).first()
                    attempt = Attempt.objects.create(
                        assignment=assignment,
                        student_name=form.cleaned_data["student_name"],
                        answers=[None] * len(assignment.questions),
                        max_score=len(assignment.questions),
                        team=team_game.assign_team(assignment) if assignment.is_game else None,
                    )
                remember_attempt(request, attempt)
                return redirect("student_page", code=assignment.code)
        return render(request, "core/student_name.html", {"assignment": assignment, "card": card, "form": form})

    if assignment.is_live:
        return render(
            request,
            "core/student_live.html",
            {
                "assignment": assignment,
                "card": card,
                "attempt": attempt,
                "live": {
                    "state": live.player_state(assignment, attempt),
                    "state_url": reverse("student_live_state", args=[assignment.code]),
                    "answer_url": reverse("student_live_answer", args=[assignment.code]),
                },
            },
        )

    questions = assignment.questions
    answers = list(attempt.answers or []) + [None] * max(0, len(questions) - len(attempt.answers or []))
    quiz = {
        "mode": assignment.mode,
        "answers": answers[: len(questions)],
        "results": [
            answer_payload(q, answers[i], assignment.mode) if answers[i] is not None else None
            for i, q in enumerate(questions)
        ],
        "answer_url": reverse("student_answer", args=[assignment.code]),
    }
    return render(
        request,
        "core/student_test.html",
        {
            "assignment": assignment,
            "card": card,
            "c": card.content,
            "attempt": attempt,
            "questions": [{"level": q.get("level"), "question": q.get("question"), "options": q.get("options")} for q in questions],
            "quiz": quiz,
            "has_answers": any(a is not None for a in quiz["answers"]),
            "show_card": assignment.mode == Assignment.Mode.PRACTICE,
        },
    )


def student_game(request, assignment, attempt):
    return render(
        request,
        "core/student_game.html",
        {
            "assignment": assignment,
            "card": assignment.card,
            "attempt": attempt,
            "game": {
                "state": team_game.player_state(assignment, attempt),
                "state_url": reverse("student_game_state", args=[assignment.code]),
                "answer_url": reverse("student_game_answer", args=[assignment.code]),
            },
        },
    )


def student_game_state(request, code):
    """Оқушының телефоны ойын күйін 1,5 с сайын сұрайды."""
    assignment = student_assignment(code)
    attempt = session_attempt(request, assignment)
    if attempt is None or not assignment.is_game:
        return JsonResponse({"error": "Алдымен атыңызды жазыңыз."}, status=403)
    if rate_limited(request, "live", 120):
        return too_many(request, as_json=True)
    return JsonResponse(team_game.player_state(assignment, attempt))


@require_POST
def student_game_answer(request, code):
    assignment = student_assignment(code)
    if rate_limited(request, "answer", 90):
        return too_many(request, as_json=True)
    if not assignment.is_game or not assignment.is_open:
        return JsonResponse({"error": "Ойын жабық."}, status=403)
    attempt = session_attempt(request, assignment)
    if attempt is None:
        return JsonResponse({"error": "Алдымен атыңызды жазыңыз."}, status=403)
    try:
        data = json.loads(request.body or b"{}")
        index, choice = int(data["q"]), int(data["choice"])
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"error": "Жауап дұрыс жіберілмеді."}, status=400)
    result, error = team_game.record_answer(assignment, attempt, index, choice)
    attempt.refresh_from_db()
    assignment.refresh_from_db()
    state = team_game.player_state(assignment, attempt)
    if error:
        return JsonResponse({"error": error, "state": state}, status=409)
    return JsonResponse({"result": result, "state": state})


@require_POST
def student_answer(request, code):
    assignment = student_assignment(code)
    if rate_limited(request, "answer", 60):
        return too_many(request, as_json=True)
    if assignment.is_game:
        return JsonResponse({"error": "Ойында жауап ойын бетінен беріледі."}, status=400)
    if not assignment.card.is_approved or not assignment.is_open:
        return JsonResponse({"error": "Тапсырма жабық."}, status=403)
    if assignment.is_live:  # викторинада дұрыс жауап сұрақ жабылғанша айтылмайды (student_live_answer)
        return JsonResponse({"error": "Викторинада жауап мұғалім ашқан сұраққа ғана беріледі."}, status=400)
    attempt = session_attempt(request, assignment)
    if attempt is None:
        return JsonResponse({"error": "Алдымен атыңызды жазыңыз."}, status=403)
    if attempt.is_finished:
        return JsonResponse({"error": "Тест аяқталған."}, status=409)
    questions = assignment.questions
    try:
        data = json.loads(request.body or b"{}")
        index, choice = int(data["q"]), int(data["choice"])
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"error": "Жауап дұрыс жіберілмеді."}, status=400)
    if not 0 <= index < len(questions) or not 0 <= choice < len(questions[index].get("options") or []):
        return JsonResponse({"error": "Жауап дұрыс жіберілмеді."}, status=400)

    with transaction.atomic():
        attempt = Attempt.objects.select_for_update().get(pk=attempt.pk)
        answers = list(attempt.answers or []) + [None] * max(0, len(questions) - len(attempt.answers or []))
        if answers[index] is None:  # бірінші жауап қана есептеледі
            answers[index] = choice
            attempt.answers = answers
            attempt.score = sum(1 for i, q in enumerate(questions) if answers[i] == q.get("correct_index"))
            attempt.save(update_fields=["answers", "score"])
        choice = answers[index]
    return JsonResponse(answer_payload(questions[index], choice, assignment.mode))


def student_live_state(request, code):
    """Оқушының телефоны викторина күйін 1,5 с сайын сұрайды."""
    assignment = student_assignment(code)
    attempt = session_attempt(request, assignment)
    if attempt is None or not assignment.is_live:
        return JsonResponse({"error": "Алдымен атыңызды жазыңыз."}, status=403)
    if rate_limited(request, "live", 120):
        return too_many(request, as_json=True)
    return JsonResponse(live.player_state(assignment, attempt))


@require_POST
def student_live_answer(request, code):
    assignment = student_assignment(code)
    if rate_limited(request, "answer", 60):
        return too_many(request, as_json=True)
    if not assignment.is_live or not assignment.card.is_approved or not assignment.is_open:
        return JsonResponse({"error": "Викторина жабық."}, status=403)
    attempt = session_attempt(request, assignment)
    if attempt is None:
        return JsonResponse({"error": "Алдымен атыңызды жазыңыз."}, status=403)
    try:
        data = json.loads(request.body or b"{}")
        index, choice = int(data["q"]), int(data["choice"])
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"error": "Жауап дұрыс жіберілмеді."}, status=400)
    saved, error = live.record_answer(assignment, attempt, index, choice)
    if not saved:
        return JsonResponse({"error": error}, status=409)
    return JsonResponse({"recorded": True})


@require_POST
def student_finish(request, code):
    assignment = student_assignment(code)
    attempt = session_attempt(request, assignment)
    if attempt and not attempt.is_finished and not assignment.is_live and not assignment.is_game:  # викторина мен ойынды мұғалім аяқтайды
        questions = assignment.questions
        answers = list(attempt.answers or [])
        attempt.score = sum(1 for i, q in enumerate(questions) if i < len(answers) and answers[i] == q.get("correct_index"))
        attempt.max_score = len(questions)
        attempt.finish()
        attempt.save(update_fields=["score", "max_score", "finished_at", "duration_sec"])
    return redirect("student_page", code=assignment.code)


@require_POST
def student_restart(request, code):
    """Жаттығу режимінде тестті қайта тапсыру (сол атпен жаңа тапсыру)."""
    assignment = student_assignment(code)
    attempt = session_attempt(request, assignment)
    if attempt and attempt.is_finished and assignment.mode == Assignment.Mode.PRACTICE and assignment.is_open:
        if rate_limited(request, "join", 10):
            return too_many(request)
        new = Attempt.objects.create(
            assignment=assignment,
            student_name=attempt.student_name,
            answers=[None] * len(assignment.questions),
            max_score=len(assignment.questions),
        )
        remember_attempt(request, new)
    return redirect("student_page", code=assignment.code)


def student_result(request, assignment, attempt):
    questions = assignment.questions
    answers = list(attempt.answers or [])
    review = []
    if assignment.mode != Assignment.Mode.PRE:
        for i, q in enumerate(questions):
            choice = answers[i] if i < len(answers) else None
            review.append({**q, "choice": choice, "is_correct": choice == q.get("correct_index")})
    survey_done = attempt.pk in request.session.get("surveys", [])
    return render(
        request,
        "core/student_result.html",
        {
            "assignment": assignment,
            "card": assignment.card,
            "attempt": attempt,
            "review": review,
            "show_survey": assignment.survey_enabled and not survey_done,
            "survey_done": survey_done,
            "survey_form": forms.SurveyForm(),
            "survey_questions": SurveyResponse.QUESTIONS,
            "can_restart": assignment.mode == Assignment.Mode.PRACTICE and assignment.is_open,
            "live_rank": live.rank_of(attempt, list(assignment.attempts.only("id", "points"))) if assignment.is_live else None,
        },
    )


@require_POST
def student_survey(request, code):
    assignment = student_assignment(code)
    attempt = session_attempt(request, assignment)
    done = request.session.get("surveys", [])
    if not attempt or not attempt.is_finished or not assignment.survey_enabled or attempt.pk in done:
        return redirect("student_page", code=assignment.code)
    if rate_limited(request, "survey", 5):
        return too_many(request)
    form = forms.SurveyForm(request.POST)
    if form.is_valid():
        SurveyResponse.objects.create(assignment=assignment, student_name=attempt.student_name, **form.cleaned_data)
        request.session["surveys"] = done + [attempt.pk]
        messages.success(request, "Рақмет! Пікіріңіз жіберілді.")
    else:
        messages.error(request, "Барлық сұраққа 1-ден 5-ке дейін баға қойыңыз.")
    return redirect("student_page", code=assignment.code)
