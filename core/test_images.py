"""Есептің суреті: тексеру және кішірейту, ЖИ-ге жіберу, карточка мен оқушы бетінде көрсету."""

import base64
import shutil
import tempfile
from io import BytesIO
from pathlib import Path
from unittest import mock, skipUnless

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from . import ai, images
from .models import Assignment, Card
from .test_ai import TAXI_CARD, FakeClient, FakeOpenAIClient, fake_response, openai_response
from .test_cards import taxi_card
from .tests import make_teacher

PROBLEM = "Таксиге отыру 400 теңге, әр км 150 теңге. 12 км жол қанша тұрады?"


def png_bytes(size=(800, 600), mode="RGBA", color=(30, 120, 220, 255)):
    buffer = BytesIO()
    Image.new(mode, size, color).save(buffer, "PNG")
    return buffer.getvalue()


def upload(name="esep.png", data=None, content_type="image/png"):
    return SimpleUploadedFile(name, png_bytes() if data is None else data, content_type=content_type)


class MediaMixin:
    """Әр тест уақытша MEDIA_ROOT-қа жазады, соңында өшіріледі."""

    def setUp(self):
        super().setUp()
        self.media = tempfile.mkdtemp(prefix="tusinmat-media-")
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)

    def media_files(self):
        return sorted(p.name for p in Path(self.media).rglob("*") if p.is_file())


# ---------------------------------------------------------------- images.prepare


class PrepareImageTests(TestCase):
    def test_png_with_alpha_becomes_small_jpeg(self):
        result = images.prepare(upload(data=png_bytes(size=(3200, 1000))))
        self.assertTrue(result.name.endswith(".jpg"))
        self.assertNotIn("esep", result.name)  # түпнұсқа атауы сақталмайды
        image = Image.open(BytesIO(result.read()))
        self.assertEqual(image.format, "JPEG")
        self.assertEqual(image.mode, "RGB")
        self.assertEqual(image.size, (1600, 500))

    def test_exif_is_removed(self):
        buffer = BytesIO()
        exif = Image.Exif()
        exif[0x010F] = "PhoneMaker"  # Make
        Image.new("RGB", (400, 300), "white").save(buffer, "JPEG", exif=exif)
        result = images.prepare(upload("photo.jpg", buffer.getvalue(), "image/jpeg"))
        self.assertEqual(dict(Image.open(BytesIO(result.read())).getexif()), {})

    def test_not_an_image(self):
        with self.assertRaisesMessage(images.ImageError, "сурет емес"):
            images.prepare(upload("virus.png", b"MZ\x90\x00 not an image"))

    @override_settings(CARD_IMAGE_MAX_MB=0)
    def test_too_big(self):
        with self.assertRaisesMessage(images.ImageError, "тым үлкен"):
            images.prepare(upload())


# ---------------------------------------------------------------- ЖИ-ге жіберу


@override_settings(AI_PROVIDER="anthropic", ANTHROPIC_API_KEY="test-key", DAILY_GENERATION_LIMIT=30)
class AIImageTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.teacher = make_teacher()
        self.jpeg = images.prepare(upload()).read()

    def generate(self, client, **kwargs):
        params = {"teacher": self.teacher, "source_text": "", "grade": 8, "language": "kk", "n_questions": 6,
                  "difficulty": "medium", "image": self.jpeg, **kwargs}
        with mock.patch.object(ai, "_client", return_value=client):
            return ai.generate_card(**params)

    def test_claude_gets_image_block_and_returns_problem(self):
        client = FakeClient(fake_response({**TAXI_CARD, "problem": PROBLEM}))
        card, _log = self.generate(client)
        self.assertEqual(card.problem, PROBLEM)
        content = client.calls[0]["messages"][0]["content"]
        self.assertEqual(content[0]["type"], "image")
        self.assertEqual(content[0]["source"]["media_type"], "image/jpeg")
        self.assertEqual(base64.b64decode(content[0]["source"]["data"]), self.jpeg)
        self.assertIn("суреті қоса берілді", content[1]["text"])
        self.assertIn(ai.NO_TEXT, content[1]["text"])
        self.assertIn("problem", client.calls[0]["output_config"]["format"]["schema"]["properties"])

    @override_settings(AI_PROVIDER="openai", OPENAI_API_KEY="test-openai-key", OPENAI_MODEL="gpt-5-mini")
    def test_openai_gets_data_url(self):
        client = FakeOpenAIClient(openai_response({**TAXI_CARD, "problem": PROBLEM}))
        self.generate(client, source_text="№3 есеп")
        content = client.calls[0]["messages"][1]["content"]
        self.assertEqual(content[0]["type"], "text")
        self.assertIn("№3 есеп", content[0]["text"])
        self.assertTrue(content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))
        schema = client.calls[0]["response_format"]["json_schema"]["schema"]
        self.assertIn("problem", schema["required"])

    def test_text_only_request_has_no_image_and_no_problem_field(self):
        client = FakeClient(fake_response(TAXI_CARD))
        self.generate(client, source_text=PROBLEM, image=None)
        self.assertIsInstance(client.calls[0]["messages"][0]["content"], str)
        self.assertNotIn("problem", client.calls[0]["output_config"]["format"]["schema"]["properties"])

    def test_regenerate_block_sends_card_image(self):
        card = taxi_card(self.teacher)
        card.image.save("x.jpg", images.prepare(upload()), save=True)
        client = FakeClient(fake_response({"understand": TAXI_CARD["understand"]}))
        with mock.patch.object(ai, "_client", return_value=client):
            ai.regenerate_block(teacher=self.teacher, card=card, block="understand")
        content = client.calls[0]["messages"][0]["content"]
        self.assertEqual(content[0]["type"], "image")
        self.assertIn("суреті қоса берілді", content[1]["text"])


# ---------------------------------------------------------------- Беттер


@override_settings(AI_PROVIDER="anthropic", ANTHROPIC_API_KEY="test-key")
class CardImagePagesTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.teacher = make_teacher()
        self.client.force_login(self.teacher)

    def post_new(self, ai_client, **overrides):
        data = {"source_text": "", "grade": 8, "language": "kk", "n_questions": 6, "difficulty": "medium",
                "source_ref": "", "image": upload()}
        data.update(overrides)
        with mock.patch.object(ai, "_client", return_value=ai_client):
            return self.client.post(reverse("card_new"), data, follow=True)

    def test_new_card_page_has_image_picker(self):
        response = self.client.get(reverse("card_new"))
        self.assertContains(response, 'enctype="multipart/form-data"')
        self.assertContains(response, 'name="image"')
        self.assertContains(response, "imagePicker(10)")

    def test_card_from_image_only(self):
        response = self.post_new(FakeClient(fake_response({**TAXI_CARD, "problem": PROBLEM})))
        card = Card.objects.get()
        self.assertRedirects(response, reverse("card_detail", args=[card.pk]))
        self.assertEqual(card.source_text, PROBLEM)  # шарт суреттен оқылды
        self.assertTrue(card.image.name.startswith("cards/") and card.image.name.endswith(".jpg"))
        self.assertEqual(len(self.media_files()), 1)
        self.assertContains(response, card.image.url)
        self.assertContains(response, "Есептің суреті")

    def test_text_or_image_is_required(self):
        response = self.post_new(FakeClient(), image="")
        self.assertContains(response, "Есепті жазыңыз немесе суретін жүктеңіз")
        self.assertEqual(Card.objects.count(), 0)

    def test_invalid_image_is_rejected_before_ai(self):
        ai_client = FakeClient()
        response = self.post_new(ai_client, source_text=PROBLEM, image=upload("esep.png", b"not an image"))
        self.assertContains(response, "сурет емес")
        self.assertEqual(ai_client.calls, [])
        self.assertEqual(Card.objects.count(), 0)

    def test_failed_generation_saves_nothing(self):
        self.post_new(FakeClient(fake_response("{bad"), fake_response("{bad")))
        self.assertEqual(Card.objects.count(), 0)
        self.assertEqual(self.media_files(), [])

    def test_add_replace_remove_image(self):
        card = taxi_card(self.teacher, status=Card.Status.APPROVED)
        url = reverse("card_image", args=[card.pk])

        self.client.post(url, {"image": upload()})
        card.refresh_from_db()
        first = card.image.name
        self.assertTrue(first)
        self.assertEqual(card.status, Card.Status.DRAFT)  # өзгерген карточка қайта бекітіледі

        self.client.post(url, {"image": upload("new.png", png_bytes(color=(200, 0, 0, 255)))})
        card.refresh_from_db()
        self.assertNotEqual(card.image.name, first)
        self.assertEqual(len(self.media_files()), 1)  # ескі файл өшірілді

        response = self.client.post(url, {"image": upload("bad.png", b"xx")}, follow=True)
        self.assertContains(response, "сурет емес")

        self.client.post(url, {"action": "remove"})
        card.refresh_from_db()
        self.assertFalse(card.image)
        self.assertEqual(self.media_files(), [])

    def test_other_teacher_cannot_change_image(self):
        other = make_teacher("other@mail.kz", "Басқа мұғалім")
        card = taxi_card(other)
        response = self.client.post(reverse("card_image", args=[card.pk]), {"image": upload()})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.media_files(), [])

    def test_delete_card_removes_file(self):
        card = taxi_card(self.teacher)
        card.image.save("x.jpg", images.prepare(upload()), save=True)
        self.client.post(reverse("card_delete", args=[card.pk]))
        self.assertEqual(self.media_files(), [])

    def test_library_copy_gets_own_image_file(self):
        author = make_teacher("author@mail.kz", "Автор Мұғалім")
        original = taxi_card(author, status=Card.Status.APPROVED, is_public=True, rights_confirmed=True)
        original.image.save("x.jpg", images.prepare(upload()), save=True)
        response = self.client.get(reverse("library_detail", args=[original.pk]))
        self.assertContains(response, original.image.url)

        self.client.post(reverse("library_copy", args=[original.pk]))
        copy = Card.objects.get(author=self.teacher)
        self.assertTrue(copy.image)
        self.assertNotEqual(copy.image.name, original.image.name)
        self.assertEqual(len(self.media_files()), 2)

        self.client.force_login(author)
        self.client.post(reverse("card_delete", args=[original.pk]))
        self.assertEqual(self.media_files(), [Path(copy.image.name).name])

    def test_student_sees_image_in_understand_block(self):
        card = taxi_card(self.teacher, status=Card.Status.APPROVED)
        card.image.save("x.jpg", images.prepare(upload()), save=True)
        assignment = Assignment.objects.create(card=card, teacher=self.teacher, class_label="8А")
        self.client.logout()
        self.client.post(reverse("student_page", args=[assignment.code]), {"student_name": "Айгерім"})
        response = self.client.get(reverse("student_page", args=[assignment.code]))
        self.assertContains(response, card.image.url)

    @skipUnless(settings.SERVE_MEDIA, "/media/ тек SERVE_MEDIA=True болса Django арқылы беріледі")
    def test_media_is_served_in_debug(self):
        card = taxi_card(self.teacher)
        card.image.save("x.jpg", images.prepare(upload()), save=True)
        response = self.client.get(card.image.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content)[:2], b"\xff\xd8")  # JPEG
