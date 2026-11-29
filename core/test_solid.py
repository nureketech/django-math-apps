"""3D модель (solid_3d): схема, төбе аттары, тексеру, ЖИ ережелері, беттерде көрсету."""

import copy
import json
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse
from pydantic import TypeAdapter

from . import ai, forms
from .models import Assignment, Card
from .test_ai import TAXI_CARD, FakeClient, FakeOpenAIClient, fake_response, openai_response
from .test_cards import taxi_card
from .tests import make_teacher


def solid(shape, **kw):
    data = {"shape": shape, "base_sides": 4, "a": 0, "b": 0, "height": 0, "radius": 0, "top": 0,
            "points": [], "segments": [], "sections": []}
    data.update(kw)
    return data


PYRAMID = solid(
    "pyramid", a=6, b=6, height=4,
    points=[{"name": "M", "a": "B", "b": "C", "t": 0.5}],
    segments=[{"a": "S", "b": "O", "label": "h = 4"}, {"a": "S", "b": "M", "label": "апофема"}],
)


def visual(data, caption="Пирамида"):
    return {"type": "solid_3d", "caption": caption, "data": copy.deepcopy(data)}


def parse(data):
    return TypeAdapter(ai.Visual).validate_python(visual(data)).data


def pyramid_card():
    card = copy.deepcopy(TAXI_CARD)
    card["section"] = "geometry"
    card["see"]["visual"] = visual(PYRAMID)
    return card


class SolidNamesTests(TestCase):
    def test_vertex_names_follow_textbook_convention(self):
        self.assertEqual(ai.solid_names(parse(solid("cube", a=2))), ["A", "B", "C", "D", "A1", "B1", "C1", "D1", "O", "O1"])
        self.assertEqual(ai.solid_names(parse(solid("pyramid", base_sides=3, a=2, height=3))), ["A", "B", "C", "S", "O"])
        self.assertEqual(ai.solid_names(parse(solid("prism", base_sides=6, a=2, height=3)))[:6], list("ABCDEF"))
        self.assertEqual(ai.solid_names(parse(solid("cylinder", radius=2, height=3))), ["O", "O1", "A", "B", "A1", "B1"])
        self.assertEqual(ai.solid_names(parse(solid("cone", radius=2, height=3))), ["O", "S", "A", "B"])
        self.assertEqual(ai.solid_names(parse(solid("sphere", radius=2))), ["O", "A", "B", "N"])

    def test_valid_shapes_have_no_problems(self):
        samples = [
            PYRAMID,
            solid("cube", a=4, sections=[{"points": ["A", "C", "C1", "A1"], "label": ""}], segments=[{"a": "A", "b": "C1", "label": "d"}]),
            solid("cuboid", a=4, b=3, height=5),
            solid("truncated_pyramid", base_sides=3, a=6, top=3, height=3),
            solid("cylinder", radius=3, height=5, segments=[{"a": "O", "b": "A", "label": "r"}]),
            solid("truncated_cone", radius=4, top=2, height=4),
            solid("sphere", radius=3, segments=[{"a": "O", "b": "B", "label": "R"}]),
        ]
        for data in samples:
            with self.subTest(shape=data["shape"]):
                self.assertEqual(ai.solid_problems(parse(data)), [])

    def test_problems_are_explained(self):
        cases = [
            (solid("cylinder", radius=3), "height"),
            (solid("pyramid", a=6, height=4, segments=[{"a": "S", "b": "Q", "label": ""}]), "белгісіз"),
            (solid("prism", a=6, height=4, segments=[{"a": "S", "b": "O", "label": ""}]), "SO"),
            (solid("truncated_cone", radius=2, top=3, height=4), "кіші"),
            (solid("truncated_pyramid", a=2, top=2, height=4), "кіші"),
            (solid("cuboid", a=100, b=1, height=1), "арақатынасы"),
            (solid("cube", a=2, sections=[{"points": ["A", "C", "X"], "label": ""}]), "қимада"),
            (solid("cube", a=2, points=[{"name": "M", "a": "S", "b": "C", "t": 0.5}]), "M нүктесі"),
            (solid("pyramid", a=6, height=4, points=[{"name": "B", "a": "B", "b": "C", "t": 0.5}]), "бар нүкте"),
        ]
        for data, expected in cases:
            with self.subTest(expected=expected):
                problems = ai.solid_problems(parse(data))
                self.assertTrue(problems)
                self.assertIn(expected, " ".join(problems))

    def test_new_points_can_be_used_by_segments(self):
        self.assertEqual(ai.solid_problems(parse(PYRAMID)), [])  # SM: M — BC ортасы


@override_settings(AI_PROVIDER="anthropic", ANTHROPIC_API_KEY="test-key", DAILY_GENERATION_LIMIT=30)
class SolidGenerationTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()

    def generate(self, client):
        with mock.patch.object(ai, "_client", return_value=client):
            return ai.generate_card(teacher=self.teacher, source_text="Дұрыс төртбұрышты пирамиданың көлемі",
                                    grade=10, language="kk", n_questions=6, difficulty="medium")

    def test_prompt_asks_for_3d_model_for_solids(self):
        client = FakeClient(fake_response(pyramid_card()))
        card, _log = self.generate(client)
        self.assertEqual(card.see.visual.type, "solid_3d")
        system = client.calls[0]["system"]
        self.assertIn("solid_3d", system)
        self.assertIn("пирамида төбесі S", system)
        schema = json.dumps(client.calls[0]["output_config"]["format"]["schema"])
        self.assertIn("truncated_cone", schema)

    def test_unknown_vertex_is_sent_back_for_fixing(self):
        broken = pyramid_card()
        broken["see"]["visual"]["data"]["segments"].append({"a": "S", "b": "Z", "label": ""})
        client = FakeClient(fake_response(broken), fake_response(pyramid_card()))
        card, _log = self.generate(client)
        self.assertEqual(len(client.calls), 2)
        retry = client.calls[1]["messages"][2]["content"]
        self.assertIn("SZ", retry)
        self.assertIn("Бар аттар", retry)
        self.assertEqual(len(card.see.visual.data.segments), 2)

    @override_settings(AI_PROVIDER="openai", OPENAI_API_KEY="test-openai-key", OPENAI_MODEL="gpt-5-mini")
    def test_openai_strict_schema_includes_solid(self):
        client = FakeOpenAIClient(openai_response(pyramid_card()))
        self.generate(client)
        schema = json.dumps(client.calls[0]["response_format"]["json_schema"]["schema"])
        self.assertIn("solid_3d", schema)
        self.assertNotIn('"const"', schema)


class SolidEditTests(TestCase):
    def test_teacher_edit_is_validated(self):
        see = {"life_examples": [{"title": "Шатыр", "text": "Пирамида пішінді шатыр."}], "visual": visual(PYRAMID)}
        clean, errors = forms.clean_see(see)
        self.assertEqual(errors, [])
        self.assertEqual(clean["visual"]["data"]["shape"], "pyramid")

        see["visual"]["data"] = {**PYRAMID, "shape": "prism"}  # призмада S жоқ
        _clean, errors = forms.clean_see(see)
        self.assertTrue(any(e.startswith("3D модель: SO") for e in errors))

        see["visual"]["data"] = {**PYRAMID, "height": ""}
        _clean, errors = forms.clean_see(see)
        self.assertIn("Визуал деректерінде қате бар", errors[0])


class SolidPagesTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()
        self.client.force_login(self.teacher)
        content = ai.card_content(ai.CardOut.model_validate(pyramid_card()))
        self.card = taxi_card(self.teacher, content=content, status=Card.Status.APPROVED)

    def test_card_page_renders_3d_viewer(self):
        response = self.client.get(reverse("card_detail", args=[self.card.pk]))
        self.assertContains(response, 'x-data="solid3d"')
        self.assertContains(response, "vendor/three/three.min.js")
        self.assertContains(response, "Кеңістікте")
        self.assertContains(response, "Үстінен")
        self.assertContains(response, '"shape": "pyramid"')

    def test_student_page_loads_three_only_for_3d(self):
        assignment = Assignment.objects.create(card=self.card, teacher=self.teacher, class_label="10А")
        self.client.logout()
        self.client.post(reverse("student_page", args=[assignment.code]), {"student_name": "Айгерім"})
        response = self.client.get(reverse("student_page", args=[assignment.code]))
        self.assertContains(response, 'x-data="solid3d"')
        self.assertContains(response, "vendor/three/three.min.js")

        other = taxi_card(self.teacher, status=Card.Status.APPROVED)  # функция графигі
        a2 = Assignment.objects.create(card=other, teacher=self.teacher, class_label="8А")
        self.client.post(reverse("student_page", args=[a2.code]), {"student_name": "Әлия"})
        self.assertNotContains(self.client.get(reverse("student_page", args=[a2.code])), "three.min.js")

    def test_editor_offers_3d_model(self):
        response = self.client.get(reverse("card_block_edit", args=[self.card.pk, "see"]))
        self.assertContains(response, 'value="solid_3d"')
        self.assertContains(response, 'value="truncated_cone"')
