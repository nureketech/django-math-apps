"""4-кезең тесттері: сыныпқа беру, QR, оқушы беті, нәтижелер, CSV, rate limit."""

import json

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from .models import Assignment, Attempt, Card, Study, SurveyResponse
from .test_cards import taxi_card
from .tests import make_teacher


class ShareTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()
        self.client.force_login(self.teacher)
        self.card = taxi_card(self.teacher)

    def test_unapproved_card_cannot_be_shared(self):
        response = self.client.post(reverse("card_share", args=[self.card.pk]), {"class_label": "8А", "mode": "practice"})
        self.assertRedirects(response, reverse("card_detail", args=[self.card.pk]))
        self.assertFalse(Assignment.objects.exists())

    def test_share_creates_assignment_with_qr(self):
        self.card.status = Card.Status.APPROVED
        self.card.save()
        response = self.client.post(
            reverse("card_share", args=[self.card.pk]), {"class_label": "8 «А»", "mode": "practice", "survey_enabled": "on"}
        )
        assignment = Assignment.objects.get()
        self.assertRedirects(response, reverse("assignment_detail", args=[assignment.pk]))
        self.assertTrue(assignment.survey_enabled)
        page = self.client.get(reverse("assignment_detail", args=[assignment.pk]))
        self.assertContains(page, assignment.code)
        self.assertContains(page, "<svg")
        self.assertContains(page, f"/s/{assignment.code}")

    def test_localhost_qr_uses_wifi_address(self):
        from unittest import mock

        from . import views

        self.card.status = Card.Status.APPROVED
        self.card.save()
        a = Assignment.objects.create(card=self.card, teacher=self.teacher, class_label="8А")
        url = reverse("assignment_detail", args=[a.pk])
        with mock.patch.object(views, "lan_ip", return_value="192.168.2.107"):
            page = self.client.get(url, HTTP_HOST="127.0.0.1:8000")
        self.assertContains(page, f"http://192.168.2.107:8000/s/{a.code}/")
        self.assertContains(page, "Wi-Fi мекенжайымен жасалды")
        with mock.patch.object(views, "lan_ip", return_value=None):
            page = self.client.get(url, HTTP_HOST="localhost:8000")
        self.assertContains(page, f"http://localhost:8000/s/{a.code}/")
        self.assertContains(page, "Wi-Fi желісіне қосылмаған")
        with self.settings(ALLOWED_HOSTS=["tusinmat.example.org"]):
            page = self.client.get(url, HTTP_HOST="tusinmat.example.org")
        self.assertContains(page, f"http://tusinmat.example.org/s/{a.code}/")
        self.assertNotContains(page, "Wi-Fi")

    def test_toggle_open_close(self):
        self.card.status = Card.Status.APPROVED
        self.card.save()
        a = Assignment.objects.create(card=self.card, teacher=self.teacher, class_label="8А")
        self.client.post(reverse("assignment_toggle", args=[a.pk]))
        a.refresh_from_db()
        self.assertFalse(a.is_open)


class StudentFlowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.teacher = make_teacher()
        self.card = taxi_card(self.teacher, status=Card.Status.APPROVED)
        self.assignment = Assignment.objects.create(card=self.card, teacher=self.teacher, class_label="8А")
        self.url = reverse("student_page", args=[self.assignment.code])

    def join(self, name="Айбек"):
        return self.client.post(self.url, {"student_name": name})

    def answer(self, q, choice, code=None):
        return self.client.post(
            reverse("student_answer", args=[code or self.assignment.code]),
            json.dumps({"q": q, "choice": choice}),
            content_type="application/json",
        )

    def test_name_form_then_test_without_answers_in_html(self):
        page = self.client.get(self.url)
        self.assertContains(page, "Атыңыз немесе лақап атыңыз")
        self.assertRedirects(self.join(), self.url)
        attempt = Attempt.objects.get()
        self.assertEqual(attempt.student_name, "Айбек")
        self.assertEqual(attempt.answers, [None] * 6)

        page = self.client.get(self.url)
        html = page.content.decode()
        self.assertContains(page, "5 км жол қанша тұрады?")
        self.assertContains(page, "Келесі қадам")  # жаттығу режимінде карточка да көрінеді
        # Дұрыс жауаптар мен түсіндірмелер тест тапсырылмай тұрып жіберілмейді
        self.assertNotIn("correct_index", html)
        self.assertNotIn("150*5+400 = 1150", html)

    def test_code_is_case_insensitive_and_enter_page(self):
        self.assertEqual(self.client.get(reverse("student_page", args=[self.assignment.code.lower()])).status_code, 200)
        response = self.client.get(reverse("student_enter"), {"code": self.assignment.code.lower()})
        self.assertRedirects(response, self.url)
        self.assertContains(self.client.get(reverse("student_enter"), {"code": "ZZZZZZ"}), "табылмады")

    def test_answers_feedback_lock_and_finish(self):
        self.join()
        res = self.answer(0, 1).json()  # қате: 750 ₸
        self.assertEqual(res, {"correct": False, "correct_index": 0, "explanation": "150*5+400 = 1150"})
        # Қайта жауап беруге болмайды — бірінші жауап сақталады
        self.assertFalse(self.answer(0, 0).json()["correct"])
        self.assertTrue(self.answer(1, 1).json()["correct"])
        for q, choice in ((2, 2), (3, 3), (4, 0), (5, 2)):
            self.answer(q, choice)
        attempt = Attempt.objects.get()
        self.assertEqual(attempt.answers, [1, 1, 2, 3, 0, 2])
        self.assertEqual(attempt.score, 5)

        self.client.post(reverse("student_finish", args=[self.assignment.code]))
        attempt.refresh_from_db()
        self.assertTrue(attempt.is_finished)
        self.assertEqual((attempt.score, attempt.max_score, attempt.percent), (5, 6, 83))
        page = self.client.get(self.url)
        self.assertContains(page, "Керемет!")
        self.assertContains(page, "сіздің жауабыңыз")
        self.assertContains(page, "150*5+400 = 1150")  # тапсырғаннан кейін түсіндірме көрінеді
        self.assertContains(page, "Қайта тапсыру")

    def test_invalid_answers(self):
        self.assertEqual(self.answer(0, 0).status_code, 403)  # аты жазылмаған
        self.join()
        self.assertEqual(self.answer(10, 0).status_code, 400)
        self.assertEqual(self.answer(0, 7).status_code, 400)
        bad = self.client.post(
            reverse("student_answer", args=[self.assignment.code]), "not json", content_type="application/json"
        )
        self.assertEqual(bad.status_code, 400)

    def test_pre_mode_hides_answers(self):
        self.assignment.mode = Assignment.Mode.PRE
        self.assignment.save()
        self.join()
        page = self.client.get(self.url)
        self.assertNotContains(page, "Келесі қадам")  # алдын ала тестте карточка көрсетілмейді
        self.assertEqual(self.answer(0, 1).json(), {"recorded": True})
        self.client.post(reverse("student_finish", args=[self.assignment.code]))
        page = self.client.get(self.url)
        self.assertContains(page, "сабаққа дейінгі тест")
        self.assertNotContains(page, "150*5+400 = 1150")
        self.assertNotContains(page, "Қайта тапсыру")

    def test_unapproved_card_link_shows_not_ready(self):
        self.card.status = Card.Status.DRAFT
        self.card.save()
        page = self.client.get(self.url)
        self.assertContains(page, "Тапсырма әлі дайын емес")
        self.assertNotContains(page, "5 км жол")

    def test_closed_assignment(self):
        self.join()
        self.assignment.is_open = False
        self.assignment.save()
        self.assertContains(self.client.get(self.url), "Тапсырма жабық")
        self.assertEqual(self.answer(0, 0).status_code, 403)
        # Жаңа оқушы да кіре алмайды
        self.client.logout()
        self.client.cookies.clear()
        self.assertContains(self.join("Жаңа"), "Тапсырма жабық")
        self.assertEqual(Attempt.objects.count(), 1)

    def test_post_mode_uses_parallel_test(self):
        parallel = [dict(q, question=q["question"].replace("км", "километр")) for q in self.card.content["test"]]
        parallel[0] = {**parallel[0], "question": "7 км жол қанша тұрады?", "options": ["1450 ₸", "1050 ₸", "2800 ₸", "1500 ₸"]}
        study = Study.objects.create(teacher=self.teacher, title="Зерттеу", card=self.card, parallel_test=parallel)
        self.assignment.mode = Assignment.Mode.POST
        self.assignment.study = study
        self.assignment.save()
        self.join()
        page = self.client.get(self.url)
        self.assertContains(page, "7 км жол қанша тұрады?")
        self.assertNotContains(page, "5 км жол қанша тұрады?")

    def test_survey_saved_once(self):
        self.assignment.survey_enabled = True
        self.assignment.save()
        self.join()
        self.client.post(reverse("student_finish", args=[self.assignment.code]))
        self.assertContains(self.client.get(self.url), "Қысқа сауалнама")
        data = {"q1": 5, "q2": 4, "q3": 5, "q4": 3, "comment": "Ұнады"}
        self.client.post(reverse("student_survey", args=[self.assignment.code]), data)
        self.client.post(reverse("student_survey", args=[self.assignment.code]), data)
        response = SurveyResponse.objects.get()
        self.assertEqual((response.student_name, response.q1, response.q4), ("Айбек", 5, 3))
        self.assertContains(self.client.get(self.url), "рақмет")

    def test_restart_in_practice_mode(self):
        self.join()
        self.client.post(reverse("student_finish", args=[self.assignment.code]))
        self.client.post(reverse("student_restart", args=[self.assignment.code]))
        self.assertEqual(Attempt.objects.count(), 2)
        self.assertContains(self.client.get(self.url), "5 км жол қанша тұрады?")

    def test_rate_limit(self):
        self.join()
        statuses = [self.answer(0, 0).status_code for _ in range(65)]
        self.assertIn(429, statuses)


class ResultsTests(TestCase):
    def setUp(self):
        cache.clear()
        self.teacher = make_teacher()
        self.card = taxi_card(self.teacher, status=Card.Status.APPROVED)
        self.assignment = Assignment.objects.create(card=self.card, teacher=self.teacher, class_label="8А")
        Attempt.objects.create(assignment=self.assignment, student_name="Әлия", answers=[0, 1, 2, 3, 0, 2], max_score=6)
        Attempt.objects.create(assignment=self.assignment, student_name="Ұлан", answers=[1, 1, None, None, None, None], max_score=6)
        self.client.force_login(self.teacher)

    def test_results_json(self):
        data = self.client.get(reverse("assignment_results_json", args=[self.assignment.pk])).json()
        self.assertEqual(data["summary"]["joined"], 2)
        names = [s["name"] for s in data["students"]]
        self.assertEqual(names, ["Әлия", "Ұлан"])
        self.assertEqual(data["students"][0]["score"], 6)
        self.assertEqual(data["students"][1]["marks"][:2], [False, True])
        self.assertEqual(data["questions"][0]["percent"], 50)  # 1-сұрақ: 2 жауаптың 1-і дұрыс
        self.assertEqual(data["questions"][1]["percent"], 100)
        self.assertEqual(data["questions"][2]["answered"], 1)

    def test_new_student_appears_in_results(self):
        url = reverse("assignment_results_json", args=[self.assignment.pk])
        self.assertEqual(len(self.client.get(url).json()["students"]), 2)
        student = self.client_class()
        student.post(reverse("student_page", args=[self.assignment.code]), {"student_name": "Жаңа оқушы"})
        self.assertIn("Жаңа оқушы", [s["name"] for s in self.client.get(url).json()["students"]])

    def test_results_page_and_csv(self):
        page = self.client.get(reverse("assignment_results", args=[self.assignment.pk]))
        self.assertContains(page, "Әр 3 секунд сайын")
        # Кесте браузерде бастапқы JSON-нан сызылады
        self.assertEqual(page.context["data"]["students"][0]["name"], "Әлия")
        self.assertContains(page, 'id="initial-results"')
        response = self.client.get(reverse("assignment_results_csv", args=[self.assignment.pk]))
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        raw = response.content
        self.assertTrue(raw.startswith("﻿".encode("utf-8")))
        text = raw.decode("utf-8-sig")
        self.assertIn("Оқушы;Балл;Ең жоғары балл", text)
        self.assertIn("Әлия;6;6;100", text)
        self.assertIn("Ұлан;1;6;17", text)

    def test_other_teacher_cannot_see_results(self):
        other = make_teacher("other@mail.kz", "Басқа")
        self.client.force_login(other)
        for name in ("assignment_detail", "assignment_results", "assignment_results_json", "assignment_results_csv"):
            self.assertEqual(self.client.get(reverse(name, args=[self.assignment.pk])).status_code, 404, name)
        self.assertEqual(self.client.post(reverse("assignment_toggle", args=[self.assignment.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("card_share", args=[self.card.pk])).status_code, 404)
        self.assignment.refresh_from_db()
        self.assertTrue(self.assignment.is_open)


class ClientIpTests(TestCase):
    """Прокси тақырыптарына тек BEHIND_PROXY=True болса сенеміз (әйтпесе шектеуді айналып өтуге болады)."""

    def test_proxy_headers_only_behind_proxy(self):
        from django.test import RequestFactory, override_settings

        from .views import client_ip

        request = RequestFactory().get("/", HTTP_X_REAL_IP="203.0.113.7", REMOTE_ADDR="127.0.0.1")
        with override_settings(BEHIND_PROXY=False):
            self.assertEqual(client_ip(request), "127.0.0.1")
        with override_settings(BEHIND_PROXY=True):
            self.assertEqual(client_ip(request), "203.0.113.7")
