"""Барлық карточканың жауабын қайта тексеру (тексерушіні жақсартқаннан кейін).

    manage.py recheck_cards            — нәтижені жаңартады
    manage.py recheck_cards --dry-run  — тек не өзгеретінін көрсетеді

Карточканың мазмұны, күйі (бекітілген/жоба) және өзгертілген уақыты өзгермейді — тек тексеру белгісі.
"""

from django.core.management.base import BaseCommand

from core import checker
from core.models import Card


class Command(BaseCommand):
    help = "Карточкалардың жауабын жаңа тексерушімен қайта тексереді"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Сақтамай, тек өзгерістерді көрсету")

    def handle(self, *args, dry_run=False, **options):
        changed = 0
        total = 0
        for card in Card.objects.only("id", "title", "content", "answer_check").iterator():
            total += 1
            content = card.content or {}
            result = checker.check_card(content)
            if result == content.get("checks") and result["overall"] == card.answer_check:
                continue
            changed += 1
            self.stdout.write(f"#{card.pk} {card.title}: {card.answer_check} → {result['overall']}")
            if not dry_run:
                # update(): updated_at пен status-қа тиіспейміз
                Card.objects.filter(pk=card.pk).update(answer_check=result["overall"], content={**content, "checks": result})
        verb = "өзгерер еді" if dry_run else "жаңартылды"
        self.stdout.write(self.style.SUCCESS(f"Барлығы {total} карточка, {changed} карточканың белгісі {verb}."))
