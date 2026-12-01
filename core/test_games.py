"""Сыныптағы ойындар: сұрақтар банкі (ЖИ), ойын түрін таңдау беті, арқан тартыс / топтық жарыс / спиннер беттері."""

import json
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse

from . import ai, games
from .models import GenerationLog
from .test_ai import FakeClient, fake_response
from .test_cards import taxi_card
from .tests import make_teacher


def bank_payload(wrong_answer=False):
    """ЖИ қайтаратын банк: 6 санат × 3 сұрақ, дұрыс жауабы әрқашан бірінші нұсқа."""
    categories = []
    for c in range(6):
        questions = []
        for v in range(3):
            km = 2 + c + v
            answer = 400 + 150 * km
            questions.append(
                {
                    "question": f"Такси: $400 + 150 \\cdot {km}$ теңге. Жол ақысы қанша?",
                    "options": [f"{answer + (50 if wrong_answer and c == 0 and v == 0 else 0)} ₸", f"{answer + 150} ₸", f"{150 * km} ₸"],
                    "correct_index": 0,
                    "explanation": f"400 + 150·{km} = {answer}",
                    "check": {"expression": f"400+150*{km}", "expected": answer},
                }
            )
        categories.append({"name": f"Санат {c + 1}", "icon": "🚕", "questions": questions})
    return {"categories": categories}


class BankTests(TestCase):
    def test_clean_bank_shuffles_but_keeps_the_right_answer(self):
        raw = bank_payload()
        bank, errors = games.clean_bank(raw, shuffle=True)
        self.assertEqual(errors, [])
        self.assertEqual(games.question_count(bank), 18)
        positions = set()
        for cat_raw, cat in zip(raw["categories"], bank["categories"]):
            for q_raw, q in zip(cat_raw["questions"], cat["questions"]):
                self.assertEqual(q["options"][q["correct_index"]], q_raw["options"][0])
                self.assertEqual(sorted(q["options"]), sorted(q_raw["options"]))
                positions.add(q["correct_index"])
        self.assertGreater(len(positions), 1)  # 18 сұрақтың бәрінде дұрыс жауап бір орында тұрмайды
        self.assertEqual(games.numeric_problems(bank), [])

    def test_teacher_mistakes_are_reported(self):
        raw = bank_payload()
        first = raw["categories"][0]["questions"][0]
        first["options"] = ["1", "1", ""]
        first["correct_index"] = 7
        raw["categories"][1]["questions"][0]["question"] = ""
        _bank, errors = games.clean_bank(raw)
        text = " ".join(errors)
        self.assertIn("1-санаттың 1-сұрағы", text)
        self.assertIn("нұсқаның бәрін", text)
        self.assertIn("дұрыс жауапты", text)
        self.assertIn("2-санаттың 1-сұрағы: мәтіні бос", text)
        self.assertEqual(games.clean_bank({"categories": []}), (None, ["Кемінде бір санат пен сұрақ керек."]))

    def test_wrong_numbers_go_back_to_ai(self):
        problems = games.numeric_problems(bank_payload(wrong_answer=True))
        self.assertEqual(len(problems), 1)
        self.assertIn("1-санаттың 1-сұрағы", problems[0])

    def test_teams_follow_the_game_rules(self):
        self.assertEqual(len(games.teams_for("tug", 4, [])), 2)  # арқан тартыс — тек 2 топ
        race = games.teams_for("race", 9, ["Алғыр", "", "<b>Ұшқыр</b>"])
        self.assertEqual([t["name"] for t in race], ["Алғыр", "Барыстар", "<b>Ұшқыр</b>", "Сұңқарлар"])
        self.assertEqual(race[0]["style"]["solid"], "bg-sky-500")
        self.assertEqual(games.teams_for("spinner", 1, ["Қырандар"])[0]["name"], "Бүкіл сынып")
        self.assertEqual(games.teams_for("spinner", "x", [])[0]["name"], "Қырандар")
        self.assertEqual([t["color"] for t in games.teams_for("tug", 2, [])], ["sky", "rose"])


class PageTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()
        self.client.force_login(self.teacher)
        self.card = taxi_card(self.teacher)

    def with_bank(self):
        bank, _ = games.clean_bank(bank_payload())
        self.card.content = {**self.card.content, "game": bank}
        self.card.save()
        return bank

    def test_card_page_links_to_games(self):
        response = self.client.get(reverse("card_detail", args=[self.card.pk]))
        self.assertContains(response, reverse("card_games", args=[self.card.pk]))

    def test_empty_games_page_offers_generation(self):
        response = self.client.get(reverse("card_games", args=[self.card.pk]))
        self.assertContains(response, "Ойын сұрақтарын жасау")
        self.assertContains(response, reverse("card_games_generate", args=[self.card.pk]))
        play = self.client.get(reverse("card_game_play", args=[self.card.pk, "race"]))
        self.assertRedirects(play, reverse("card_games", args=[self.card.pk]))

    def test_games_page_with_bank(self):
        self.with_bank()
        response = self.client.get(reverse("card_games", args=[self.card.pk]))
        for text in ("Арқан тартыс", "Топтық жарыс", "Спиннер", "Санат 6", "(18)", "1 — бүкіл сынып"):
            self.assertContains(response, text)

    def test_every_game_opens(self):
        self.with_bank()
        for kind, component, teams in (("tug", "gameTug", 2), ("race", "gameRace", 3), ("spinner", "gameSpinner", 1)):
            url = reverse("card_game_play", args=[self.card.pk, kind])
            response = self.client.get(url, {"teams": teams, "name": ["Алғыр"]})
            self.assertEqual(response.status_code, 200, kind)
            self.assertContains(response, f'x-data="{component}"')
            self.assertContains(response, "core/games.js")
            config = json.loads(response.content.decode().split('id="game-config" type="application/json">')[1].split("</script>")[0])
            self.assertEqual(config["kind"], kind)
            self.assertEqual(len(config["teams"]), teams)
            self.assertEqual(config["teams"][0]["name"], "Алғыр")
            self.assertEqual(len(config["bank"]["categories"]), 6)
        self.assertEqual(self.client.get(reverse("card_game_play", args=[self.card.pk, "chess"])).status_code, 404)

    def test_other_teachers_cannot_open_games(self):
        self.with_bank()
        other = make_teacher(email="other@mail.kz")
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("card_games", args=[self.card.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("card_game_play", args=[self.card.pk, "tug"])).status_code, 404)
        self.assertEqual(self.client.post(reverse("card_games_generate", args=[self.card.pk])).status_code, 404)

    def test_teacher_edits_questions(self):
        bank = self.with_bank()
        bank["categories"][0]["questions"][0]["question"] = "Жаңа сұрақ: $2 + 2$?"
        bank["categories"][0]["questions"][0]["options"] = ["4", "5", "22"]
        bank["categories"][0]["questions"][0]["correct_index"] = 0
        url = reverse("card_games_save", args=[self.card.pk])
        response = self.client.post(url, {"payload": json.dumps(bank)})
        self.assertRedirects(response, reverse("card_games", args=[self.card.pk]))
        self.card.refresh_from_db()
        self.assertEqual(self.card.content["game"]["categories"][0]["questions"][0]["question"], "Жаңа сұрақ: $2 + 2$?")
        self.assertEqual(self.card.status, "draft")  # ойын сұрақтарын өзгерту карточканың күйіне әсер етпейді

        bank["categories"][0]["questions"][0]["options"] = ["4", "4", "4"]
        response = self.client.post(url, {"payload": json.dumps(bank)})
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "қайталанбауы керек", status_code=400)
        self.card.refresh_from_db()
        self.assertEqual(self.card.content["game"]["categories"][0]["questions"][0]["options"], ["4", "5", "22"])

    @override_settings(AI_PROVIDER="anthropic", ANTHROPIC_API_KEY="test-key", DAILY_GENERATION_LIMIT=30)
    def test_ai_generates_the_bank(self):
        client = FakeClient(fake_response(bank_payload(wrong_answer=True)), fake_response(bank_payload()))
        with mock.patch.object(ai, "_client", return_value=client):
            response = self.client.post(reverse("card_games_generate", args=[self.card.pk]))
        self.assertRedirects(response, reverse("card_games", args=[self.card.pk]))
        self.assertEqual(len(client.calls), 2)  # сандық қате → бір рет қайта сұралды
        prompt = client.calls[0]["messages"][0]["content"]
        prompt = prompt if isinstance(prompt, str) else json.dumps(prompt, ensure_ascii=False)
        self.assertIn(self.card.topic, prompt)
        self.assertIn("y = kx + b", prompt)  # карточканың формуласы
        self.assertIn("параллель", client.calls[0]["system"] + prompt)
        self.card.refresh_from_db()
        self.assertEqual(games.question_count(self.card.content["game"]), 18)
        self.assertTrue(GenerationLog.objects.filter(card=self.card, kind=GenerationLog.Kind.GAME, ok=True).exists())

    @override_settings(AI_PROVIDER="anthropic", ANTHROPIC_API_KEY="test-key", DAILY_GENERATION_LIMIT=30)
    def test_ai_failure_keeps_old_bank(self):
        bank = self.with_bank()
        client = FakeClient(fake_response("{not json"), fake_response("{still not json"))
        with mock.patch.object(ai, "_client", return_value=client):
            response = self.client.post(reverse("card_games_generate", args=[self.card.pk]), follow=True)
        self.assertContains(response, "ЖИ жауабы талапқа сай болмады")
        self.card.refresh_from_db()
        self.assertEqual(self.card.content["game"], bank)
