"""Claude API-ді «Такси» есебімен тексеру: python manage.py try_ai

Бір генерация жұмсалады (ақылы). Уақытын, жауабын және тексеру нәтижесін көрсетеді.
"""

import time

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from core import ai, checker

TAXI = "Шымкентте таксиге отыру 400 теңге, әр километр 150 теңге. 12 км жол қанша тұрады?"


class Command(BaseCommand):
    help = "Claude API-ді «Такси» есебімен тексереді (бір генерация жұмсалады)."

    def add_arguments(self, parser):
        parser.add_argument("--email", help="Генерация журналына жазылатын мұғалімнің email-і")
        parser.add_argument("--text", default=TAXI, help="Есеп мәтіні")

    def handle(self, *args, **options):
        User = get_user_model()
        users = User.objects.order_by("-is_superuser", "id")
        teacher = users.filter(email__iexact=options["email"]).first() if options["email"] else users.first()
        if teacher is None:
            raise CommandError("Алдымен мұғалім немесе әкімші аккаунтын жасаңыз (createsuperuser).")

        self.stdout.write(f"Модель: {ai.settings.ANTHROPIC_MODEL}, effort: {ai.settings.ANTHROPIC_EFFORT}")
        self.stdout.write("Генерация басталды...")
        started = time.monotonic()
        try:
            card, log = ai.generate_card(
                teacher=teacher,
                source_text=options["text"],
                grade=8,
                language="kk",
                n_questions=6,
                difficulty="medium",
            )
        except ai.GenerationError as exc:
            raise CommandError(f"{exc.user_message}\nТолығырақ: {exc.detail}") from exc
        seconds = time.monotonic() - started

        result = checker.check_card(ai.card_content(card))
        self.stdout.write(f"Уақыты: {seconds:.1f} с (шегі 60 с)")
        self.stdout.write(f"Токендер: {log.tokens_in} кіріс, {log.tokens_out} шығыс; модель: {log.model}")
        self.stdout.write(f"Атауы: {card.title}")
        self.stdout.write(f"Жауабы: {card.understand.final_answer}")
        self.stdout.write(f"Тексеру: {result['overall']} ({result['answer']['message']})")
        for i, (question, check) in enumerate(zip(card.test, result["questions"]), 1):
            self.stdout.write(f"  {i}. [{question.level}] {check['status']}: {question.question}")
        self.stdout.write(f"Визуал: {card.see.visual.type}")
        style = self.style.SUCCESS if result["overall"] == "ok" and seconds <= 60 else self.style.WARNING
        self.stdout.write(style("Дайын."))
