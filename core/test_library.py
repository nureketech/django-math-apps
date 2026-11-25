"""5-кезең тесттері: жариялау, кітапхана, сүзгілер, іздеу, «Өзіме көшіру», шағым."""

import copy
import json

from django.test import TestCase
from django.urls import reverse

from .models import Card, Report
from .test_cards import taxi_card
from .tests import make_teacher


class PublishTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()
        self.client.force_login(self.teacher)
        self.card = taxi_card(self.teacher)

    def publish(self, **data):
        return self.client.post(reverse("card_publish", args=[self.card.pk]), data)

    def test_only_approved_card_with_rights_can_be_published(self):
        self.publish(rights="on")
        self.card.refresh_from_db()
        self.assertFalse(self.card.is_public)  # бекітілмеген

        self.card.status = Card.Status.APPROVED
        self.card.save()
        self.publish()
        self.card.refresh_from_db()
        self.assertFalse(self.card.is_public)  # «құқығым бар» белгісі жоқ

        response = self.client.post(reverse("card_publish", args=[self.card.pk]), {"rights": "on"}, follow=True)
        self.card.refresh_from_db()
        self.assertTrue(self.card.is_public and self.card.rights_confirmed)
        self.assertContains(response, "кітапханаға жарияланды")

        self.client.post(reverse("card_unpublish", args=[self.card.pk]))
        self.card.refresh_from_db()
        self.assertFalse(self.card.is_public)

    def test_other_teacher_cannot_publish(self):
        other = make_teacher("other@mail.kz", "Басқа")
        self.client.force_login(other)
        self.assertEqual(self.publish(rights="on").status_code, 404)
        self.assertEqual(self.client.post(reverse("card_unpublish", args=[self.card.pk])).status_code, 404)


class LibraryTests(TestCase):
    def setUp(self):
        self.author = make_teacher("author@mail.kz", "Автор Мұғалім")
        self.reader = make_teacher("reader@mail.kz", "Оқырман Мұғалім")
        self.public = taxi_card(self.author, status=Card.Status.APPROVED, is_public=True)
        self.geometry = taxi_card(
            self.author, status=Card.Status.APPROVED, is_public=True, title="Баспалдақ: Пифагор", topic="Пифагор теоремасы",
            section=Card.Section.GEOMETRY, source_text="5 м баспалдақ қабырғадан 3 м қашықтықта тұр.",
        )
        self.geometry.grade = 9
        self.geometry.language = Card.Language.RU
        self.geometry.save()
        self.private = taxi_card(self.author, status=Card.Status.APPROVED, title="Жеке карточка")
        self.draft_public = taxi_card(self.author, is_public=True, title="Бекітілмеген жария")
        self.client.force_login(self.reader)

    def titles(self, **params):
        response = self.client.get(reverse("library"), params)
        return [c.title for c in response.context["page"].object_list]

    def test_only_approved_public_cards_listed(self):
        titles = self.titles()
        self.assertIn(self.public.title, titles)
        self.assertIn("Баспалдақ: Пифагор", titles)
        self.assertNotIn("Жеке карточка", titles)
        self.assertNotIn("Бекітілмеген жария", titles)

    def test_filters_and_search(self):
        self.assertEqual(self.titles(grade=9), ["Баспалдақ: Пифагор"])
        self.assertEqual(self.titles(section="geometry"), ["Баспалдақ: Пифагор"])
        self.assertEqual(self.titles(language="ru"), ["Баспалдақ: Пифагор"])
        self.assertEqual(self.titles(topic="Пифагор теоремасы"), ["Баспалдақ: Пифагор"])
        # Іздеу кириллицада бас/кіші әріпті ажыратпайды
        self.assertEqual(self.titles(q="пифагор"), ["Баспалдақ: Пифагор"])
        self.assertEqual(self.titles(q="ТАКСИ"), [self.public.title])
        self.assertEqual(self.titles(q="жоқ сөз"), [])
        self.assertEqual(len(self.titles(grade="abc")), 2)  # жарамсыз сүзгі еленбейді

    def test_htmx_returns_partial(self):
        response = self.client.get(reverse("library"), {"q": "такси"}, HTTP_HX_REQUEST="true")
        self.assertNotContains(response, "<html")
        self.assertContains(response, self.public.title)

    def test_library_detail_visibility(self):
        self.assertEqual(self.client.get(reverse("library_detail", args=[self.public.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("library_detail", args=[self.private.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("library_detail", args=[self.draft_public.pk])).status_code, 404)
        page = self.client.get(reverse("library_detail", args=[self.public.pk]))
        self.assertContains(page, "Өзіме көшіру")
        self.assertContains(page, "Автор Мұғалім")
        self.assertNotContains(page, "Түзету")  # бөтен мұғалім өзгерте алмайды
        # Бөтен карточканың мұғалім беті мен өзгерту беттері — 404
        self.assertEqual(self.client.get(reverse("card_detail", args=[self.public.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("card_block_edit", args=[self.public.pk, "test"])).status_code, 404)

    def test_copy_is_independent(self):
        response = self.client.post(reverse("library_copy", args=[self.public.pk]))
        copy_card = Card.objects.get(author=self.reader)
        self.assertRedirects(response, reverse("card_detail", args=[copy_card.pk]))
        self.assertEqual(copy_card.status, Card.Status.DRAFT)
        self.assertFalse(copy_card.is_public)
        self.assertEqual(copy_card.copied_from, self.public)
        self.public.refresh_from_db()
        self.assertEqual(self.public.copies_count, 1)

        # Көшірмені өзгерту түпнұсқаға әсер етпейді
        data = copy.deepcopy(copy_card.content["understand"])
        data["final_answer"] = "Өзгертілген жауап 2200"
        self.client.post(reverse("card_block", args=[copy_card.pk, "understand"]), {"payload": json.dumps(data)})
        copy_card.refresh_from_db()
        self.public.refresh_from_db()
        self.assertEqual(copy_card.content["understand"]["final_answer"], "Өзгертілген жауап 2200")
        self.assertEqual(self.public.content["understand"]["final_answer"], "2200 теңге")
        self.assertEqual(self.public.author, self.author)

    def test_cannot_copy_private_or_own(self):
        self.assertEqual(self.client.post(reverse("library_copy", args=[self.private.pk])).status_code, 404)
        self.client.force_login(self.author)
        self.client.post(reverse("library_copy", args=[self.public.pk]))
        self.assertEqual(Card.objects.filter(copied_from=self.public).count(), 0)

    def test_report(self):
        url = reverse("library_report", args=[self.public.pk])
        self.client.post(url, {"reason": ""})
        self.assertFalse(Report.objects.exists())
        self.client.post(url, {"reason": "Жауабында қате бар"})
        self.client.post(url, {"reason": "Тағы бір рет"})
        report = Report.objects.get()
        self.assertEqual((report.card, report.reporter, report.resolved), (self.public, self.reader, False))
        self.assertContains(self.client.get(reverse("library_detail", args=[self.public.pk])), "Шағымыңыз қаралуда")

    def test_library_requires_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("library")).status_code, 302)
