"""ТүсінМат деректер моделі (ТЗ, 6-бөлім)."""

import secrets

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

# Ұқсас таңбалар (0/O, 1/I/L) алынып тасталған — кодты тақтадан оқу оңай.
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 6


class TeacherProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile", verbose_name="қолданушы"
    )
    full_name = models.CharField("аты-жөні", max_length=150)
    school = models.CharField("мектебі", max_length=200)
    city = models.CharField("қаласы", max_length=100)

    class Meta:
        verbose_name = "мұғалім профилі"
        verbose_name_plural = "мұғалім профильдері"

    def __str__(self):
        return self.full_name


def teacher_name(user):
    """Мұғалімнің аты-жөні (профиль болмаса — email немесе логин)."""
    try:
        return user.profile.full_name
    except (AttributeError, TeacherProfile.DoesNotExist):
        return user.email or user.username


class Card(models.Model):
    class Section(models.TextChoices):
        ALGEBRA = "algebra", "Алгебра"
        GEOMETRY = "geometry", "Геометрия"

    class Language(models.TextChoices):
        KK = "kk", "Қазақ тілі"
        RU = "ru", "Орыс тілі"

    class Difficulty(models.TextChoices):
        BASIC = "basic", "Базалық"
        MEDIUM = "medium", "Орта"
        ADVANCED = "advanced", "Жоғары"

    class Status(models.TextChoices):
        DRAFT = "draft", "Жоба"
        APPROVED = "approved", "Бекітілген"

    class AnswerCheck(models.TextChoices):
        OK = "ok", "✓ тексерілді"
        MISMATCH = "mismatch", "⚠ сәйкес емес"
        MANUAL = "manual", "қолмен тексеру қажет"

    GRADE_CHOICES = [(g, f"{g}-сынып") for g in range(5, 12)]

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cards", verbose_name="авторы"
    )
    title = models.CharField("атауы", max_length=200)
    grade = models.PositiveSmallIntegerField("сынып", choices=GRADE_CHOICES)
    section = models.CharField("бөлім", max_length=20, choices=Section.choices, default=Section.ALGEBRA)
    topic = models.CharField("тақырып", max_length=200, blank=True)
    language = models.CharField("тіл", max_length=2, choices=Language.choices, default=Language.KK)
    difficulty = models.CharField("күрделілік", max_length=10, choices=Difficulty.choices, default=Difficulty.MEDIUM)
    source_text = models.TextField("есеп немесе тақырып")
    source_ref = models.CharField("дереккөз", max_length=300, blank=True)
    image = models.ImageField("есептің суреті", upload_to="cards/%Y/%m/", blank=True)
    content = models.JSONField("мазмұны", default=dict, blank=True)
    status = models.CharField("күйі", max_length=10, choices=Status.choices, default=Status.DRAFT)
    is_public = models.BooleanField("кітапханада жарияланған", default=False)
    rights_confirmed = models.BooleanField("таратуға құқығы бар", default=False)
    answer_check = models.CharField(
        "жауапты тексеру", max_length=10, choices=AnswerCheck.choices, default=AnswerCheck.MANUAL
    )
    copied_from = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="copies", verbose_name="түпнұсқасы"
    )
    copies_count = models.PositiveIntegerField("көшірілу саны", default=0)
    created_at = models.DateTimeField("жасалған уақыты", auto_now_add=True)
    updated_at = models.DateTimeField("өзгертілген уақыты", auto_now=True)

    class Meta:
        verbose_name = "карточка"
        verbose_name_plural = "карточкалар"
        ordering = ["-updated_at"]

    def __str__(self):
        return self.title

    @property
    def is_approved(self):
        return self.status == self.Status.APPROVED

    @property
    def questions(self):
        return (self.content or {}).get("test") or []


def generate_code():
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


class Study(models.Model):
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="studies", verbose_name="мұғалім"
    )
    title = models.CharField("атауы", max_length=200)
    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="studies", verbose_name="карточка")
    # Кейінгі тестке арналған параллель тест (сол деңгей, басқа сандар)
    parallel_test = models.JSONField("параллель тест", default=list, blank=True)
    created_at = models.DateTimeField("жасалған уақыты", auto_now_add=True)

    class Meta:
        verbose_name = "зерттеу"
        verbose_name_plural = "зерттеулер"
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class Assignment(models.Model):
    class Mode(models.TextChoices):
        PRACTICE = "practice", "Жаттығу"
        PRE = "pre", "Алдын ала тест"
        POST = "post", "Кейінгі тест"
        LIVE = "live", "Тірі викторина"
        GAME = "game", "Арқан тартыс (телефонмен)"

    class LiveState(models.TextChoices):
        LOBBY = "lobby", "Күту"
        QUESTION = "question", "Сұрақ ашық"
        REVEAL = "reveal", "Жауап көрсетілді"
        FINISHED = "finished", "Аяқталды"

    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="assignments", verbose_name="карточка")
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="assignments", verbose_name="мұғалім"
    )
    code = models.CharField("коды", max_length=CODE_LENGTH, unique=True, editable=False)
    class_label = models.CharField("сынып атауы", max_length=50)
    mode = models.CharField("режимі", max_length=10, choices=Mode.choices, default=Mode.PRACTICE)
    study = models.ForeignKey(
        Study,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assignments",
        verbose_name="зерттеу",
    )
    survey_enabled = models.BooleanField("сауалнама қосулы", default=False)
    is_open = models.BooleanField("ашық", default=True)
    # Тірі викторина: мұғалім сұрақтарды проекторда бір-бірлеп ашады
    live_state = models.CharField("викторина күйі", max_length=10, choices=LiveState.choices, default=LiveState.LOBBY)
    live_index = models.PositiveSmallIntegerField("ағымдағы сұрақ", default=0)
    live_started_at = models.DateTimeField("сұрақ ашылған уақыт", null=True, blank=True)
    # Телефонмен ойнайтын топтық ойын (team_game.py): түрі, топтар, сұрақтар көшірмесі, жеңімпаз.
    # Күйі live_state-те: lobby → question (ойын жүріп жатыр) → finished.
    game = models.JSONField("ойын", default=dict, blank=True)
    created_at = models.DateTimeField("жасалған уақыты", auto_now_add=True)

    class Meta:
        verbose_name = "тапсырма"
        verbose_name_plural = "тапсырмалар"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.code} — {self.class_label}"

    def save(self, *args, **kwargs):
        if not self.code:
            code = generate_code()
            while Assignment.objects.filter(code=code).exists():
                code = generate_code()
            self.code = code
        super().save(*args, **kwargs)

    @property
    def is_live(self):
        return self.mode == self.Mode.LIVE

    @property
    def is_game(self):
        return self.mode == self.Mode.GAME

    @property
    def questions(self):
        """Осы тапсырманың сұрақтары: кейінгі тест параллель тестті қолданады."""
        if self.mode == self.Mode.POST and self.study_id and self.study.parallel_test:
            return self.study.parallel_test
        if self.mode == self.Mode.GAME:
            from .team_game import game_questions

            return game_questions(self)
        return self.card.questions


class Attempt(models.Model):
    assignment = models.ForeignKey(
        Assignment, on_delete=models.CASCADE, related_name="attempts", verbose_name="тапсырма"
    )
    # Оқушы туралы тек аты (немесе лақап аты) сақталады
    student_name = models.CharField("оқушының аты", max_length=60)
    answers = models.JSONField("жауаптары", default=list, blank=True)
    score = models.PositiveSmallIntegerField("балы", default=0)
    max_score = models.PositiveSmallIntegerField("ең жоғары балл", default=0)
    # Тірі викторина: жылдам әрі дұрыс жауапқа көбірек ұпай
    points = models.PositiveIntegerField("ұпай", default=0)
    answer_points = models.JSONField("сұрақтар бойынша ұпай", default=list, blank=True)
    # Топтық ойын: оқушының тобы және қате жауаптан кейінгі қысқа үзіліс
    team = models.PositiveSmallIntegerField("тобы", null=True, blank=True)
    locked_until = models.DateTimeField("келесі жауапқа дейін", null=True, blank=True)
    duration_sec = models.PositiveIntegerField("ұзақтығы (сек)", null=True, blank=True)
    created_at = models.DateTimeField("басталған уақыты", auto_now_add=True)
    finished_at = models.DateTimeField("аяқталған уақыты", null=True, blank=True)

    class Meta:
        verbose_name = "тапсыру"
        verbose_name_plural = "тапсырулар"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.student_name} ({self.score}/{self.max_score})"

    @property
    def is_finished(self):
        return self.finished_at is not None

    @property
    def percent(self):
        return round(100 * self.score / self.max_score) if self.max_score else 0

    def finish(self):
        self.finished_at = timezone.now()
        self.duration_sec = int((self.finished_at - self.created_at).total_seconds())


LIKERT = [MinValueValidator(1), MaxValueValidator(5)]


class SurveyResponse(models.Model):
    QUESTIONS = [
        ("q1", "Тақырып түсінікті болды"),
        ("q2", "Өмірлік мысал көмектесті"),
        ("q3", "График көмектесті"),
        ("q4", "Осындай сабақ тағы болса екен"),
    ]

    assignment = models.ForeignKey(
        Assignment, on_delete=models.CASCADE, related_name="survey_responses", verbose_name="тапсырма"
    )
    student_name = models.CharField("оқушының аты", max_length=60)
    q1 = models.PositiveSmallIntegerField(QUESTIONS[0][1], validators=LIKERT)
    q2 = models.PositiveSmallIntegerField(QUESTIONS[1][1], validators=LIKERT)
    q3 = models.PositiveSmallIntegerField(QUESTIONS[2][1], validators=LIKERT)
    q4 = models.PositiveSmallIntegerField(QUESTIONS[3][1], validators=LIKERT)
    comment = models.TextField("пікір", blank=True)
    created_at = models.DateTimeField("уақыты", auto_now_add=True)

    class Meta:
        verbose_name = "сауалнама жауабы"
        verbose_name_plural = "сауалнама жауаптары"
        ordering = ["-created_at"]

    def __str__(self):
        return self.student_name


class GenerationLog(models.Model):
    class Kind(models.TextChoices):
        CARD = "card", "Карточка"
        BLOCK = "block", "Блок"
        PARALLEL = "parallel", "Параллель тест"
        GAME = "game", "Ойын сұрақтары"

    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="generation_logs", verbose_name="мұғалім"
    )
    card = models.ForeignKey(
        Card, on_delete=models.SET_NULL, null=True, blank=True, related_name="generation_logs", verbose_name="карточка"
    )
    kind = models.CharField("түрі", max_length=10, choices=Kind.choices, default=Kind.CARD)
    model = models.CharField("модель", max_length=100)
    tokens_in = models.PositiveIntegerField("кіріс токендер", default=0)
    tokens_out = models.PositiveIntegerField("шығыс токендер", default=0)
    duration_ms = models.PositiveIntegerField("ұзақтығы (мс)", default=0)
    ok = models.BooleanField("сәтті", default=False)
    error = models.TextField("қате", blank=True)
    created_at = models.DateTimeField("уақыты", auto_now_add=True)

    class Meta:
        verbose_name = "генерация журналы"
        verbose_name_plural = "генерация журналы"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.teacher} · {self.get_kind_display()} · {'✓' if self.ok else '✗'}"


class Report(models.Model):
    """Кітапханадағы карточкаға шағым (әкімші admin-де қарайды)."""

    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="reports", verbose_name="карточка")
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reports", verbose_name="шағымданушы"
    )
    reason = models.TextField("себебі")
    resolved = models.BooleanField("қаралды", default=False)
    created_at = models.DateTimeField("уақыты", auto_now_add=True)

    class Meta:
        verbose_name = "шағым"
        verbose_name_plural = "шағымдар"
        ordering = ["resolved", "-created_at"]

    def __str__(self):
        return f"{self.card} — {self.reporter}"
