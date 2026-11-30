"""Түсін (анықтама, формула, есеп) және Көр (суретті мысалдар, прогрессия, бөлшек) жаңа құрылымы."""

import copy
import json
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse
from pydantic import TypeAdapter

from . import ai, forms, scenes
from .models import Card
from .test_ai import TAXI_CARD, FakeClient, fake_response
from .test_cards import taxi_card
from .tests import make_teacher


def sequence_card():
    card = copy.deepcopy(TAXI_CARD)
    card["title"] = "Арифметикалық прогрессия: жинақ"
    card["see"]["visual"] = {
        "type": "sequence",
        "caption": "Әр апта 500 ₸ қосылады",
        "data": {"kind": "arithmetic", "first": 1000, "step": 500, "count": 6, "unit": "₸"},
    }
    return card


class SchemaTests(TestCase):
    def test_understand_requires_theory_and_problem(self):
        broken = copy.deepcopy(TAXI_CARD)
        del broken["understand"]["theory"]
        with self.assertRaises(Exception):
            ai.CardOut.model_validate(broken)
        card = ai.CardOut.model_validate(TAXI_CARD)
        self.assertEqual(card.understand.theory.formulas[0].latex, "y = kx + b")
        self.assertTrue(card.understand.problem.startswith("Таксиге"))

    def test_formula_delimiters_are_removed(self):
        # ЖИ (немесе мұғалім) формуланы $...$ ішінде жазса, шаблонда екі рет оралып бұзылмауы керек
        for raw in ("$\\frac{a}{b}$", "$$\\frac{a}{b}$$", "\\(\\frac{a}{b}\\)", "  \\frac{a}{b} "):
            self.assertEqual(ai.Formula.model_validate({"latex": raw, "meaning": ""}).latex, "\\frac{a}{b}")
        data = copy.deepcopy(TAXI_CARD["understand"])
        data["theory"]["formulas"][0]["latex"] = "$y = kx + b$"
        clean, _errors = forms.clean_understand(data)
        self.assertEqual(clean["theory"]["formulas"][0]["latex"], "y = kx + b")

    def test_life_example_needs_a_scene(self):
        bad = copy.deepcopy(TAXI_CARD)
        bad["see"]["life_examples"][0]["scene"]["backdrop"] = "rocket"
        with self.assertRaises(Exception):
            ai.CardOut.model_validate(bad)
        del bad["see"]["life_examples"][0]["scene"]
        with self.assertRaises(Exception):
            ai.CardOut.model_validate(bad)

    def test_scene_problems_go_back_to_ai(self):
        see = copy.deepcopy(TAXI_CARD["see"])
        scene = see["life_examples"][0]["scene"]
        scene["lines"].append({"start": 0, "end": 5, "label": "?", "style": "dashed"})
        scene["items"][1]["emoji"] = "қақпа"
        scene["right_angle"] = 0
        problems = ai._check_see(ai.See.model_validate(see))
        text = " ".join(problems)
        self.assertIn("1-мысалдың scene", text)
        self.assertIn("items ішінде жоқ", text)
        self.assertIn("тек бір эмодзи", text)
        self.assertIn("екі сызық", text)
        self.assertEqual(ai._check_see(ai.See.model_validate(TAXI_CARD["see"])), [])

    def test_sequence_and_fraction_visuals(self):
        adapter = TypeAdapter(ai.Visual)
        seq = adapter.validate_python(sequence_card()["see"]["visual"])
        self.assertEqual(ai.sequence_terms(seq.data), [1000, 1500, 2000, 2500, 3000, 3500])
        geo = adapter.validate_python({"type": "sequence", "caption": "", "data": {"kind": "geometric", "first": 1, "step": 2, "count": 5, "unit": "бактерия"}})
        self.assertEqual(ai.sequence_terms(geo.data), [1, 2, 4, 8, 16])
        frac = adapter.validate_python({"type": "fraction", "caption": "", "data": {"part": 25, "whole": 100, "style": "grid", "label": "25%"}})
        self.assertEqual(frac.data.style, "grid")

    def test_visual_problems_are_explained(self):
        def problems(visual):
            see = copy.deepcopy(TAXI_CARD["see"])
            see["visual"] = visual
            return ai._check_see(ai.See.model_validate(see))

        huge = {"type": "sequence", "caption": "", "data": {"kind": "geometric", "first": 10, "step": 10, "count": 10, "unit": ""}}
        self.assertIn("тым үлкен", problems(huge)[0])
        zero = {"type": "sequence", "caption": "", "data": {"kind": "geometric", "first": 3, "step": 0, "count": 4, "unit": ""}}
        self.assertIn("нөл", problems(zero)[0])
        over = {"type": "fraction", "caption": "", "data": {"part": 9, "whole": 8, "style": "pie", "label": ""}}
        self.assertIn("аспауы", problems(over)[0])

    @override_settings(AI_PROVIDER="anthropic", ANTHROPIC_API_KEY="test-key", DAILY_GENERATION_LIMIT=30)
    def test_prompt_asks_for_theory_problem_pictures_and_new_visuals(self):
        teacher = make_teacher()
        client = FakeClient(fake_response(sequence_card()))
        with mock.patch.object(ai, "_client", return_value=client):
            ai.generate_card(teacher=teacher, source_text="Арифметикалық прогрессия", grade=9, language="kk", n_questions=6, difficulty="medium")
        system = client.calls[0]["system"]
        for phrase in ("theory", "анықтамасы", "problem", "scene", "⚽", "sequence", "fraction"):
            self.assertIn(phrase, system)
        schema = json.dumps(client.calls[0]["output_config"]["format"]["schema"], ensure_ascii=False)
        for key in ('"theory"', '"formulas"', '"scene"', '"backdrop"', '"right_angle"', '"sequence"', '"fraction"'):
            self.assertIn(key, schema)


class TeacherEditTests(TestCase):
    def test_understand_edit_keeps_theory_and_problem(self):
        data = copy.deepcopy(TAXI_CARD["understand"])
        data["theory"]["formulas"].append({"latex": "  ", "meaning": "бос формула алынып тасталады"})
        clean, errors = forms.clean_understand(data)
        self.assertEqual(errors, [])
        self.assertEqual(len(clean["theory"]["formulas"]), 1)
        self.assertEqual(clean["problem"], TAXI_CARD["understand"]["problem"])

    def test_old_cards_without_new_fields_still_edit(self):
        legacy = {k: v for k, v in TAXI_CARD["understand"].items() if k not in ("theory", "problem")}
        clean, errors = forms.clean_understand(legacy)
        self.assertEqual(errors, [])
        self.assertEqual(clean["theory"], {"definition": "", "formulas": []})

    def test_see_edit_scenes_and_new_visuals(self):
        see = copy.deepcopy(sequence_card()["see"])
        scene = see["life_examples"][0]["scene"]
        scene["items"][0].update({"x": 140, "y": "abc", "emoji": "⚽⚽⚽⚽⚽⚽⚽⚽⚽⚽", "size": "xxl"})
        scene["lines"].append({"start": 1, "end": 9, "label": "жоқ зат", "style": "wavy"})  # жарамсыз → алынады
        scene["right_angle"] = 7
        see["life_examples"][1]["scene"] = None  # мұғалім суретті алып тастады
        see["life_examples"][1]["picture"] = "rocket"
        clean, errors = forms.clean_see(see)
        self.assertEqual(errors, [])
        first, second = clean["life_examples"]
        self.assertEqual(first["scene"]["items"][0], {"emoji": "⚽⚽⚽⚽⚽⚽⚽⚽", "label": "Такси", "x": 100, "y": 50, "size": "m"})
        self.assertEqual(len(first["scene"]["lines"]), 1)
        self.assertEqual(first["scene"]["right_angle"], -1)
        self.assertEqual(first["fact"], "$y = 150x + 400$")
        self.assertIsNone(second["scene"])
        self.assertNotIn("picture", second)
        self.assertEqual(clean["visual"]["type"], "sequence")

    def test_old_picture_is_kept_when_valid(self):
        see = copy.deepcopy(TAXI_CARD["see"])
        see["life_examples"][0] = {"title": "Такси", "text": "Ескі мысал", "picture": "taxi", "fact": ""}
        clean, _errors = forms.clean_see(see)
        self.assertEqual(clean["life_examples"][0]["picture"], "taxi")
        self.assertIsNone(clean["life_examples"][0]["scene"])


class PageTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()
        self.client.force_login(self.teacher)

    def test_card_page_shows_theory_problem_pictures_and_sequence(self):
        content = ai.card_content(ai.CardOut.model_validate(sequence_card()))
        card = taxi_card(self.teacher, content=content, status=Card.Status.APPROVED)
        response = self.client.get(reverse("card_detail", args=[card.pk]))
        self.assertContains(response, "Анықтама")
        self.assertContains(response, "$$y = kx + b$$")
        self.assertContains(response, "Шешу жолы")
        self.assertContains(response, 'class="scene ')  # өмірлік мысалдың суреті
        self.assertContains(response, "🚕")
        self.assertContains(response, "12 км")
        self.assertNotContains(response, "from-amber-400 to-orange-500")  # ескі белгіше емес
        self.assertContains(response, 'x-data="sequenceViz"')
        self.assertContains(response, "Қайта көрсету")
        # Ретімен: формула → анықтама → мысал есеп → шешу жолы
        html = response.content.decode()
        order = [html.index(s) for s in ("$$y = kx + b$$", "Анықтама", "Мысал есеп", "Шешу жолы")]
        self.assertEqual(order, sorted(order))
        printed = self.client.get(reverse("card_print", args=[card.pk]))
        self.assertContains(printed, "Анықтама.")
        printed_html = printed.content.decode()
        self.assertLess(printed_html.index("$y = kx + b$"), printed_html.index("Анықтама."))
        self.assertLess(printed_html.index("Анықтама."), printed_html.index("Мысал есеп."))
        self.assertContains(printed, 'x-data="sequenceViz"')
        self.assertContains(printed, 'class="sheet-scene"')

    def test_old_card_without_new_fields_still_renders(self):
        legacy = ai.card_content(ai.CardOut.model_validate(TAXI_CARD))
        legacy["understand"].pop("theory")
        legacy["understand"].pop("problem")
        for ex in legacy["see"]["life_examples"]:
            ex.pop("scene")
            ex.pop("fact")
        legacy["see"]["life_examples"][0]["picture"] = "taxi"  # бұрынғы белгіше
        card = taxi_card(self.teacher, content=legacy)
        response = self.client.get(reverse("card_detail", args=[card.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Шешу жолы")
        self.assertContains(response, "Тұрақты төлем 400 теңге")
        self.assertContains(response, "from-amber-400 to-orange-500")
        self.assertNotContains(response, 'class="scene ')
        self.assertEqual(self.client.get(reverse("card_print", args=[card.pk])).status_code, 200)

    def test_scene_preview(self):
        url = reverse("scene_preview")
        scene = TAXI_CARD["see"]["life_examples"][0]["scene"]
        response = self.client.post(url, json.dumps({"scene": scene, "title": "Такси"}), content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<svg")
        self.assertContains(response, "🚕")
        self.assertEqual(self.client.post(url, "{bad", content_type="application/json").status_code, 400)
        self.assertEqual(self.client.post(url, json.dumps({"scene": None}), content_type="application/json").content, b"")
        self.client.logout()
        self.assertEqual(self.client.post(url, json.dumps({"scene": scene}), content_type="application/json").status_code, 302)


class SceneDrawingTests(TestCase):
    def football(self):
        return {
            "backdrop": "field",
            "items": [
                {"emoji": "🏃", "label": "Ойыншы", "x": 10, "y": 15, "size": "m"},
                {"emoji": "", "label": "", "x": 10, "y": 80, "size": "s"},
                {"emoji": "🥅", "label": "Қақпа", "x": 85, "y": 80, "size": "l"},
            ],
            "lines": [
                {"start": 0, "end": 1, "label": "9 м", "style": "solid"},
                {"start": 1, "end": 2, "label": "12 м", "style": "solid"},
                {"start": 0, "end": 2, "label": "?", "style": "dashed"},
            ],
            "right_angle": 1,
        }

    def test_football_scene(self):
        svg = scenes.render_scene(self.football(), title="Футбол")
        self.assertTrue(svg.startswith("<svg"))
        for part in ("🏃", "🥅", "9 м", "12 м", "?", "Ойыншы", 'stroke-dasharray="7 5"', "#059669", "<title>Футбол</title>"):
            self.assertIn(part, svg)
        self.assertEqual(scenes.scene_problems(self.football()), [])

    def test_text_is_escaped_and_ids_are_unique(self):
        scene = self.football()
        scene["items"][0]["label"] = "<script>alert(1)</script>"
        scene["lines"][0]["style"] = "arrow"
        first, second = scenes.render_scene(scene, title='"><b>'), scenes.render_scene(scene)
        self.assertNotIn("<script>", first)
        self.assertNotIn('"><b>', first)
        self.assertIn("&lt;script&gt;", first)
        marker = lambda svg: svg.split('<marker id="')[1].split('"')[0]  # noqa: E731
        self.assertNotEqual(marker(first), marker(second))
        self.assertIn(f'marker-end="url(#{marker(first)})"', first)

    def test_every_backdrop_draws(self):
        for backdrop in scenes.BACKDROPS:
            scene = self.football()
            scene["backdrop"] = backdrop
            self.assertIn("<svg", scenes.render_scene(scene))
        self.assertEqual(scenes.render_scene(None), "")
        self.assertEqual(scenes.render_scene({"items": []}), "")

    def test_crooked_right_angle_is_reported_and_not_drawn(self):
        scene = self.football()
        scene["items"][1].update({"x": 40, "y": 60})  # бұрыш енді 90° емес
        self.assertIn("перпендикуляр", " ".join(scenes.scene_problems(scene)))
        self.assertNotIn("#059669", scenes.render_scene(scene))

    def test_hypotenuse_must_be_longest(self):
        scene = self.football()
        scene["lines"][2]["label"] = "5 м"  # гипотенуза 5 м, ал катеті 9 м — мүмкін емес
        self.assertIn("гипотенуза", " ".join(scenes.scene_problems(scene)))
        scene["lines"][2]["label"] = "15 м"
        scene["lines"][0]["label"] = "?"  # катетті табу — дұрыс
        self.assertEqual(scenes.scene_problems(scene), [])

    def test_picture_numbers_come_from_the_text(self):
        text = "Ойыншы қақпадан тік 9 м, көлденең 12 м жерде тұр."
        self.assertEqual(scenes.scene_problems(self.football(), text=text), [])
        scene = self.football()
        scene["lines"][1]["label"] = "1 500 ₸"
        self.assertIn("1 500 ₸", " ".join(scenes.scene_problems(scene, text=text)))
        self.assertEqual(scenes.scene_problems(scene, text=text + " Билет 1 500 ₸."), [])

    def test_crowded_item_names_are_dropped_not_stacked(self):
        scene = {
            "backdrop": "paper",
            "items": [{"emoji": "🎫", "label": f"{i + 1}-билет", "x": 40 + i * 4, "y": 40 + i * 4, "size": "s"} for i in range(6)],
            "lines": [],
            "right_angle": -1,
        }
        svg = scenes.render_scene(scene)
        self.assertIn("1-билет", svg)
        self.assertLess(svg.count("-билет"), 6)

    def test_overlapping_items_are_reported(self):
        scene = self.football()
        scene["items"][2].update({"x": 12, "y": 17})
        self.assertIn("үстіне түспесін", " ".join(scenes.scene_problems(scene)))
