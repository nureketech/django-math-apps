"""Басып шығаратын A4 парақ (/cards/<id>/print/)."""

from django.test import TestCase
from django.urls import reverse

from . import ai
from .models import Assignment, Card
from .test_cards import taxi_card
from .test_solid import pyramid_card
from .tests import make_teacher

STEP = "Тұрақты төлем 400 теңге, әр км 150 теңге."
QUESTION = "5 км жол қанша тұрады?"


class PrintSheetTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()
        self.client.force_login(self.teacher)
        self.card = taxi_card(self.teacher, status=Card.Status.APPROVED)
        self.url = reverse("card_print", args=[self.card.pk])

    def test_sheet_has_all_blocks_and_student_fields(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        for text in (self.card.title, "Аты-жөні:", "Есеп", "Түсін", STEP, "Неге?", "2200 теңге", "Көр", "Тексер", QUESTION, "1150 ₸"):
            self.assertContains(response, text)
        self.assertContains(response, 'x-data="functionGraph"')  # «Көр» сызбасы да парақта
        self.assertContains(response, "window.print()")
        self.assertNotContains(response, "Жауап кілті (мұғалімге) —")  # әдепкіде жауап кілті жоқ
        self.assertNotContains(response, "three.min.js")

    def test_answer_key_and_hidden_solution(self):
        response = self.client.get(self.url, {"answers": "1", "solution": "0"})
        self.assertContains(response, "Жауап кілті (мұғалімге) —")
        self.assertContains(response, "<b>A)</b> 1150 ₸", html=False)  # 1-сұрақтың дұрыс жауабы
        self.assertNotContains(response, STEP)  # шешім жасырылды, оның орнында бос жолдар
        self.assertContains(response, "Шешімді қадам-қадаммен жазыңыз")

    def test_qr_code_of_latest_open_assignment(self):
        self.assertNotContains(self.client.get(self.url), "<svg class=\"block h-full w-full\" role=\"img\" aria-label=\"QR\"")
        old = Assignment.objects.create(card=self.card, teacher=self.teacher, class_label="8А", is_open=False)
        new = Assignment.objects.create(card=self.card, teacher=self.teacher, class_label="8Ә")
        response = self.client.get(self.url)
        self.assertContains(response, 'aria-label="QR"')
        self.assertContains(response, f"<b>{new.code}</b>", html=False)
        self.assertContains(response, f"/s/{new.code}/")

        response = self.client.get(self.url, {"a": old.pk})
        self.assertContains(response, f"<b>{old.code}</b>", html=False)
        self.assertNotContains(self.client.get(self.url, {"a": "0"}), 'aria-label="QR"')

    def test_access_rules(self):
        other = make_teacher("other@mail.kz", "Басқа мұғалім")
        private = taxi_card(other)
        self.assertEqual(self.client.get(reverse("card_print", args=[private.pk])).status_code, 404)

        public = taxi_card(other, status=Card.Status.APPROVED, is_public=True, rights_confirmed=True)
        foreign = Assignment.objects.create(card=public, teacher=other, class_label="7А")
        response = self.client.get(reverse("card_print", args=[public.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, foreign.code)  # басқа мұғалімнің тапсырмасы көрсетілмейді

        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_3d_visual_is_printable(self):
        content = ai.card_content(ai.CardOut.model_validate(pyramid_card()))
        card = taxi_card(self.teacher, content=content)
        response = self.client.get(reverse("card_print", args=[card.pk]))
        self.assertContains(response, 'x-data="solid3d"')
        self.assertContains(response, "vendor/three/three.min.js")
        self.assertContains(response, "Карточка әлі бекітілмеген")

    def test_download_pdf_button(self):
        from django.contrib.staticfiles import finders

        response = self.client.get(self.url, {"answers": "1"})
        self.assertContains(response, "Жүктеу (PDF)")
        self.assertContains(response, "sheetPdf(")
        # Файл атауында «:» сияқты жарамсыз таңбалар болмайды
        self.assertEqual(response.context["pdf_filename"], "Такси тарифі сызықтық функция (жауап кілті).pdf")
        for lib in ("vendor/html-to-image/html-to-image.js", "vendor/jspdf/jspdf.umd.min.js"):
            self.assertContains(response, lib)
            self.assertTrue(finders.find(lib), lib)  # кітапханалар жергілікті, CDN жоқ
        # Кітапханалар бетпен бірге емес, тек батырма басылғанда жүктеледі
        self.assertNotContains(response, '<script defer src="/static/vendor/jspdf/')

    def test_print_buttons(self):
        self.assertContains(self.client.get(reverse("card_detail", args=[self.card.pk])), self.url)
        Card.objects.filter(pk=self.card.pk).update(is_public=True, rights_confirmed=True)
        self.assertContains(self.client.get(reverse("library_detail", args=[self.card.pk])), self.url)
