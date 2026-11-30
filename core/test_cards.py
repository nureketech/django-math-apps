"""3-кезең тесттері: карточка беті, блокты түзету және қайта жасау, бекіту, қолжетімділік."""

import copy
import json
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse

from . import ai, views
from .models import Card, GenerationLog
from .test_ai import TAXI_CARD, FakeClient, fake_response
from .tests import make_card, make_teacher


def taxi_card(author, **kwargs):
    fields = {
        "title": TAXI_CARD["title"],
        "grade": 8,
        "topic": TAXI_CARD["topic"],
        "source_text": "Таксиге отыру 400 теңге, әр км 150 теңге. 12 км қанша тұрады?",
        "content": ai.card_content(ai.CardOut.model_validate(TAXI_CARD)),
        **kwargs,
    }
    card = Card(author=author, **fields)
    views.apply_check(card)
    card.save()
    return card


@override_settings(AI_PROVIDER="anthropic", ANTHROPIC_API_KEY="test-key")
class CardPageTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()
        self.client.force_login(self.teacher)
        self.card = taxi_card(self.teacher)

    def post_block(self, block, data, card=None):
        card = card or self.card
        return self.client.post(
            reverse("card_block", args=[card.pk, block]),
            {"payload": json.dumps(data, ensure_ascii=False)},
            HTTP_HX_REQUEST="true",
        )

    def test_card_page_has_tabs_steps_and_graph(self):
        response = self.client.get(reverse("card_detail", args=[self.card.pk]))
        self.assertContains(response, 'role="tablist"')
        self.assertContains(response, "Келесі қадам")
        self.assertContains(response, "Бәрін көрсету")
        self.assertContains(response, 'x-data="steps(3)"')
        # График: y = 150x + 400, (12; 2200) нүктесі және жүгірткі
        self.assertContains(response, 'x-data="functionGraph"')
        self.assertContains(response, "150*x+400")
        self.assertContains(response, '"x": 12')
        self.assertContains(response, 'type="range"')
        self.assertContains(response, "Проектор режимі")
        self.assertContains(response, "мұғалім әлі бекітпеді")

    def test_edit_form_contains_current_block(self):
        response = self.client.get(reverse("card_block_edit", args=[self.card.pk, "understand"]))
        self.assertContains(response, 'x-data="blockEditor"')
        self.assertContains(response, "150*12+400")  # json_script ішінде (қазақ әріптері \\uXXXX түрінде)
        self.assertContains(response, "Сақтау")

    def test_saving_wrong_answer_marks_mismatch(self):
        data = copy.deepcopy(self.card.content["understand"])
        data["final_answer"] = "2600 теңге"
        response = self.post_block("understand", data)
        self.card.refresh_from_db()
        self.assertEqual(self.card.content["understand"]["final_answer"], "2600 теңге")
        self.assertEqual(self.card.answer_check, Card.AnswerCheck.MISMATCH)
        self.assertContains(response, "сәйкес емес")
        self.assertContains(response, 'hx-swap-oob="true"')  # статус белгісі де жаңарады
        self.assertIn("toast", response["HX-Trigger"])

        # Қайта дұрыстаса — «✓ тексерілді»
        data["final_answer"] = "2 200 ₸"
        self.post_block("understand", data)
        self.card.refresh_from_db()
        self.assertEqual(self.card.answer_check, Card.AnswerCheck.OK)

    def test_invalid_edit_shows_kazakh_errors_and_keeps_data(self):
        data = {"steps": [], "final_answer": "", "check": {"expression": "1+1", "expected": "екі"}, "common_mistakes": []}
        response = self.post_block("understand", data)
        self.assertContains(response, "Кемінде бір шешім қадамы керек")
        self.assertContains(response, "Соңғы жауапты жазыңыз")
        self.assertContains(response, "сан болуы керек")
        self.assertContains(response, 'x-data="blockEditor"')
        self.card.refresh_from_db()
        self.assertEqual(self.card.content["understand"]["final_answer"], "2200 теңге")

    def test_edit_see_and_test_blocks(self):
        see = copy.deepcopy(self.card.content["see"])
        see["visual"]["caption"] = "Жаңа жазу"
        see["visual"]["data"]["points"].append({"x": 5, "y": 1150, "label": "5 км"})
        self.post_block("see", see)
        self.card.refresh_from_db()
        self.assertEqual(self.card.content["see"]["visual"]["caption"], "Жаңа жазу")
        self.assertEqual(len(self.card.content["see"]["visual"]["data"]["points"]), 2)

        bad_see = copy.deepcopy(see)
        bad_see["visual"] = {"type": "geometry", "caption": "x", "data": "__invalid__"}
        self.assertContains(self.post_block("see", bad_see), "JSON")

        test = copy.deepcopy(self.card.content["test"])
        test[0]["options"][1] = test[0]["options"][0]
        self.assertContains(self.post_block("test", test), "қайталанбауы керек")

        test = copy.deepcopy(self.card.content["test"])[:5]
        test[0]["check"] = {"expression": "", "expected": ""}
        self.post_block("test", test)
        self.card.refresh_from_db()
        self.assertEqual(len(self.card.content["test"]), 5)
        self.assertIsNone(self.card.content["test"][0]["check"])

    def test_approve_then_edit_returns_to_draft(self):
        response = self.client.post(reverse("card_approve", args=[self.card.pk]), follow=True)
        self.card.refresh_from_db()
        self.assertEqual(self.card.status, Card.Status.APPROVED)
        self.assertContains(response, "Карточка бекітілді")
        self.assertContains(response, "мұғалім тексерді: Айгерім Сәрсенова")

        data = copy.deepcopy(self.card.content["understand"])
        data["steps"][0]["why"] = "Түзетілген түсіндірме"
        response = self.post_block("understand", data)
        self.card.refresh_from_db()
        self.assertEqual(self.card.status, Card.Status.DRAFT)
        self.assertIn("\\u049b\\u0430\\u0439\\u0442\\u0430", response["HX-Trigger"])  # «қайта бекітіңіз»

    def test_regenerate_block_with_ai(self):
        new_see = copy.deepcopy(TAXI_CARD["see"])
        new_see["life_examples"] = [
            {
                "title": "Автобус",
                "text": "Жол ақысы тұрақты.",
                "scene": {"backdrop": "street", "items": [{"emoji": "🚌", "label": "", "x": 50, "y": 20, "size": "l"}], "lines": [], "right_angle": -1},
                "fact": "",
            }
        ]
        client = FakeClient(fake_response({"see": new_see}))
        with mock.patch.object(ai, "_client", return_value=client):
            response = self.client.post(
                reverse("card_block_regenerate", args=[self.card.pk, "see"]), {"instruction": "Басқа мысал"}
            )
        self.card.refresh_from_db()
        self.assertEqual(self.card.content["see"]["life_examples"][0]["title"], "Автобус")
        self.assertContains(response, "Автобус")
        self.assertIn("Басқа мысал", client.calls[0]["messages"][0]["content"])
        self.assertEqual(GenerationLog.objects.get().kind, GenerationLog.Kind.BLOCK)
        # Түсін блогы өзгермеді
        self.assertEqual(self.card.content["understand"]["final_answer"], "2200 теңге")

    def test_regenerate_error_keeps_block(self):
        client = FakeClient(fake_response("{bad"), fake_response("{bad"))
        with mock.patch.object(ai, "_client", return_value=client):
            response = self.client.post(reverse("card_block_regenerate", args=[self.card.pk, "test"]))
        self.assertEqual(response.status_code, 200)
        self.assertIn('"level": "error"', response["HX-Trigger"])
        self.card.refresh_from_db()
        self.assertEqual(len(self.card.content["test"]), 6)

    def test_delete(self):
        response = self.client.post(reverse("card_delete", args=[self.card.pk]))
        self.assertRedirects(response, reverse("dashboard"))
        self.assertFalse(Card.objects.exists())

    def test_unknown_block_is_404(self):
        self.assertEqual(self.client.get(reverse("card_block", args=[self.card.pk, "secret"])).status_code, 404)


class CardAccessTests(TestCase):
    """Бір мұғалім басқа мұғалімнің карточкасын көре де, өзгерте де алмайды."""

    def test_other_teacher_gets_404_everywhere(self):
        owner = make_teacher("owner@mail.kz", "Иесі")
        card = taxi_card(owner)
        intruder = make_teacher("intruder@mail.kz", "Бөтен")
        self.client.force_login(intruder)
        payload = {"payload": json.dumps(card.content["understand"])}
        requests = [
            ("get", reverse("card_detail", args=[card.pk]), {}),
            ("get", reverse("card_block", args=[card.pk, "understand"]), {}),
            ("get", reverse("card_block_edit", args=[card.pk, "understand"]), {}),
            ("post", reverse("card_block", args=[card.pk, "understand"]), payload),
            ("post", reverse("card_block_regenerate", args=[card.pk, "see"]), {}),
            ("post", reverse("card_approve", args=[card.pk]), {}),
            ("post", reverse("card_delete", args=[card.pk]), {}),
        ]
        for method, url, data in requests:
            response = getattr(self.client, method)(url, data)
            self.assertEqual(response.status_code, 404, url)
        card.refresh_from_db()
        self.assertEqual(card.status, Card.Status.DRAFT)
        self.assertTrue(Card.objects.filter(pk=card.pk).exists())

    def test_anonymous_redirected_to_login(self):
        card = make_card(make_teacher())
        response = self.client.get(reverse("card_detail", args=[card.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])
