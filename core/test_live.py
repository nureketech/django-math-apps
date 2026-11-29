"""Тірі викторина: ұпай, күйлер, дұрыс жауаптың жасырын қалуы, мұғалім мен оқушы беттері."""

import json
from datetime import timedelta

from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from . import live
from .models import Assignment, Attempt, Card
from .test_cards import taxi_card
from .tests import make_teacher


class PointsTests(TestCase):
    def test_fast_correct_answers_score_more(self):
        self.assertEqual(live.points_for(0), 1000)
        self.assertEqual(live.points_for(10), 750)
        self.assertEqual(live.points_for(20), 500)
        self.assertEqual(live.points_for(95), 500)
        self.assertEqual(live.points_for(-3), 1000)


class LiveQuizTests(TestCase):
    def setUp(self):
        cache.clear()
        self.teacher = make_teacher()
        self.client.force_login(self.teacher)
        self.card = taxi_card(self.teacher, status=Card.Status.APPROVED)
        self.a = Assignment.objects.create(card=self.card, teacher=self.teacher, class_label="8А", mode=Assignment.Mode.LIVE)

    # -------------------------------------------------- көмекшілер
    def control(self, action):
        self.a.refresh_from_db()
        body = {"action": action, "state": self.a.live_state, "index": self.a.live_index}
        response = self.client.post(reverse("live_control", args=[self.a.pk]), json.dumps(body), content_type="application/json")
        self.a.refresh_from_db()
        return response.json()

    def student(self, name):
        client = Client()
        client.post(reverse("student_page", args=[self.a.code]), {"student_name": name})
        return client

    def answer(self, client, q, choice):
        return client.post(reverse("student_live_answer", args=[self.a.code]), json.dumps({"q": q, "choice": choice}), content_type="application/json")

    def player(self, client):
        return client.get(reverse("student_live_state", args=[self.a.code])).json()

    # -------------------------------------------------- тесттер
    def test_share_form_offers_live_mode(self):
        response = self.client.post(reverse("card_share", args=[self.card.pk]), {"class_label": "8Ә", "mode": "live"})
        created = Assignment.objects.exclude(pk=self.a.pk).get()
        self.assertEqual(created.mode, Assignment.Mode.LIVE)
        self.assertRedirects(response, reverse("assignment_detail", args=[created.pk]))
        detail = self.client.get(reverse("assignment_detail", args=[created.pk]))
        self.assertContains(detail, reverse("live_host", args=[created.pk]))
        self.assertContains(self.client.get(reverse("card_share", args=[self.card.pk])), "Тірі викторина")

    def test_host_page_and_access(self):
        response = self.client.get(reverse("live_host", args=[self.a.pk]))
        self.assertContains(response, 'x-data="liveHost"')
        self.assertContains(response, self.a.code)
        self.assertContains(response, 'aria-label="QR"')
        other = Client()
        other.force_login(make_teacher("other@mail.kz", "Басқа мұғалім"))
        self.assertEqual(other.get(reverse("live_host", args=[self.a.pk])).status_code, 404)
        self.assertEqual(other.post(reverse("live_control", args=[self.a.pk]), "{}", content_type="application/json").status_code, 404)
        self.assertEqual(Client().get(reverse("student_live_state", args=[self.a.code])).status_code, 403)

    def test_full_game(self):
        aigerim, dana = self.student("Айгерім"), self.student("Дана")
        page = aigerim.get(reverse("student_page", args=[self.a.code]))
        self.assertContains(page, 'x-data="livePlayer"')
        self.assertEqual(self.player(aigerim)["state"], "lobby")
        lobby = self.control("noop")
        self.assertEqual((lobby["state"], lobby["players"]), ("lobby", 2))
        self.assertEqual(lobby["names"], ["Айгерім", "Дана"])

        # 1-сұрақ ашылды: дұрыс жауап ешкімге жіберілмейді
        state = self.control("start")
        self.assertEqual((state["state"], state["index"]), ("question", 0))
        self.assertNotIn("correct_index", state)
        player = self.player(aigerim)
        self.assertEqual(player["question"]["text"], "5 км жол қанша тұрады?")
        self.assertNotIn("correct_index", json.dumps(player))
        self.assertIsNone(player["choice"])

        # Айгерім 4 секундта дұрыс, Дана қате жауап берді
        Assignment.objects.filter(pk=self.a.pk).update(live_started_at=timezone.now() - timedelta(seconds=4))
        response = self.answer(aigerim, 0, 0)
        self.assertEqual(response.json(), {"recorded": True})  # дұрыс па — әзірге айтылмайды
        self.answer(aigerim, 0, 2)  # екінші жауап есептелмейді
        self.answer(dana, 0, 1)
        self.assertEqual(self.answer(dana, 1, 1).status_code, 409)  # әлі ашылмаған сұрақ
        self.assertEqual(self.control("noop")["answered"], 2)

        # Жауап ашылды: бағандар, дұрыс жауап, үздіктер
        state = self.control("reveal")
        self.assertEqual(state["counts"], [1, 1, 0, 0])
        self.assertEqual(state["correct_index"], 0)
        self.assertEqual([r["name"] for r in state["leaderboard"]], ["Айгерім", "Дана"])
        self.assertEqual(state["leaderboard"][0]["points"], 900)
        player = self.player(aigerim)
        self.assertEqual(player["result"], {"correct": True, "correct_index": 0, "explanation": "150*5+400 = 1150", "points": 900})
        self.assertEqual((player["points"], player["rank"], player["players"]), (900, 1, 2))
        self.assertFalse(self.player(dana)["result"]["correct"])
        self.assertEqual(self.player(dana)["rank"], 2)
        self.assertEqual(self.answer(dana, 0, 0).status_code, 409)  # сұрақ жабылды

        # Келесі сұрақ; ескірген бетпен екі рет басу сұрақты өткізіп жібермейді
        self.control("next")
        stale = self.client.post(reverse("live_control", args=[self.a.pk]), json.dumps({"action": "next", "state": "reveal", "index": 0}), content_type="application/json")
        self.assertEqual((stale.json()["state"], stale.json()["index"]), ("question", 1))

        # Аяқтау: тапсырулар аяқталды, оқушы нәтиже бетін көреді
        state = self.control("finish")
        self.assertEqual(state["state"], "finished")
        self.assertIn("average", state)
        self.assertEqual(Attempt.objects.filter(assignment=self.a, finished_at__isnull=True).count(), 0)
        result = aigerim.get(reverse("student_page", args=[self.a.code]))
        self.assertContains(result, "1-орын")
        self.assertContains(result, "900 ұпай")

        # Аяқталған викторинаға жаңа оқушы қосыла алмайды
        late = Client().get(reverse("student_page", args=[self.a.code]))
        self.assertContains(late, "Викторина аяқталды")

    def test_regular_answer_endpoint_is_closed_for_live(self):
        aigerim = self.student("Айгерім")
        self.control("start")
        response = aigerim.post(reverse("student_answer", args=[self.a.code]), json.dumps({"q": 0, "choice": 0}), content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("correct", response.json())

    def test_late_joiner_can_answer_current_question(self):
        self.student("Айгерім")
        self.control("start")
        self.control("reveal")
        self.control("next")
        late = self.student("Ерасыл")
        self.assertEqual(self.player(late)["index"], 1)
        self.assertEqual(self.answer(late, 1, 1).json(), {"recorded": True})
        attempt = Attempt.objects.get(student_name="Ерасыл")
        self.assertEqual(attempt.answers[:2], [None, 1])
        self.assertEqual(attempt.score, 1)
