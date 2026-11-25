"""ЖИ-ді «Такси» есебімен тексеру: python manage.py try_ai

Бір генерация жұмсалады (ақылы). Уақытын, жауабын және тексеру нәтижесін көрсетеді.
Қолжетімді модельдер тізімі (ақысыз): python manage.py try_ai --models
"""

import time

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from core import ai, checker

TAXI = "Шымкентте таксиге отыру 400 теңге, әр километр 150 теңге. 12 км жол қанша тұрады?"


class Command(BaseCommand):
    help = "ЖИ-ді «Такси» есебімен тексереді (бір генерация жұмсалады)."

    def add_arguments(self, parser):
        parser.add_argument("--email", help="Генерация журналына жазылатын мұғалімнің email-і")
        parser.add_argument("--text", default=TAXI, help="Есеп мәтіні")
        parser.add_argument("--models", action="store_true", help="Кілтпен қолжетімді модельдерді ғана көрсету")

    def handle(self, *args, **options):
        self.stdout.write(f"Провайдер: {ai.provider()}, модель: {ai.model_name()}")
        if options["models"]:
            return self.list_models()

        User = get_user_model()
        users = User.objects.order_by("-is_superuser", "id")
        teacher = users.filter(email__iexact=options["email"]).first() if options["email"] else users.first()
        if teacher is None:
            raise CommandError("Алдымен мұғалім немесе әкімші аккаунтын жасаңыз (createsuperuser).")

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

    def list_models(self):
        try:
            client = ai._client()
            ids = sorted(m.id for m in client.models.list())
        except ai.GenerationError as exc:
            raise CommandError(exc.user_message) from exc
        except Exception as exc:  # noqa: BLE001
            error = ai._api_error(exc)
            raise CommandError(error.user_message if error else str(exc)) from exc
        if ai.provider() == "openai":
            ids = [i for i in ids if i.startswith(("gpt-", "o1", "o3", "o4", "chatgpt"))]
        for model_id in ids:
            mark = "  ← қазір таңдалған" if model_id == ai.model_name() else ""
            self.stdout.write(f"  {model_id}{mark}")
        setting = "OPENAI_MODEL" if ai.provider() == "openai" else "ANTHROPIC_MODEL"
        self.stdout.write(f"Барлығы: {len(ids)}. Модельді .env-те ({setting}) өзгертесіз.")
